"""AES-256 blok şifresi – saf Python ile sıfırdan yazılmıştır.

Dayandığı standart: NIST FIPS-197 (Rijndael). Blok 128 bit, anahtar 256 bit, 14 tur.
Her tur: SubBytes -> ShiftRows -> MixColumns -> AddRoundKey (son turda MixColumns yoktur).
S-kutusu tablodan kopyalanmaz; GF(2^8) tersi + afin dönüşümle hesaplanır (FIPS-197 Bölüm 5.1.1).
"""
from .errors import InvalidInputError
from .gf256 import gf_inverse, gf_multiply, xtime

BLOK_BOYU = 16
ANAHTAR_BOYU = 32
NK = 8    # anahtardaki 32 bitlik kelime sayısı
NR = 14   # tur sayısı
NB = 4    # durumdaki sütun sayısı


def _rotl8(x: int, n: int) -> int:
    return ((x << n) | (x >> (8 - n))) & 0xFF


def _sbox_olustur() -> tuple[tuple, tuple]:
    """S-kutusu: b = tersi(x), sonra afin dönüşüm b ^ rotl1 ^ rotl2 ^ rotl3 ^ rotl4 ^ 0x63."""
    sbox = [0] * 256
    for x in range(256):
        b = gf_inverse(x)
        sbox[x] = b ^ _rotl8(b, 1) ^ _rotl8(b, 2) ^ _rotl8(b, 3) ^ _rotl8(b, 4) ^ 0x63
    ters = [0] * 256
    for x, y in enumerate(sbox):
        ters[y] = x
    return tuple(sbox), tuple(ters)


SBOX, INV_SBOX = _sbox_olustur()

# MixColumns ve tersinde kullanılan sabit çarpımlar önceden tabloya alınır (her baytta tekrar hesaplanmasın).
_MUL2 = tuple(xtime(x) for x in range(256))
_MUL3 = tuple(_MUL2[x] ^ x for x in range(256))
_MUL9 = tuple(gf_multiply(x, 9) for x in range(256))
_MUL11 = tuple(gf_multiply(x, 11) for x in range(256))
_MUL13 = tuple(gf_multiply(x, 13) for x in range(256))
_MUL14 = tuple(gf_multiply(x, 14) for x in range(256))


def _rcon(n: int) -> list[int]:
    """Tur sabitleri: Rcon[i] = x^(i-1) GF(2^8)'de, kelimenin en anlamlı baytında."""
    degerler, r = [], 1
    for _ in range(n):
        degerler.append(r << 24)
        r = xtime(r)
    return degerler


def _sub_word(w: int) -> int:
    return (SBOX[w >> 24] << 24) | (SBOX[(w >> 16) & 0xFF] << 16) | (SBOX[(w >> 8) & 0xFF] << 8) | SBOX[w & 0xFF]


def _rot_word(w: int) -> int:
    return ((w << 8) | (w >> 24)) & 0xFFFFFFFF


