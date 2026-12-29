"""SHA-256 özet fonksiyonu – saf Python ile sıfırdan yazılmıştır.

Dayandığı standart: NIST FIPS 180-4 (Secure Hash Standard), Bölüm 4.1.2, 5.1.1, 6.2.
Mesaj 64 baytlık (512 bit) bloklara bölünür; her blok 64 turluk sıkıştırma fonksiyonundan geçer.
"""
import struct

from .errors import InvalidInputError

MASKE = 0xFFFFFFFF  # tüm toplamalar mod 2^32 yapılır
BLOK_BOYU = 64
OZET_BOYU = 32

# Başlangıç değerleri: ilk 8 asal sayının karekökünün kesirli kısmının ilk 32 biti (FIPS 180-4, 5.3.3).
H0 = (
    0x6A09E667, 0xBB67AE85, 0x3C6EF372, 0xA54FF53A,
    0x510E527F, 0x9B05688C, 0x1F83D9AB, 0x5BE0CD19,
)

# Tur sabitleri: ilk 64 asal sayının küpkökünün kesirli kısmının ilk 32 biti (FIPS 180-4, 4.2.2).
K = (
    0x428A2F98, 0x71374491, 0xB5C0FBCF, 0xE9B5DBA5, 0x3956C25B, 0x59F111F1, 0x923F82A4, 0xAB1C5ED5,
    0xD807AA98, 0x12835B01, 0x243185BE, 0x550C7DC3, 0x72BE5D74, 0x80DEB1FE, 0x9BDC06A7, 0xC19BF174,
    0xE49B69C1, 0xEFBE4786, 0x0FC19DC6, 0x240CA1CC, 0x2DE92C6F, 0x4A7484AA, 0x5CB0A9DC, 0x76F988DA,
    0x983E5152, 0xA831C66D, 0xB00327C8, 0xBF597FC7, 0xC6E00BF3, 0xD5A79147, 0x06CA6351, 0x14292967,
    0x27B70A85, 0x2E1B2138, 0x4D2C6DFC, 0x53380D13, 0x650A7354, 0x766A0ABB, 0x81C2C92E, 0x92722C85,
    0xA2BFE8A1, 0xA81A664B, 0xC24B8B70, 0xC76C51A3, 0xD192E819, 0xD6990624, 0xF40E3585, 0x106AA070,
    0x19A4C116, 0x1E376C08, 0x2748774C, 0x34B0BCB5, 0x391C0CB3, 0x4ED8AA4A, 0x5B9CCA4F, 0x682E6FF3,
    0x748F82EE, 0x78A5636F, 0x84C87814, 0x8CC70208, 0x90BEFFFA, 0xA4506CEB, 0xBEF9A3F7, 0xC67178F2,
)


def compress_words(durum: tuple, kelimeler: list) -> tuple:
    """Tek bir 512 bitlik bloğu (16 adet 32 bitlik kelime) işler, yeni 8 kelimelik durumu döndürür.

    PBKDF2'nin hızlı yolu bloğu doğrudan kelime listesi olarak verebilsin diye ayrı tutulmuştur.

    Hız için iki teknik kullanılır (saf Python'da her işlem pahalıdır):
    * Sağa döndürme ROTR^n(x): x, 64 bite kopyalanır (xx = x | x << 32); böylece (xx >> n) & MASKE
      tek kaydırmayla döndürmeyi verir.
    * Ch ve Maj, FIPS 180-4'teki tanımlarla eşdeğer ama daha az işlem gerektiren biçimde yazılmıştır:
      Ch(e,f,g) = g ^ (e & (f ^ g)),  Maj(a,b,c) = (a & b) | (c & (a | b)).
    """
    w = list(kelimeler)
    w.extend([0] * 48)
    # Mesaj genişletme (message schedule): 16 kelime -> 64 kelime
    for i in range(16, 64):
        x = w[i - 15]
        xx = x | (x << 32)
        y = w[i - 2]
        yy = y | (y << 32)
        s0 = ((xx >> 7) ^ (xx >> 18) ^ (x >> 3)) & MASKE     # σ0 = ROTR7 ^ ROTR18 ^ SHR3
        s1 = ((yy >> 17) ^ (yy >> 19) ^ (y >> 10)) & MASKE   # σ1 = ROTR17 ^ ROTR19 ^ SHR10
        w[i] = (w[i - 16] + s0 + w[i - 7] + s1) & MASKE

    a, b, c, d, e, f, g, h = durum
    for k, wi in zip(K, w):
        ee = e | (e << 32)
        S1 = ((ee >> 6) ^ (ee >> 11) ^ (ee >> 25)) & MASKE   # Σ1 = ROTR6 ^ ROTR11 ^ ROTR25
        t1 = h + S1 + (g ^ (e & (f ^ g))) + k + wi           # Ch: e'nin biti 1 ise f'den, 0 ise g'den
        aa = a | (a << 32)
        S0 = ((aa >> 2) ^ (aa >> 13) ^ (aa >> 22)) & MASKE   # Σ0 = ROTR2 ^ ROTR13 ^ ROTR22
        t2 = S0 + ((a & b) | (c & (a | b)))                  # Maj: üç bitin çoğunluğu
        h = g
        g = f
        f = e
        e = (d + t1) & MASKE
        d = c
        c = b
        b = a
        a = (t1 + t2) & MASKE

    return (
        (durum[0] + a) & MASKE, (durum[1] + b) & MASKE, (durum[2] + c) & MASKE, (durum[3] + d) & MASKE,
        (durum[4] + e) & MASKE, (durum[5] + f) & MASKE, (durum[6] + g) & MASKE, (durum[7] + h) & MASKE,
    )


