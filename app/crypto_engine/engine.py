"""Kripto motoru cephe sınıfı (facade) ve ilkel bağdaştırıcılar.

Sıfırdan yazılan algoritmalar (sha256, hmac_sha256, kdf, cbc, rsa) burada ICryptoEngine arayüzünün arkasında
birleştirilir. Servisler doğrudan algoritma çağırmaz; yalnızca bu sınıfın yöntemlerini kullanır.
Mesaj akışı rehberdeki sıraya uyar: şifrelerken Encrypt-then-MAC, okurken ÖNCE doğrula SONRA çöz.
"""
import struct

from . import cbc, kdf, rsa
from .constant_time import bytes_equal
from .errors import DecryptionError, IntegrityError, InvalidInputError
from .hmac_sha256 import HMACSHA256
from .interfaces import (
    ICryptoEngine, IHashFunction, IKeyDerivation, IKeyWrapper, IMessageAuthenticator,
    IRandomSource, ISigner, ISymmetricCipher, PrivateKey, PublicKey, SealedBox,
)
from .rng import random_bytes
from .sha256 import sha256

IV_BOYU = 16
SIMETRIK_ANAHTAR_BOYU = 32
MAC_BOYU = 32
_BUTUNLUK_HATASI = "Bütünlük hatası: kayıt değiştirilmiş veya bu anahtara ait değil."


# --- Bağdaştırıcılar: her biri tek bir sıfırdan yazılmış algoritmayı ilgili arayüze uyarlar ---

class OsRandomSource(IRandomSource):
    def random_bytes(self, n: int) -> bytes:
        return random_bytes(n)


class Sha256Hash(IHashFunction):
    def digest(self, veri: bytes) -> bytes:
        return sha256(veri)


class HmacSha256Authenticator(IMessageAuthenticator):
    def compute(self, anahtar: bytes, veri: bytes) -> bytes:
        return HMACSHA256(anahtar).compute(veri)

    def verify(self, anahtar: bytes, veri: bytes, etiket: bytes) -> bool:
        return HMACSHA256(anahtar).verify(veri, etiket)


class Pbkdf2HkdfDerivation(IKeyDerivation):
    def derive(self, parola: bytes, tuz: bytes, tekrar: int, uzunluk: int) -> bytes:
        return kdf.pbkdf2_hmac_sha256(parola, tuz, tekrar, uzunluk)

    def expand(self, ana_anahtar: bytes, etiket: bytes, uzunluk: int) -> bytes:
        return kdf.hkdf_expand(ana_anahtar, etiket, uzunluk)


class AesCbcCipher(ISymmetricCipher):
    def encrypt(self, anahtar: bytes, iv: bytes, veri: bytes) -> bytes:
        return cbc.cbc_encrypt(anahtar, iv, veri)

    def decrypt(self, anahtar: bytes, iv: bytes, veri: bytes) -> bytes:
        return cbc.cbc_decrypt(anahtar, iv, veri)


class RsaOaepWrapper(IKeyWrapper):
    def __init__(self, bit: int = rsa.VARSAYILAN_BIT) -> None:
        self._bit = bit

    def generate_keypair(self) -> tuple[PublicKey, PrivateKey]:
        return rsa.generate_keypair(self._bit)

    def wrap(self, acik: PublicKey, anahtar: bytes, etiket: bytes) -> bytes:
        return rsa.oaep_encrypt(acik, anahtar, etiket)

    def unwrap(self, gizli: PrivateKey, sarmal: bytes, etiket: bytes) -> bytes:
        return rsa.oaep_decrypt(gizli, sarmal, etiket)


class RsaPssSigner(ISigner):
    def sign(self, gizli: PrivateKey, veri: bytes) -> bytes:
        return rsa.pss_sign(gizli, veri)

    def verify(self, acik: PublicKey, veri: bytes, imza: bytes) -> bool:
        return rsa.pss_verify(acik, veri, imza)


# --- Cephe sınıfı ---

