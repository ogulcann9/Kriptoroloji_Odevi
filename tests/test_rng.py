"""Güvenli rastgele sayı kaynağı testleri (os.urandom sarmalayıcısı)."""
import pytest

from app.crypto_engine.errors import InvalidInputError
from app.crypto_engine.rng import random_below, random_bytes, random_range


def test_istenen_uzunlukta_bayt():
    for n in (0, 1, 16, 32, 64):
        assert len(random_bytes(n)) == n


def test_tekrar_etmeyen_degerler():
    # 16 baytlık 1000 değerin çakışma olasılığı ihmal edilebilir; çakışma kaynağın bozuk olduğunu gösterir
    degerler = {random_bytes(16) for _ in range(1000)}
    assert len(degerler) == 1000


def test_random_below_aralik_ve_kapsama():
    sonuclar = [random_below(10) for _ in range(2000)]
    assert all(0 <= x < 10 for x in sonuclar)
    assert set(sonuclar) == set(range(10))  # reddetme örneklemesi tüm değerlere ulaşabilmeli


def test_random_range_sinirlar():
    sonuclar = {random_range(5, 8) for _ in range(500)}
    assert sonuclar == {5, 6, 7, 8}
    buyuk = random_range(2**2047, 2**2048 - 1)
    assert 2**2047 <= buyuk <= 2**2048 - 1


@pytest.mark.parametrize("cagri", [lambda: random_bytes(-1), lambda: random_below(0),
                                   lambda: random_range(5, 4)])
def test_gecersiz_girdi(cagri):
    with pytest.raises(InvalidInputError):
        cagri()
