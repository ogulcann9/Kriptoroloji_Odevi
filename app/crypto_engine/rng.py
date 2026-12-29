"""Kriptografik olarak güvenli rastgele sayı kaynağı.

Entropi, işletim sisteminin güvenli üretecinden (Windows'ta BCryptGenRandom) os.urandom ile alınır.
Tahmin edilebilir olduğu için `random` modülü hiçbir kriptografik işte kullanılmaz.
"""
import os

from .errors import InvalidInputError


def random_bytes(n: int) -> bytes:
    """n adet güvenli rastgele bayt döndürür (IV, tuz, kanal anahtarı için)."""
    if n < 0:
        raise InvalidInputError("Bayt sayısı negatif olamaz.")
    return os.urandom(n)


def random_below(n: int) -> int:
    """[0, n) aralığında düzgün dağılımlı rastgele tam sayı.

    Basit "rastgele % n" yöntemi küçük değerlere hafif bir ağırlık (modulo bias) verir. Bunun yerine
    gereken bit sayısında sayı üretilir, n'den büyükse atılıp yeniden denenir (reddetme örneklemesi).
    """
    if n <= 0:
        raise InvalidInputError("Üst sınır pozitif olmalıdır.")
    bit_sayisi = (n - 1).bit_length()
    if bit_sayisi == 0:
        return 0
    bayt_sayisi = (bit_sayisi + 7) // 8
    fazla_bit = bayt_sayisi * 8 - bit_sayisi
    while True:
        aday = int.from_bytes(os.urandom(bayt_sayisi), "big") >> fazla_bit
        if aday < n:
            return aday


def random_range(low: int, high: int) -> int:
    """[low, high] kapalı aralığında rastgele tam sayı (RSA asal adayı, Miller-Rabin tabanı için)."""
    if low > high:
        raise InvalidInputError("Alt sınır üst sınırdan büyük olamaz.")
    return low + random_below(high - low + 1)
