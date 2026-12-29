"""HMAC-SHA256 testleri: RFC 4231 resmi test durumlarının (1-7) tamamı."""
import pytest

from app.crypto_engine.constant_time import bytes_equal
from app.crypto_engine.hmac_sha256 import HMACSHA256, hmac_sha256

UZUN_ANAHTAR = b"\xaa" * 131  # blok boyundan (64 bayt) uzun anahtar: önce özetlenmeli

RFC4231 = [
    # (durum, anahtar, veri, beklenen HMAC-SHA256)
    (1, b"\x0b" * 20, b"Hi There",
     "b0344c61d8db38535ca8afceaf0bf12b881dc200c9833da726e9376c2e32cff7"),
    (2, b"Jefe", b"what do ya want for nothing?",
     "5bdcc146bf60754e6a042426089575c75a003f089d2739839dec58b964ec3843"),
    (3, b"\xaa" * 20, b"\xdd" * 50,
     "773ea91e36800e46854db8ebd09181a72959098b3ef8c122d9635514ced565fe"),
    (4, bytes(range(1, 26)), b"\xcd" * 50,
     "82558a389a443c0ea4cc819899f2083a85f0faa3e578f8077a2e3ff46729665b"),
    (6, UZUN_ANAHTAR, b"Test Using Larger Than Block-Size Key - Hash Key First",
     "60e431591ee0b67f0d8a26aacbf5b77f8e0bc6213728c5140546040f0ee37f54"),
    (7, UZUN_ANAHTAR,
     b"This is a test using a larger than block-size key and a larger than block-size data. "
     b"The key needs to be hashed before being used by the HMAC algorithm.",
     "9b09ffa71b942fcb27635fbcd5b0e944bfdc63644f0713938a7f51535c3a35e2"),
]


@pytest.mark.parametrize("durum, anahtar, veri, beklenen", RFC4231, ids=[f"durum{d[0]}" for d in RFC4231])
def test_rfc4231(durum, anahtar, veri, beklenen):
    assert hmac_sha256(anahtar, veri).hex() == beklenen


def test_rfc4231_durum5_kesilmis_cikti():
    # Durum 5: çıktının ilk 128 biti karşılaştırılır
    assert hmac_sha256(b"\x0c" * 20, b"Test With Truncation")[:16].hex() == "a3b6167473100ee06e0c796c2955552b"


def test_hazirlanmis_durum_tekrar_kullanilabilir():
    # İç/dış durum bir kez hazırlanır; aynı nesneyle farklı mesajlar doğru sonuç vermeli
    mac = HMACSHA256(b"Jefe")
    assert mac.compute(b"what do ya want for nothing?").hex() == RFC4231[1][3]
    assert mac.compute(b"Hi There") == hmac_sha256(b"Jefe", b"Hi There")
    assert mac.compute(b"what do ya want for nothing?").hex() == RFC4231[1][3]


def test_verify_dogru_ve_bozuk_etiket():
    mac = HMACSHA256(b"anahtar")
    etiket = mac.compute(b"mesaj")
    assert mac.verify(b"mesaj", etiket)
    bozuk = bytes([etiket[0] ^ 1]) + etiket[1:]
    assert not mac.verify(b"mesaj", bozuk)
    assert not mac.verify(b"mesaj", etiket[:-1])
    assert not mac.verify(b"mesaJ", etiket)


def test_sabit_sureli_karsilastirma():
    assert bytes_equal(b"abc", b"abc")
    assert bytes_equal(b"", b"")
    assert not bytes_equal(b"abc", b"abd")
    assert not bytes_equal(b"abc", b"ab")
    assert not bytes_equal(b"\x00", b"\x80")