class CryptoEngine(ICryptoEngine):
    """Uygulamanın tek kripto kapısı. Bağımlılıklar yapıcıdan enjekte edilebilir (test ve değiştirilebilirlik)."""

    def __init__(
        self,
        rng: IRandomSource | None = None,
        hash_fn: IHashFunction | None = None,
        mac: IMessageAuthenticator | None = None,
        kdf_fn: IKeyDerivation | None = None,
        cipher: ISymmetricCipher | None = None,
        key_wrapper: IKeyWrapper | None = None,
        signer: ISigner | None = None,
    ) -> None:
        self._rng = rng or OsRandomSource()
        self._hash = hash_fn or Sha256Hash()
        self._mac = mac or HmacSha256Authenticator()
        self._kdf = kdf_fn or Pbkdf2HkdfDerivation()
        self._cipher = cipher or AesCbcCipher()
        self._wrapper = key_wrapper or RsaOaepWrapper()
        self._signer = signer or RsaPssSigner()

    # Yardımcılar
    def random_bytes(self, n: int) -> bytes:
        return self._rng.random_bytes(n)

    def fingerprint(self, veri: bytes) -> str:
        return self._hash.digest(veri).hex()[:16]

    def constant_time_equals(self, a: bytes, b: bytes) -> bool:
        return bytes_equal(a, b)

    # Parola ve alt anahtarlar
    def derive_password_key(self, parola: bytes, tuz: bytes, tekrar: int) -> bytes:
        return self._kdf.derive(parola, tuz, tekrar, SIMETRIK_ANAHTAR_BOYU)

    def derive_subkey(self, ana_anahtar: bytes, etiket: bytes, uzunluk: int) -> bytes:
        return self._kdf.expand(ana_anahtar, etiket, uzunluk)

    # Encrypt-then-MAC
    def authenticated_payload(self, ek_veri: bytes, iv: bytes, sifreli: bytes) -> bytes:
        """MAC ve imzanın kapsadığı yük: uzunluk(ek_veri) || ek_veri || IV || şifreli metin.

        Ek verinin uzunluğu başa yazılır; böylece baytlar ek veri ile IV arasında kaydırılarak
        farklı bir (ek_veri, IV) çifti için aynı yük elde edilemez.
        """
        return struct.pack(">I", len(ek_veri)) + ek_veri + iv + sifreli

    @staticmethod
    def _anahtarlari_denetle(enc_key: bytes, mac_key: bytes) -> None:
        if len(enc_key) != SIMETRIK_ANAHTAR_BOYU or len(mac_key) != SIMETRIK_ANAHTAR_BOYU:
            raise InvalidInputError("Şifreleme ve MAC anahtarları 32'şer bayt olmalıdır.")

    def seal(self, enc_key: bytes, mac_key: bytes, duz_metin: bytes, ek_veri: bytes) -> SealedBox:
        self._anahtarlari_denetle(enc_key, mac_key)
        iv = self._rng.random_bytes(IV_BOYU)                       # her mesajda yeni rastgele IV
        sifreli = self._cipher.encrypt(enc_key, iv, duz_metin)     # 1) şifrele
        etiket = self._mac.compute(mac_key, self.authenticated_payload(ek_veri, iv, sifreli))  # 2) MAC
        return SealedBox(iv=iv, ciphertext=sifreli, mac=etiket)

    def open(self, enc_key: bytes, mac_key: bytes, kutu: SealedBox, ek_veri: bytes) -> bytes:
        self._anahtarlari_denetle(enc_key, mac_key)
        if len(kutu.iv) != IV_BOYU or len(kutu.mac) != MAC_BOYU:
            raise IntegrityError(_BUTUNLUK_HATASI)
        # 1) Önce HMAC, sabit süreli karşılaştırmayla. Geçmezse şifre çözmeye HİÇ girilmez
        #    (dolgu kâhini saldırısı mümkün olmaz).
        if not self._mac.verify(mac_key, self.authenticated_payload(ek_veri, kutu.iv, kutu.ciphertext), kutu.mac):
            raise IntegrityError(_BUTUNLUK_HATASI)
        # 2) Ancak doğrulama geçtiyse çöz ve dolguyu kaldır.
        try:
            return self._cipher.decrypt(enc_key, kutu.iv, kutu.ciphertext)
        except DecryptionError:
            raise IntegrityError(_BUTUNLUK_HATASI) from None

    # Asimetrik: anahtar sarmalama ve imza
    def generate_rsa_keypair(self) -> tuple[PublicKey, PrivateKey]:
        return self._wrapper.generate_keypair()

    def wrap_key(self, acik: PublicKey, anahtar: bytes, etiket: bytes = b"") -> bytes:
        return self._wrapper.wrap(acik, anahtar, etiket)

    def unwrap_key(self, gizli: PrivateKey, sarmal: bytes, etiket: bytes = b"") -> bytes:
        # OAEP'nin tüm hata durumları tek, genel bütünlük hatasına dönüştürülür (bilgi sızdırmamak için).
        try:
            return self._wrapper.unwrap(gizli, sarmal, etiket)
        except (DecryptionError, InvalidInputError):
            raise IntegrityError(_BUTUNLUK_HATASI) from None

    def sign(self, gizli: PrivateKey, veri: bytes) -> bytes:
        return self._signer.sign(gizli, veri)

    def verify_signature(self, acik: PublicKey, veri: bytes, imza: bytes) -> bool:
        return self._signer.verify(acik, veri, imza)

    # Serileştirme (depolama katmanı için)
    def serialize_public_key(self, acik: PublicKey) -> bytes:
        return rsa.public_key_to_bytes(acik)

    def deserialize_public_key(self, veri: bytes) -> PublicKey:
        return rsa.public_key_from_bytes(veri)

    def serialize_private_key(self, gizli: PrivateKey) -> bytes:
        return rsa.private_key_to_bytes(gizli)

    def deserialize_private_key(self, veri: bytes) -> PrivateKey:
        return rsa.private_key_from_bytes(veri)
