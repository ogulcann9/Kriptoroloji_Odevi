"""GF(2^8) sonlu cisim aritmetiği – AES'in matematiksel temeli.

Dayandığı standart: NIST FIPS-197 Bölüm 4. Elemanlar 8 bitlik polinomlardır; toplama XOR'dur, çarpma ise
indirgenemez polinom m(x) = x^8 + x^4 + x^3 + x + 1 (0x11B) modunda yapılır.
"""

INDIRGEME_POLINOMU = 0x11B


def xtime(a: int) -> int:
    """a • {02}: bir bit sola kaydır; 8. bit taşarsa m(x) ile indirge (FIPS-197 Bölüm 4.2.1)."""
    a <<= 1
    if a & 0x100:
        a ^= INDIRGEME_POLINOMU
    return a


def gf_multiply(a: int, b: int) -> int:
    """GF(2^8) çarpımı: b'nin her 1 biti için a'nın uygun xtime kuvveti toplanır (rus köylüsü yöntemi)."""
    sonuc = 0
    while b:
        if b & 1:
            sonuc ^= a
        a = xtime(a)
        b >>= 1
    return sonuc


def gf_inverse(a: int) -> int:
    """Çarpımsal ters: GF(2^8)* grubunun mertebesi 255 olduğundan a^-1 = a^254 (Fermat).

    0'ın tersi yoktur; AES S-kutusu tanımı gereği 0, 0'a eşlenir.
    """
    if a == 0:
        return 0
    sonuc, taban, us = 1, a, 254
    while us:  # kare al ve çarp (square-and-multiply)
        if us & 1:
            sonuc = gf_multiply(sonuc, taban)
        taban = gf_multiply(taban, taban)
        us >>= 1
    return sonuc