def expand_key(anahtar: bytes) -> list[int]:
    """Anahtar genişletme (FIPS-197 Bölüm 5.2): 8 kelimelik anahtardan 60 kelimelik tur anahtarı üretir."""
    if len(anahtar) != ANAHTAR_BOYU:
        raise InvalidInputError("AES-256 anahtarı 32 bayt olmalıdır.")
    w = [int.from_bytes(anahtar[4 * i:4 * i + 4], "big") for i in range(NK)]
    rcon = _rcon(NB * (NR + 1) // NK + 1)
    for i in range(NK, NB * (NR + 1)):
        gecici = w[i - 1]
        if i % NK == 0:
            gecici = _sub_word(_rot_word(gecici)) ^ rcon[i // NK - 1]
        elif i % NK == 4:  # yalnızca 256 bit anahtarda olan ek SubWord adımı
            gecici = _sub_word(gecici)
        w.append(w[i - NK] ^ gecici)
    return w


# Durum (state) 16 baytlık listedir ve sütun öncelikli tutulur: s[r + 4c] = satır r, sütun c.

def _add_round_key(s: list, tur_anahtari: list) -> None:
    for i in range(16):
        s[i] ^= tur_anahtari[i]


def _sub_bytes(s: list, kutu: tuple) -> None:
    for i in range(16):
        s[i] = kutu[s[i]]


def _shift_rows(s: list) -> list:
    # r. satır r konum sola döndürülür: yeni[r, c] = eski[r, (c + r) mod 4]
    return [s[(r + 4 * ((c + r) % 4))] for c in range(4) for r in range(4)]


def _inv_shift_rows(s: list) -> list:
    return [s[(r + 4 * ((c - r) % 4))] for c in range(4) for r in range(4)]


def _mix_columns(s: list) -> None:
    # Her sütun sabit polinom a(x) = {03}x^3 + {01}x^2 + {01}x + {02} ile çarpılır (FIPS-197 5.1.3)
    for c in range(0, 16, 4):
        a0, a1, a2, a3 = s[c], s[c + 1], s[c + 2], s[c + 3]
        s[c] = _MUL2[a0] ^ _MUL3[a1] ^ a2 ^ a3
        s[c + 1] = a0 ^ _MUL2[a1] ^ _MUL3[a2] ^ a3
        s[c + 2] = a0 ^ a1 ^ _MUL2[a2] ^ _MUL3[a3]
        s[c + 3] = _MUL3[a0] ^ a1 ^ a2 ^ _MUL2[a3]


def _inv_mix_columns(s: list) -> None:
    # Ters polinom a^-1(x) = {0b}x^3 + {0d}x^2 + {09}x + {0e} (FIPS-197 5.3.3)
    for c in range(0, 16, 4):
        a0, a1, a2, a3 = s[c], s[c + 1], s[c + 2], s[c + 3]
        s[c] = _MUL14[a0] ^ _MUL11[a1] ^ _MUL13[a2] ^ _MUL9[a3]
        s[c + 1] = _MUL9[a0] ^ _MUL14[a1] ^ _MUL11[a2] ^ _MUL13[a3]
        s[c + 2] = _MUL13[a0] ^ _MUL9[a1] ^ _MUL14[a2] ^ _MUL11[a3]
        s[c + 3] = _MUL11[a0] ^ _MUL13[a1] ^ _MUL9[a2] ^ _MUL14[a3]


class AES256:
    """Tek bir anahtar için genişletilmiş tur anahtarlarını saklayan AES-256 blok şifresi."""

    block_size = BLOK_BOYU

    def __init__(self, anahtar: bytes) -> None:
        w = expand_key(anahtar)
        # Her tur anahtarı 4 kelime = 16 bayt; durumla aynı sütun öncelikli sırada bayt listesine açılır.
        self._tur_anahtarlari = [
            list(b"".join(w[4 * t + j].to_bytes(4, "big") for j in range(4))) for t in range(NR + 1)
        ]

    @staticmethod
    def _blok_denetle(blok: bytes) -> None:
        if len(blok) != BLOK_BOYU:
            raise InvalidInputError("AES blok boyu 16 bayt olmalıdır.")

    def encrypt_block(self, blok: bytes) -> bytes:
        self._blok_denetle(blok)
        k = self._tur_anahtarlari
        s = list(blok)
        _add_round_key(s, k[0])
        for tur in range(1, NR):
            _sub_bytes(s, SBOX)
            s = _shift_rows(s)
            _mix_columns(s)
            _add_round_key(s, k[tur])
        _sub_bytes(s, SBOX)          # son tur: MixColumns yok
        s = _shift_rows(s)
        _add_round_key(s, k[NR])
        return bytes(s)

    def decrypt_block(self, blok: bytes) -> bytes:
        # Ters şifre (FIPS-197 Bölüm 5.3): adımlar ters sırada, ters fonksiyonlarla uygulanır.
        self._blok_denetle(blok)
        k = self._tur_anahtarlari
        s = list(blok)
        _add_round_key(s, k[NR])
        for tur in range(NR - 1, 0, -1):
            s = _inv_shift_rows(s)
            _sub_bytes(s, INV_SBOX)
            _add_round_key(s, k[tur])
            _inv_mix_columns(s)
        s = _inv_shift_rows(s)
        _sub_bytes(s, INV_SBOX)
        _add_round_key(s, k[0])
        return bytes(s)
