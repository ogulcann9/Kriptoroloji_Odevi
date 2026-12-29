"""Sabit süreli (constant-time) bayt karşılaştırması.

Normal `==` ilk farklı baytta durur; karşılaştırma süresi, doğru tahmin edilen bayt sayısını sızdırır
(zamanlama saldırısı / timing attack). Bu fonksiyon erken çıkmaz, tüm baytları her zaman gezer.
"""


def bytes_equal(a: bytes, b: bytes) -> bool:
    """İki bayt dizisini içerikten bağımsız sürede karşılaştırır."""
    # Uzunluk farkı da sonuca katılır; döngü yine de kısa olanın tamamını gezer.
    fark = len(a) ^ len(b)
    for x, y in zip(a, b):
        fark |= x ^ y
    return fark == 0
