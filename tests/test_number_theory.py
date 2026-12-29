"""Sayı teorisi testleri: Miller-Rabin, genişletilmiş Öklid, modüler ters, asal üretimi, I2OSP/OS2IP."""
import pytest

from app.crypto_engine.errors import InvalidInputError
from app.crypto_engine.number_theory import (
    extended_gcd, gcd, generate_prime, i2osp, is_probable_prime, mod_inverse, os2ip,
)

BILINEN_ASALLAR = [
    2, 3, 5, 7, 97, 7919, 104729,
    2**31 - 1, 2**61 - 1, 2**89 - 1, 2**127 - 1,      # Mersenne asalları
    2**521 - 1,                                       # 521 bit Mersenne asalı
]

BILINEN_BILESIKLER = [
    0, 1, 4, 9, 100, 7917,
    561, 1105, 1729, 2465, 41041, 825265,             # Carmichael sayıları (Fermat testini kandırır)
    2047, 3215031751,                                 # 2 tabanına göre güçlü yalancı asallar
    (2**61 - 1) * (2**89 - 1),                        # iki büyük asalın çarpımı
    2**127 + 1, 2**521 - 3,
]


@pytest.mark.parametrize("n", BILINEN_ASALLAR)
def test_asallar_taninir(n):
    assert is_probable_prime(n)


@pytest.mark.parametrize("n", BILINEN_BILESIKLER)
def test_bilesikler_reddedilir(n):
    assert not is_probable_prime(n)


def test_genisletilmis_oklid_ve_mod_ters():
    g, x, y = extended_gcd(240, 46)
    assert g == 2 and 240 * x + 46 * y == 2
    assert gcd(65537, 3120) == 1
    assert mod_inverse(17, 3120) == 2753            # ders kitaplarındaki klasik RSA örneği
    assert mod_inverse(3, 11) == 4
    with pytest.raises(InvalidInputError):
        mod_inverse(6, 9)                           # ortak bölen varsa ters yoktur


@pytest.mark.parametrize("bit", [64, 256, 512])
def test_asal_uretimi_istenen_bit_uzunlugunda(bit):
    p = generate_prime(bit)
    assert p.bit_length() == bit
    assert p >> (bit - 2) == 0b11                   # en üst iki bit 1: p*q tam 2*bit uzunluğunda olur
    assert is_probable_prime(p)


def test_i2osp_os2ip():
    assert i2osp(0x0102, 4) == b"\x00\x00\x01\x02"
    assert os2ip(b"\x00\x00\x01\x02") == 0x0102
    assert os2ip(i2osp(2**2047 + 12345, 256)) == 2**2047 + 12345
    with pytest.raises(InvalidInputError):
        i2osp(256, 1)                               # sayı belirtilen uzunluğa sığmıyor
