"""Anahtar deposu (keystore): parolayla korunan gizli anahtarlar.

Masaüstünde sunucu olmadığı için her kullanıcının RSA gizli anahtarları kendi parolasıyla korunur
(Kararlar Tablosu 18a). Girişte PBKDF2 yalnızca BİR kez çalışır; ondan elde edilen ana anahtardan HKDF ile
farklı etiketlerle üç bağımsız alt anahtar türetilir:

    ana      = PBKDF2-HMAC-SHA256(parola, tuz, tekrar)
    doğrulayıcı = HKDF(ana, "parola-dogrulayici")        -> veritabanında saklanır
    enc_key     = HKDF(ana, "gizli-anahtar-sifreleme")    -> yalnızca bellekte
    mac_key     = HKDF(ana, "gizli-anahtar-butunluk")     -> yalnızca bellekte

Veritabanını ele geçiren biri doğrulayıcıyı görür ama HKDF tek yönlü olduğundan enc_key/mac_key'i elde
edemez; gizli anahtarları açmak için parolayı bilmesi gerekir. Gizli anahtar, bağlam etiketi
("user:<kullanıcı_adı>:rsa" / ":sign") MAC'e dahil edilerek şifrelenir; başka satıra taşınırsa açılmaz.
"""
from dataclasses import dataclass

from app.crypto_engine.errors import IntegrityError
from app.crypto_engine.interfaces import ICryptoEngine, SealedBox

_DOGRULAYICI_ETIKETI = b"parola-dogrulayici"
_SIFRELEME_ETIKETI = b"gizli-anahtar-sifreleme"
_BUTUNLUK_ETIKETI = b"gizli-anahtar-butunluk"

# Saklanan blob biçimi: SÜRÜM (1 bayt) || IV (16) || MAC (32) || şifreli metin
_SURUM = 1
_IV, _MAC = 16, 32


@dataclass(frozen=True)
class Credentials:
    verifier: bytes
    enc_key: bytes
    mac_key: bytes

    def __repr__(self) -> str:   # anahtarlar log veya hata çıktısına asla düşmesin
        return "Credentials([GIZLI])"


class KeyStore:
    def __init__(self, motor: ICryptoEngine) -> None:
        self._motor = motor

    def derive_credentials(self, parola: str, tuz: bytes, tekrar: int) -> Credentials:
        ana = self._motor.derive_password_key(parola.encode("utf-8"), tuz, tekrar)
        return Credentials(
            verifier=self._motor.derive_subkey(ana, _DOGRULAYICI_ETIKETI, 32),
            enc_key=self._motor.derive_subkey(ana, _SIFRELEME_ETIKETI, 32),
            mac_key=self._motor.derive_subkey(ana, _BUTUNLUK_ETIKETI, 32),
        )

    def verify_password(self, parola: str, tuz: bytes, tekrar: int, kayitli: bytes) -> Credentials | None:
        """Parola doğruysa türetilmiş kimlik bilgilerini, değilse None döndürür (sabit süreli karşılaştırma)."""
        kimlik = self.derive_credentials(parola, tuz, tekrar)
        return kimlik if self._motor.constant_time_equals(kimlik.verifier, kayitli) else None

    def encrypt_private_key(self, kimlik: Credentials, gizli_anahtar: bytes, baglam: str) -> bytes:
        kutu = self._motor.seal(kimlik.enc_key, kimlik.mac_key, gizli_anahtar, baglam.encode("utf-8"))
        return bytes([_SURUM]) + kutu.iv + kutu.mac + kutu.ciphertext

    def decrypt_private_key(self, kimlik: Credentials, blob: bytes, baglam: str) -> bytes:
        if len(blob) < 1 + _IV + _MAC + 16 or blob[0] != _SURUM:
            raise IntegrityError("Gizli anahtar kaydı bozuk.")
        kutu = SealedBox(iv=blob[1:1 + _IV], mac=blob[1 + _IV:1 + _IV + _MAC], ciphertext=blob[1 + _IV + _MAC:])
        return self._motor.open(kimlik.enc_key, kimlik.mac_key, kutu, baglam.encode("utf-8"))