def compress_block(durum: tuple, blok: bytes) -> tuple:
    """64 baytlık bloğu büyük uçlu (big-endian) 16 kelimeye çevirip sıkıştırır."""
    return compress_words(durum, list(struct.unpack(">16I", blok)))


def state_to_bytes(durum: tuple) -> bytes:
    return struct.pack(">8I", *durum)


class SHA256:
    """Parça parça beslenebilen SHA-256 nesnesi (update / digest / copy)."""

    block_size = BLOK_BOYU
    digest_size = OZET_BOYU

    def __init__(self, veri: bytes = b"") -> None:
        self._durum = H0
        self._tampon = b""      # henüz tam bloğa ulaşmamış baytlar
        self._uzunluk = 0       # işlenen toplam bayt sayısı (dolgudaki uzunluk alanı için)
        if veri:
            self.update(veri)

    def update(self, veri: bytes) -> "SHA256":
        if not isinstance(veri, (bytes, bytearray, memoryview)):
            raise TypeError("SHA-256 yalnızca bayt dizisi kabul eder.")
        veri = self._tampon + bytes(veri)
        self._uzunluk += len(veri) - len(self._tampon)
        tam_blok_sonu = len(veri) - (len(veri) % BLOK_BOYU)
        durum = self._durum
        for i in range(0, tam_blok_sonu, BLOK_BOYU):
            durum = compress_block(durum, veri[i:i + BLOK_BOYU])
        self._durum = durum
        self._tampon = veri[tam_blok_sonu:]
        return self

    def digest(self) -> bytes:
        """Özeti döndürür; nesnenin durumunu değiştirmez (ardından update çağrılabilir)."""
        # Dolgu (FIPS 180-4, 5.1.1): 0x80, ardından blok sonunda 8 bayt yer kalacak kadar sıfır,
        # en sonda mesajın bit cinsinden uzunluğu (64 bit, big-endian).
        bit_uzunlugu = (self._uzunluk * 8) & 0xFFFFFFFFFFFFFFFF
        sifir_sayisi = (55 - self._uzunluk) % BLOK_BOYU
        son = self._tampon + b"\x80" + b"\x00" * sifir_sayisi + struct.pack(">Q", bit_uzunlugu)
        durum = self._durum
        for i in range(0, len(son), BLOK_BOYU):
            durum = compress_block(durum, son[i:i + BLOK_BOYU])
        return state_to_bytes(durum)

    def hexdigest(self) -> str:
        return self.digest().hex()

    def copy(self) -> "SHA256":
        """Aynı ara durumdan bağımsız bir kopya (HMAC'in hazırlanmış durumunu yeniden kullanmak için)."""
        kopya = SHA256.__new__(SHA256)
        kopya._durum = self._durum
        kopya._tampon = self._tampon
        kopya._uzunluk = self._uzunluk
        return kopya

    @property
    def state(self) -> tuple:
        """Ara durum; yalnızca blok sınırında anlamlıdır (HMAC/PBKDF2 hızlı yolu kullanır)."""
        if self._tampon:
            raise InvalidInputError("Ara durum yalnızca tam blok sınırında okunabilir.")
        return self._durum


def sha256(veri: bytes) -> bytes:
    """Tek seferlik SHA-256 özeti (32 bayt)."""
    return SHA256(veri).digest()
