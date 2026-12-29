"""PKCS#7 dolgu (padding) – blok şifrelerin mesajı 16 baytın katına tamamlaması için.

Dayandığı standart: RFC 5652 Bölüm 6.3. Eksik n bayt, değeri n olan n adet baytla doldurulur; mesaj zaten
blok katıysa tam bir blok (16 adet 0x10) eklenir, böylece dolgu her zaman tek anlamlı kaldırılabilir.
"""
from .errors import DecryptionError

BLOK_BOYU = 16


def pkcs7_pad(veri: bytes, blok_boyu: int = BLOK_BOYU) -> bytes:
    n = blok_boyu - (len(veri) % blok_boyu)
    return veri + bytes([n]) * n


def pkcs7_unpad(veri: bytes, blok_boyu: int = BLOK_BOYU) -> bytes:
    """Dolguyu doğrulayıp kaldırır; her türlü bozuklukta aynı genel hatayı verir.

    Denetim ilk hatada durmaz, son bloğun tamamına bakar. Uygulamada MAC zaten şifre çözmeden önce
    doğrulandığı için dolgu kâhini saldırısı mümkün değildir; bu ek bir savunma katmanıdır.
    """
    if not veri or len(veri) % blok_boyu:
        raise DecryptionError("Şifre çözme başarısız.")
    n = veri[-1]
    gecersiz = int(n == 0) | int(n > blok_boyu)
    son_blok = veri[-blok_boyu:]
    for i in range(blok_boyu):
        # Son n bayt (i >= blok_boyu - n) n'e eşit olmalı; diğerleri sonucu etkilemez.
        dolgu_icinde = int(i >= blok_boyu - n)
        gecersiz |= dolgu_icinde & int(son_blok[i] != n)
    if gecersiz:
        raise DecryptionError("Şifre çözme başarısız.")
    return veri[:-n]
