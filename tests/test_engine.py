"""Kripto motoru cephe sınıfı (facade) testleri.

Servisler yalnızca ICryptoEngine arayüzünü görür. Burada üst katmanın kullanacağı akışlar sınanır:
Encrypt-then-MAC, "önce doğrula sonra çöz" sırası, anahtar sarmalama, imza ve anahtar serileştirme.
"""
import pytest

from app.crypto_engine.engine import AesCbcCipher, CryptoEngine
from app.crypto_engine.errors import IntegrityError, InvalidInputError
from app.crypto_engine.interfaces import ICryptoEngine, ISymmetricCipher, SealedBox


@pytest.fixture(scope="module")
def motor():
    return CryptoEngine()


@pytest.fixture(scope="module")
def anahtarlar(motor):
    return motor.generate_rsa_keypair(), motor.generate_rsa_keypair()


def _kanal_anahtari(motor):
    kanal = motor.random_bytes(64)
    return kanal[:32], kanal[32:]   # ilk 32 bayt AES, son 32 bayt HMAC anahtarı


def test_motor_arayuzu_uyguluyor(motor):
    assert isinstance(motor, ICryptoEngine)


# --- Encrypt-then-MAC ---

def test_seal_open_gidis_donus(motor):
    enc, mac = _kanal_anahtari(motor)
    mesaj = "Merhaba B, bu mesaj şifreli!".encode("utf-8")
    kutu = motor.seal(enc, mac, mesaj, b"a-b|kullanici_a")
    assert isinstance(kutu, SealedBox)
    assert len(kutu.iv) == 16 and len(kutu.mac) == 32 and len(kutu.ciphertext) % 16 == 0
    assert mesaj not in kutu.ciphertext
    assert motor.open(enc, mac, kutu, b"a-b|kullanici_a") == mesaj


def test_her_mesajda_yeni_iv(motor):
    enc, mac = _kanal_anahtari(motor)
    a = motor.seal(enc, mac, b"ayni", b"ek")
    b = motor.seal(enc, mac, b"ayni", b"ek")
    assert a.iv != b.iv and a.ciphertext != b.ciphertext


@pytest.mark.parametrize("alan", ["iv", "ciphertext", "mac"])
def test_degistirilmis_kayit_butunluk_hatasi(motor, alan):
    enc, mac = _kanal_anahtari(motor)
    kutu = motor.seal(enc, mac, b"gizli mesaj", b"a-b|kullanici_a")
    bozuk = bytearray(getattr(kutu, alan))
    bozuk[0] ^= 0x01
    sahte = SealedBox(**{**kutu.__dict__, alan: bytes(bozuk)})
    with pytest.raises(IntegrityError):
        motor.open(enc, mac, sahte, b"a-b|kullanici_a")


def test_baska_kanala_veya_gondericiye_tasinan_mesaj_reddedilir(motor):
    enc, mac = _kanal_anahtari(motor)
    kutu = motor.seal(enc, mac, b"gizli", b"a-b|kullanici_a")
    with pytest.raises(IntegrityError):
        motor.open(enc, mac, kutu, b"a-c|kullanici_a")      # başka kanal
    with pytest.raises(IntegrityError):
        motor.open(enc, mac, kutu, b"a-b|kullanici_b")      # başka gönderen adına


def test_yanlis_kanal_anahtariyla_acilamaz(motor):
    enc, mac = _kanal_anahtari(motor)
    kutu = motor.seal(enc, mac, b"gizli", b"ek")
    enc2, mac2 = _kanal_anahtari(motor)
    with pytest.raises(IntegrityError):
        motor.open(enc2, mac2, kutu, b"ek")


