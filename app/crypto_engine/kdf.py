"""Anahtar türetme fonksiyonları – saf Python ile sıfırdan yazılmıştır.

PBKDF2-HMAC-SHA256 (RFC 8018 Bölüm 5.2, NIST SP 800-132): paroladan yavaş ve tuzlu anahtar türetir.
DK = T1 || T2 || ...,  Ti = U1 xor U2 xor ... xor Uc,  U1 = PRF(P, S || INT(i)),  Uj = PRF(P, Uj-1)

HKDF-SHA256 (RFC 5869): tek bir güçlü ana anahtardan, farklı etiketlerle birbirinden bağımsız alt anahtarlar
türetir. Böylece girişte PBKDF2 yalnızca bir kez çalışır; parola doğrulayıcısı ve gizli anahtar şifreleme
anahtarı aynı ana anahtardan ayrı etiketlerle elde edilir ve biri diğerini açığa çıkarmaz.
"""
import struct

from .errors import InvalidInputError
from .hmac_sha256 import HMACSHA256
from .sha256 import OZET_BOYU, compress_words

# Uj-1 her zaman 32 bayttır; HMAC'in iç ve dış özetinde sıkıştırılacak blok hep aynı yapıdadır:
# 8 kelime veri + 0x80 dolgu biti + sıfırlar + uzunluk. Uzunluk = (64 bayt anahtar bloğu + 32 bayt) * 8 = 768 bit.
_DOLGU_KELIMELERI = [0x80000000, 0, 0, 0, 0, 0, 0, (64 + 32) * 8]


def pbkdf2_hmac_sha256(parola: bytes, tuz: bytes, tekrar: int, uzunluk: int = OZET_BOYU) -> bytes:
    """Paroladan `uzunluk` bayt anahtar türetir."""
    if tekrar < 1:
        raise InvalidInputError("Tekrar sayısı en az 1 olmalıdır.")
    if uzunluk < 1 or uzunluk > (2**32 - 1) * OZET_BOYU:
        raise InvalidInputError("Türetilecek anahtar uzunluğu geçersiz.")

    prf = HMACSHA256(parola)
    ic_durum, dis_durum = prf.inner_state, prf.outer_state
    blok_sayisi = -(-uzunluk // OZET_BOYU)  # yukarı yuvarlanmış bölme
    cikti = b""

    for i in range(1, blok_sayisi + 1):
        u = prf.compute(tuz + struct.pack(">I", i))      # U1 normal yoldan
        u_kelime = list(struct.unpack(">8I", u))
        t_kelime = list(u_kelime)
        # Hızlı yol: U2..Uc için HMAC doğrudan sıkıştırma fonksiyonuyla, bayta çevirmeden hesaplanır.
        for _ in range(tekrar - 1):
            ic = compress_words(ic_durum, u_kelime + _DOLGU_KELIMELERI)
            u_kelime = list(compress_words(dis_durum, list(ic) + _DOLGU_KELIMELERI))
            t_kelime = [t ^ u for t, u in zip(t_kelime, u_kelime)]
        cikti += struct.pack(">8I", *t_kelime)

    return cikti[:uzunluk]


def hkdf_extract(tuz: bytes, girdi_anahtar: bytes) -> bytes:
    """HKDF-Extract: PRK = HMAC-SHA256(tuz, IKM) (RFC 5869 Bölüm 2.2)."""
    return HMACSHA256(tuz if tuz else b"\x00" * OZET_BOYU).compute(girdi_anahtar)


def hkdf_expand(prk: bytes, bilgi: bytes, uzunluk: int) -> bytes:
    """HKDF-Expand: T(i) = HMAC(PRK, T(i-1) || bilgi || i), çıktı = T(1) || T(2) || ... (RFC 5869 Bölüm 2.3)."""
    if uzunluk < 1 or uzunluk > 255 * OZET_BOYU:
        raise InvalidInputError("HKDF çıktı uzunluğu geçersiz.")
    prf = HMACSHA256(prk)
    t, cikti = b"", b""
    for i in range(1, -(-uzunluk // OZET_BOYU) + 1):
        t = prf.compute(t + bilgi + bytes([i]))
        cikti += t
    return cikti[:uzunluk]
