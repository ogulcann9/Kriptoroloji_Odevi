"""RSA için sayı teorisi araçları – saf Python ile sıfırdan yazılmıştır.

Dayandığı standartlar: FIPS 186-5 Ek B.3 ve C.3 (asal üretimi, Miller-Rabin), RFC 8017 Bölüm 4 (I2OSP/OS2IP).
Büyük sayılarda modüler üs alma için yalnızca Python'un yerleşik pow(a, b, m) işlemi kullanılır.
"""
from .errors import InvalidInputError
from .rng import random_bytes, random_range

MILLER_RABIN_TUR = 40  # bileşik bir sayının asal sanılma olasılığı en fazla 4^-40 = 2^-80


def _kucuk_asallar(sinir: int) -> tuple:
    """Eratosthenes kalburu: ön eleme için küçük asallar."""
    isaret = bytearray([1]) * (sinir + 1)
    isaret[0:2] = b"\x00\x00"
    for i in range(2, int(sinir ** 0.5) + 1):
        if isaret[i]:
            isaret[i * i::i] = bytearray(len(isaret[i * i::i]))
    return tuple(i for i, asal in enumerate(isaret) if asal)


KUCUK_ASALLAR = _kucuk_asallar(2000)


def gcd(a: int, b: int) -> int:
    """En büyük ortak bölen (Öklid algoritması)."""
    while b:
        a, b = b, a % b
    return abs(a)


def extended_gcd(a: int, b: int) -> tuple[int, int, int]:
    """Genişletilmiş Öklid: a*x + b*y = ebob(a, b) eşitliğini sağlayan (ebob, x, y) üçlüsü."""
    eski_r, r = a, b
    eski_x, x = 1, 0
    eski_y, y = 0, 1
    while r:
        bolum = eski_r // r
        eski_r, r = r, eski_r - bolum * r
        eski_x, x = x, eski_x - bolum * x
        eski_y, y = y, eski_y - bolum * y
    return eski_r, eski_x, eski_y


def mod_inverse(a: int, m: int) -> int:
    """a'nın mod m'ye göre çarpımsal tersi: a * a^-1 ≡ 1 (mod m). RSA'da d = e^-1 mod λ(n)."""
    g, x, _ = extended_gcd(a % m, m)
    if g != 1:
        raise InvalidInputError("Modüler ters yok: sayılar aralarında asal değil.")
    return x % m


def is_probable_prime(n: int, tur: int = MILLER_RABIN_TUR) -> bool:
    """Miller-Rabin olasılıksal asallık testi (FIPS 186-5 Ek B.3.1).

    n - 1 = 2^s * d (d tek) yazılır. Rastgele a tabanı için a^d ≡ 1 veya bir r < s için
    a^(2^r * d) ≡ -1 (mod n) değilse n kesinlikle bileşiktir; a, n'nin bileşik olduğunun "tanığı"dır.
    """
    if n < 2:
        return False
    for p in KUCUK_ASALLAR:          # ucuz ön eleme: küçük asallara bölünebilen sayıları hemen ele
        if n == p:
            return True
        if n % p == 0:
            return False

    s, d = 0, n - 1
    while d % 2 == 0:
        s += 1
        d //= 2

    for _ in range(tur):
        a = random_range(2, n - 2)
        x = pow(a, d, n)
        if x == 1 or x == n - 1:
            continue
        for _ in range(s - 1):
            x = pow(x, 2, n)
            if x == n - 1:
                break
        else:
            return False             # tanık bulundu: n bileşik
    return True


def generate_prime(bit: int) -> int:
    """Tam `bit` uzunluğunda olası asal üretir.

    En üst iki bit 1 yapılır; böylece iki asalın çarpımı tam 2*bit uzunluğunda olur (RSA-2048 için
    n tam 2048 bit). En alt bit 1 yapılarak yalnızca tek sayılar denenir.
    """
    if bit < 16:
        raise InvalidInputError("Asal uzunluğu en az 16 bit olmalıdır.")
    bayt = (bit + 7) // 8
    fazla = bayt * 8 - bit
    while True:
        aday = int.from_bytes(random_bytes(bayt), "big") >> fazla
        aday |= (0b11 << (bit - 2)) | 1
        if is_probable_prime(aday):
            return aday


def i2osp(x: int, uzunluk: int) -> bytes:
    """Tam sayıyı sabit uzunlukta, büyük uçlu bayt dizisine çevirir (RFC 8017 Bölüm 4.1)."""
    if x < 0 or x >= 256 ** uzunluk:
        raise InvalidInputError("Tam sayı belirtilen uzunluğa sığmıyor.")
    return x.to_bytes(uzunluk, "big")


def os2ip(veri: bytes) -> int:
    """Bayt dizisini tam sayıya çevirir (RFC 8017 Bölüm 4.2)."""
    return int.from_bytes(veri, "big")