def test_mac_hataliysa_sifre_cozme_hic_cagrilmaz():
    """Okuma sırası kuralı: HMAC doğrulanmadan AES-CBC çözme fonksiyonuna asla girilmez."""

    class SayacliSifre(ISymmetricCipher):
        def __init__(self):
            self.ic = AesCbcCipher()
            self.cozme_sayisi = 0

        def encrypt(self, anahtar, iv, veri):
            return self.ic.encrypt(anahtar, iv, veri)

        def decrypt(self, anahtar, iv, veri):
            self.cozme_sayisi += 1
            return self.ic.decrypt(anahtar, iv, veri)

    sifre = SayacliSifre()
    motor = CryptoEngine(cipher=sifre)         # bağımlılık enjeksiyonu
    enc, mac = motor.random_bytes(32), motor.random_bytes(32)
    kutu = motor.seal(enc, mac, b"mesaj", b"ek")
    sahte = SealedBox(kutu.iv, kutu.ciphertext, bytes(32))
    with pytest.raises(IntegrityError):
        motor.open(enc, mac, sahte, b"ek")
    assert sifre.cozme_sayisi == 0
    assert motor.open(enc, mac, kutu, b"ek") == b"mesaj"
    assert sifre.cozme_sayisi == 1


@pytest.mark.parametrize("enc_boy, mac_boy", [(16, 32), (32, 16), (0, 0)])
def test_anahtar_uzunlugu_denetlenir(motor, enc_boy, mac_boy):
    with pytest.raises(InvalidInputError):
        motor.seal(bytes(enc_boy), bytes(mac_boy), b"x", b"ek")


# --- Kanal anahtarı sarmalama (RSA-OAEP) ---

def test_kanal_anahtari_iki_uyeye_sarmalanir_ucuncu_acamaz(motor, anahtarlar):
    (a_acik, a_gizli), (c_acik, c_gizli) = anahtarlar
    kanal_anahtari = motor.random_bytes(64)
    sarmal = motor.wrap_key(a_acik, kanal_anahtari, etiket=b"kanal:a-b")
    assert motor.unwrap_key(a_gizli, sarmal, etiket=b"kanal:a-b") == kanal_anahtari
    with pytest.raises(IntegrityError):
        motor.unwrap_key(c_gizli, sarmal, etiket=b"kanal:a-b")


# --- İmza (RSA-PSS) ---

def test_imza_ve_dogrulama(motor, anahtarlar):
    (acik, gizli), (diger_acik, _) = anahtarlar
    yuk = motor.authenticated_payload(b"a-b|kullanici_a", bytes(16), b"sifreli")
    imza = motor.sign(gizli, yuk)
    assert motor.verify_signature(acik, yuk, imza)
    assert not motor.verify_signature(diger_acik, yuk, imza)
    assert not motor.verify_signature(acik, yuk + b"x", imza)


def test_dogrulanan_yuk_sinirlari_belirsiz_degil(motor):
    # Ek verinin uzunluğu yüke katıldığı için baytlar ek veri ile IV arasında kaydırılamaz
    assert motor.authenticated_payload(b"ab", b"c" * 16, b"d") != \
        motor.authenticated_payload(b"abc", b"c" * 15 + b"d", b"")


# --- Parola türetme ve alt anahtarlar ---

def test_parola_anahtari_ve_alt_anahtarlar(motor):
    ana = motor.derive_password_key(b"parola123", b"t" * 16, 1000)
    assert len(ana) == 32
    assert ana == motor.derive_password_key(b"parola123", b"t" * 16, 1000)
    assert ana != motor.derive_password_key(b"parola124", b"t" * 16, 1000)
    dogrulayici = motor.derive_subkey(ana, b"dogrulayici", 32)
    sifreleme = motor.derive_subkey(ana, b"anahtar-sifreleme", 64)
    assert len(sifreleme) == 64 and dogrulayici not in sifreleme


def test_parmak_izi_kisa_ve_geri_dondurulemez(motor):
    iz = motor.fingerprint(b"sifreli metin")
    assert len(iz) == 16 and all(c in "0123456789abcdef" for c in iz)


# --- Anahtar serileştirme ---

def test_anahtar_serilestirme(motor, anahtarlar):
    acik, gizli = anahtarlar[0]
    assert motor.deserialize_public_key(motor.serialize_public_key(acik)) == acik
    assert motor.deserialize_private_key(motor.serialize_private_key(gizli)) == gizli
