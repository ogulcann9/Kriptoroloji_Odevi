"""PBKDF2-HMAC-SHA256 ve HKDF-SHA256 testleri.

RFC 6070 yalnızca SHA-1 vektörleri içerir; aynı girdilerin SHA-256 sürümleri yaygın olarak yayımlanmış
referans değerlerdir. Ek olarak RFC 7914 Bölüm 11'deki resmi PBKDF2-HMAC-SHA256 vektörleri kullanılır.
"""
import pytest

from app.crypto_engine.errors import InvalidInputError
from app.crypto_engine.kdf import hkdf_expand, hkdf_extract, pbkdf2_hmac_sha256

RFC6070_SHA256 = [
    (b"password", b"salt", 1, 32,
     "120fb6cffcf8b32c43e7225256c4f837a86548c92ccc35480805987cb70be17b"),
    (b"password", b"salt", 2, 32,
     "ae4d0c95af6b46d32d0adff928f06dd02a303f8ef3c251dfd6e2d85a95474c43"),
    (b"password", b"salt", 4096, 32,
     "c5e478d59288c841aa530db6845c4c8d962893a001ce4e11a4963873aa98134a"),
    # Çıktı 32 bayttan uzun: ikinci blok (i = 2) da hesaplanmalı
    (b"passwordPASSWORDpassword", b"saltSALTsaltSALTsaltSALTsaltSALTsalt", 4096, 40,
     "348c89dbcbd32b2f32d814b8116e84cf2b17347ebc1800181c4e2a1fb8dd53e1c635518c7dac47e9"),
    # Parola ve tuz içinde sıfır baytı
    (b"pass\x00word", b"sa\x00lt", 4096, 16, "89b69d0516f829893c696226650a8687"),
]


@pytest.mark.parametrize("parola, tuz, tekrar, uzunluk, beklenen", RFC6070_SHA256)
def test_rfc6070_sha256_surumleri(parola, tuz, tekrar, uzunluk, beklenen):
    assert pbkdf2_hmac_sha256(parola, tuz, tekrar, uzunluk).hex() == beklenen


def test_rfc7914_bolum11_vektor1():
    beklenen = ("55ac046e56e3089fec1691c22544b605f94185216dde0465e68b9d57c20dacbc"
                "49ca9cccf179b645991664b39d77ef317c71b845b1e30bd509112041d3a19783")
    assert pbkdf2_hmac_sha256(b"passwd", b"salt", 1, 64).hex() == beklenen


def test_rfc7914_bolum11_vektor2_80000_tekrar():
    # Yüksek tekrar sayılı resmi vektör; hızlı yolun (ön hazırlanmış HMAC durumu) doğruluğunu kanıtlar
    beklenen = ("4ddcd8f60b98be21830cee5ef22701f9641a4418d04c0414aeff08876b34ab56"
                "a1d425a1225833549adb841b51c9b3176a272bdebba1d078478f62b397f33c8d")
    assert pbkdf2_hmac_sha256(b"Password", b"NaCl", 80000, 64).hex() == beklenen


@pytest.mark.parametrize("tekrar, uzunluk", [(0, 32), (-1, 32), (1, 0)])
def test_gecersiz_parametre(tekrar, uzunluk):
    with pytest.raises(InvalidInputError):
        pbkdf2_hmac_sha256(b"p", b"s", tekrar, uzunluk)


# --- HKDF-SHA256 (RFC 5869): tek PBKDF2 çıktısından birbirinden bağımsız alt anahtarlar türetmek için ---

def test_rfc5869_durum1():
    ikm = b"\x0b" * 22
    tuz = bytes(range(0x0D))
    bilgi = bytes(range(0xF0, 0xFA))
    prk = hkdf_extract(tuz, ikm)
    assert prk.hex() == "077709362c2e32df0ddc3f0dc47bba6390b6c73bb50f9c3122ec844ad7c2b3e5"
    okm = hkdf_expand(prk, bilgi, 42)
    assert okm.hex() == ("3cb25f25faacd57a90434f64d0362f2a2d2d0a90cf1a5a4c5db02d56ecc4c5bf"
                         "34007208d5b887185865")


def test_hkdf_farkli_etiket_bagimsiz_anahtar():
    prk = hkdf_extract(b"tuz", b"ana anahtar")
    assert hkdf_expand(prk, b"dogrulayici", 32) != hkdf_expand(prk, b"anahtar-sifreleme", 32)
    with pytest.raises(InvalidInputError):
        hkdf_expand(prk, b"x", 255 * 32 + 1)
