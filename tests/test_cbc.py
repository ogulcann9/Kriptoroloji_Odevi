"""CBC kipi ve PKCS#7 dolgu testleri: NIST SP 800-38A Ek F.2.5 / F.2.6 (CBC-AES256)."""
import pytest

from app.crypto_engine.cbc import cbc_decrypt, cbc_decrypt_raw, cbc_encrypt, cbc_encrypt_raw
from app.crypto_engine.errors import DecryptionError, InvalidInputError
from app.crypto_engine.padding import pkcs7_pad, pkcs7_unpad
from app.crypto_engine.rng import random_bytes

ANAHTAR = bytes.fromhex("603deb1015ca71be2b73aef0857d77811f352c073b6108d72d9810a30914dff4")
IV = bytes.fromhex("000102030405060708090a0b0c0d0e0f")
DUZ = bytes.fromhex(
    "6bc1bee22e409f96e93d7e117393172a"
    "ae2d8a571e03ac9c9eb76fac45af8e51"
    "30c81c46a35ce411e5fbc1191a0a52ef"
    "f69f2445df4f9b17ad2b417be66c3710"
)
SIFRELI = bytes.fromhex(
    "f58c4c04d6e5f1ba779eabfb5f7bfbd6"
    "9cfc4e967edb808d679f777bc6702c7d"
    "39f23369a9d9bacfa530e26304231461"
    "b2eb05e2c39be9fcda6c19078c6a9d1b"
)


def test_sp800_38a_f25_cbc_aes256_sifreleme():
    assert cbc_encrypt_raw(ANAHTAR, IV, DUZ) == SIFRELI


def test_sp800_38a_f26_cbc_aes256_cozme():
    assert cbc_decrypt_raw(ANAHTAR, IV, SIFRELI) == DUZ


# --- PKCS#7 dolgu (RFC 5652 Bölüm 6.3) ---

@pytest.mark.parametrize("uzunluk, dolgu_bayti", [(0, 16), (1, 15), (15, 1), (16, 16), (17, 15)])
def test_pkcs7_dolgu(uzunluk, dolgu_bayti):
    dolgulu = pkcs7_pad(b"x" * uzunluk)
    assert len(dolgulu) % 16 == 0
    assert dolgulu[-dolgu_bayti:] == bytes([dolgu_bayti]) * dolgu_bayti
    assert pkcs7_unpad(dolgulu) == b"x" * uzunluk


@pytest.mark.parametrize("bozuk", [
    b"",                                   # boş
    b"A" * 15,                             # blok katı değil
    b"A" * 15 + b"\x00",                   # dolgu baytı 0 olamaz
    b"A" * 15 + b"\x11",                   # dolgu baytı 16'dan büyük olamaz
    b"A" * 14 + b"\x01\x02",               # son iki bayt "02 02" olmalıydı
    b"A" * 12 + b"\x04\x04\x03\x04",       # tutarsız dolgu
])
def test_bozuk_dolgu_yakalanir(bozuk):
    with pytest.raises(DecryptionError):
        pkcs7_unpad(bozuk)


# --- Dolgulu CBC (uygulamanın kullanacağı arayüz) ---

@pytest.mark.parametrize("mesaj", [b"", b"Merhaba", "Gizli mesaj: Şifreli ğüşıöç".encode("utf-8"), b"x" * 1000])
def test_gidis_donus(mesaj):
    anahtar, iv = random_bytes(32), random_bytes(16)
    sifreli = cbc_encrypt(anahtar, iv, mesaj)
    assert len(sifreli) % 16 == 0 and len(sifreli) > len(mesaj)
    assert cbc_decrypt(anahtar, iv, sifreli) == mesaj


def test_ayni_mesaj_farkli_iv_farkli_sifreli_metin():
    # Rastgele IV'nin amacı: aynı düz metin her seferinde farklı şifreli metin üretir
    anahtar = random_bytes(32)
    a = cbc_encrypt(anahtar, random_bytes(16), b"ayni mesaj")
    b = cbc_encrypt(anahtar, random_bytes(16), b"ayni mesaj")
    assert a != b


def test_yanlis_anahtarla_cozme_duz_metin_vermez():
    sifreli = cbc_encrypt(ANAHTAR, IV, b"gizli")
    yanlis = bytes([ANAHTAR[0] ^ 1]) + ANAHTAR[1:]
    try:
        sonuc = cbc_decrypt(yanlis, IV, sifreli)
    except DecryptionError:
        return
    assert sonuc != b"gizli"


def test_cbc_hata_yayilimi():
    # C1'deki tek bit hatası: P1 tamamen bozulur, P2'de yalnızca aynı bit değişir, P3 ve P4 sağlam kalır.
    # Bu özellik, şifre çözmeden önce MAC doğrulamanın neden zorunlu olduğunu da gösterir.
    bozuk = bytearray(SIFRELI)
    bozuk[0] ^= 0x01
    cozulmus = cbc_decrypt_raw(ANAHTAR, IV, bytes(bozuk))
    assert cozulmus[:16] != DUZ[:16]
    assert cozulmus[16] == DUZ[16] ^ 0x01 and cozulmus[17:32] == DUZ[17:32]
    assert cozulmus[32:] == DUZ[32:]


@pytest.mark.parametrize("iv", [b"", bytes(15), bytes(17)])
def test_iv_16_bayt_olmali(iv):
    with pytest.raises(InvalidInputError):
        cbc_encrypt(ANAHTAR, iv, b"x")


def test_sifreli_metin_blok_kati_olmali():
    with pytest.raises(DecryptionError):
        cbc_decrypt(ANAHTAR, IV, b"x" * 17)
