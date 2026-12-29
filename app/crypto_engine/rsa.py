"""RSA-2048: anahtar üretimi, CRT ile hızlı çözme, RSA-OAEP ve RSA-PSS – saf Python ile sıfırdan.

Dayandığı standartlar: RFC 8017 (PKCS #1 v2.2) – RSAES-OAEP (Bölüm 7.1), RSASSA-PSS (Bölüm 8.1),
MGF1 (Ek B.2.1); FIPS 186-5 (anahtar üretimi). Özet fonksiyonu her yerde SHA-256'dır.
"""
import struct
from dataclasses import dataclass

from .constant_time import bytes_equal
from .errors import DecryptionError, InvalidInputError
from .number_theory import gcd, generate_prime, i2osp, mod_inverse, os2ip
from .rng import random_bytes
from .sha256 import OZET_BOYU, sha256

VARSAYILAN_BIT = 2048
VARSAYILAN_E = 65537          # 2^16 + 1: küçük ve asal; şifreleme/doğrulama hızlıdır
PSS_TUZ_BOYU = 32
_GENEL_HATA = "Şifre çözme başarısız."


@dataclass(frozen=True)
class RSAPublicKey:
    n: int
    e: int

    @property
    def size_bytes(self) -> int:
        return (self.n.bit_length() + 7) // 8


@dataclass(frozen=True)
class RSAPrivateKey:
    n: int
    e: int
    d: int
    p: int
    q: int
    dp: int      # d mod (p-1)
    dq: int      # d mod (q-1)
    qinv: int    # q^-1 mod p

    @classmethod
    def from_primes(cls, p: int, q: int, e: int = VARSAYILAN_E) -> "RSAPrivateKey":
        # d, λ(n) = ekok(p-1, q-1) modunda e'nin tersidir (FIPS 186-5 bu yolu önerir).
        lam = (p - 1) * (q - 1) // gcd(p - 1, q - 1)
        d = mod_inverse(e, lam)
        return cls(n=p * q, e=e, d=d, p=p, q=q, dp=d % (p - 1), dq=d % (q - 1), qinv=mod_inverse(q, p))

    @property
    def public_key(self) -> RSAPublicKey:
        return RSAPublicKey(self.n, self.e)

    @property
    def size_bytes(self) -> int:
        return (self.n.bit_length() + 7) // 8


def generate_keypair(bit: int = VARSAYILAN_BIT, e: int = VARSAYILAN_E) -> tuple[RSAPublicKey, RSAPrivateKey]:
    """İki büyük asal p, q seçerek RSA anahtar çifti üretir."""
    yarim = bit // 2
    while True:
        p = generate_prime(yarim)
        q = generate_prime(bit - yarim)
        if p == q or gcd(p - 1, e) != 1 or gcd(q - 1, e) != 1:
            continue
        # p ve q birbirine çok yakınsa n, Fermat çarpanlarına ayırma yöntemiyle kırılabilir (FIPS 186-5).
        if abs(p - q) <= 1 << (yarim - 100):
            continue
        if (p * q).bit_length() != bit:
            continue
        if p < q:
            p, q = q, p
        gizli = RSAPrivateKey.from_primes(p, q, e)
        return gizli.public_key, gizli


# --- RSA ilkelleri (RFC 8017 Bölüm 5) ---

def rsaep(acik: RSAPublicKey, m: int) -> int:
    """Şifreleme / imza doğrulama ilkeli: c = m^e mod n."""
    if not 0 <= m < acik.n:
        raise InvalidInputError("Mesaj temsilcisi aralık dışında.")
    return pow(m, acik.e, acik.n)


def rsadp(gizli: RSAPrivateKey, c: int) -> int:
    """Çözme / imzalama ilkeli, Çin Kalan Teoremi (CRT) ile.

    m1 = c^dp mod p, m2 = c^dq mod q, h = qinv*(m1 - m2) mod p, m = m2 + h*q.
    İki küçük üs alma, tek büyük c^d mod n'den yaklaşık 3-4 kat hızlıdır.
    """
    if not 0 <= c < gizli.n:
        raise InvalidInputError("Şifreli metin temsilcisi aralık dışında.")
    m1 = pow(c, gizli.dp, gizli.p)
    m2 = pow(c, gizli.dq, gizli.q)
    h = (gizli.qinv * (m1 - m2)) % gizli.p
    m = m2 + h * gizli.q
    # Hata enjeksiyonu saldırısına karşı sonuç açık anahtarla denetlenir (hatalı CRT sonucu p'yi sızdırabilir).
    if pow(m, gizli.e, gizli.n) != c:
        raise DecryptionError(_GENEL_HATA)
    return m


def mgf1(tohum: bytes, uzunluk: int) -> bytes:
    """Maske üretim fonksiyonu MGF1-SHA256 (RFC 8017 Ek B.2.1): T = H(tohum||0) || H(tohum||1) || ..."""
    cikti = b"".join(sha256(tohum + struct.pack(">I", i)) for i in range(-(-uzunluk // OZET_BOYU)))
    return cikti[:uzunluk]


def _xor(a: bytes, b: bytes) -> bytes:
    return bytes(x ^ y for x, y in zip(a, b))


# --- RSAES-OAEP (RFC 8017 Bölüm 7.1): kanal anahtarının sarmalanması ---

def oaep_encrypt(acik: RSAPublicKey, mesaj: bytes, etiket: bytes = b"") -> bytes:
    k = acik.size_bytes
    if len(mesaj) > k - 2 * OZET_BOYU - 2:
        raise InvalidInputError("Mesaj OAEP için çok uzun.")
    l_hash = sha256(etiket)
    ps = b"\x00" * (k - len(mesaj) - 2 * OZET_BOYU - 2)
    db = l_hash + ps + b"\x01" + mesaj                       # DB = lHash || PS || 0x01 || M
    tohum = random_bytes(OZET_BOYU)                          # her şifrelemede yeni: aynı veri farklı çıktı
    masked_db = _xor(db, mgf1(tohum, k - OZET_BOYU - 1))
    masked_tohum = _xor(tohum, mgf1(masked_db, OZET_BOYU))
    em = b"\x00" + masked_tohum + masked_db                  # EM = 0x00 || maskedSeed || maskedDB
    return i2osp(rsaep(acik, os2ip(em)), k)


def oaep_decrypt(gizli: RSAPrivateKey, sifreli: bytes, etiket: bytes = b"") -> bytes:
    """OAEP çözme. Tüm hata durumları aynı genel hatayı verir (Manger saldırısına karşı, RFC 8017 7.1.2 Not)."""
    k = gizli.size_bytes
    if len(sifreli) != k or k < 2 * OZET_BOYU + 2:
        raise DecryptionError(_GENEL_HATA)
    c = os2ip(sifreli)
    if c >= gizli.n:
        raise DecryptionError(_GENEL_HATA)
    try:
        em = i2osp(rsadp(gizli, c), k)
    except InvalidInputError:
        raise DecryptionError(_GENEL_HATA) from None

    y, masked_tohum, masked_db = em[0], em[1:OZET_BOYU + 1], em[OZET_BOYU + 1:]
    tohum = _xor(masked_tohum, mgf1(masked_db, OZET_BOYU))
    db = _xor(masked_db, mgf1(tohum, k - OZET_BOYU - 1))

    # Denetimler erken çıkmadan birleştirilir: hangi adımın başarısız olduğu süreden anlaşılmasın.
    hatali = int(y != 0) | int(not bytes_equal(db[:OZET_BOYU], sha256(etiket)))
    ayirici = -1
    for i in range(OZET_BOYU, len(db)):
        bulunmadi = int(ayirici == -1)
        if bulunmadi and db[i] == 0x01:
            ayirici = i
        elif bulunmadi and db[i] != 0x00:
            hatali = 1
    hatali |= int(ayirici == -1)
    if hatali:
        raise DecryptionError(_GENEL_HATA)
    return db[ayirici + 1:]


# --- RSASSA-PSS (RFC 8017 Bölüm 8.1, EMSA-PSS Bölüm 9.1): mesaj imzası ---

def _emsa_pss_encode(mesaj: bytes, em_bit: int) -> bytes:
    em_uzunluk = -(-em_bit // 8)
    m_hash = sha256(mesaj)
    tuz = random_bytes(PSS_TUZ_BOYU)
    h = sha256(b"\x00" * 8 + m_hash + tuz)                   # H = Hash(0x00*8 || mHash || salt)
    ps = b"\x00" * (em_uzunluk - PSS_TUZ_BOYU - OZET_BOYU - 2)
    db = ps + b"\x01" + tuz
    masked_db = bytearray(_xor(db, mgf1(h, em_uzunluk - OZET_BOYU - 1)))
    masked_db[0] &= 0xFF >> (8 * em_uzunluk - em_bit)        # emBits dışındaki en soldaki bitler sıfır
    return bytes(masked_db) + h + b"\xbc"                    # EM = maskedDB || H || 0xbc


def _emsa_pss_verify(mesaj: bytes, em: bytes, em_bit: int) -> bool:
    em_uzunluk = -(-em_bit // 8)
    if len(em) != em_uzunluk or em_uzunluk < OZET_BOYU + PSS_TUZ_BOYU + 2 or em[-1] != 0xBC:
        return False
    masked_db, h = em[:em_uzunluk - OZET_BOYU - 1], em[em_uzunluk - OZET_BOYU - 1:-1]
    sol_maske = 0xFF >> (8 * em_uzunluk - em_bit)
    if masked_db[0] & ~sol_maske & 0xFF:
        return False
    db = bytearray(_xor(masked_db, mgf1(h, em_uzunluk - OZET_BOYU - 1)))
    db[0] &= sol_maske
    ps_uzunluk = em_uzunluk - OZET_BOYU - PSS_TUZ_BOYU - 2
    if any(db[:ps_uzunluk]) or db[ps_uzunluk] != 0x01:
        return False
    tuz = bytes(db[-PSS_TUZ_BOYU:])
    return bytes_equal(h, sha256(b"\x00" * 8 + sha256(mesaj) + tuz))


def pss_sign(gizli: RSAPrivateKey, mesaj: bytes) -> bytes:
    em = _emsa_pss_encode(mesaj, gizli.n.bit_length() - 1)
    return i2osp(rsadp(gizli, os2ip(em)), gizli.size_bytes)


def pss_verify(acik: RSAPublicKey, mesaj: bytes, imza: bytes) -> bool:
    """İmza geçerliyse True; her türlü bozuklukta (uzunluk, aralık, kodlama) False döner, hata fırlatmaz."""
    if len(imza) != acik.size_bytes:
        return False
    s = os2ip(imza)
    if s >= acik.n:
        return False
    em_bit = acik.n.bit_length() - 1
    m = pow(s, acik.e, acik.n)
    if m.bit_length() > em_bit:
        return False
    return _emsa_pss_verify(mesaj, i2osp(m, -(-em_bit // 8)), em_bit)


# --- Anahtar serileştirme: uzunluk önekli büyük uçlu tam sayılar ---
# Biçim: SÜRÜM_ETİKETİ || (4 bayt uzunluk || sayı)*.  Gizli anahtar bayt dizisi depoya
# yalnızca paroladan türetilen anahtarla şifrelenmiş olarak yazılır (Faz 5).

_ACIK_ETIKET = b"RSAPUB1\x00"
_GIZLI_ETIKET = b"RSAPRV1\x00"


def _sayilari_paketle(etiket: bytes, sayilar: list) -> bytes:
    parcalar = [etiket]
    for x in sayilar:
        b = x.to_bytes(max(1, (x.bit_length() + 7) // 8), "big")
        parcalar.append(struct.pack(">I", len(b)) + b)
    return b"".join(parcalar)


def _sayilari_ac(etiket: bytes, veri: bytes, adet: int) -> list:
    if not veri.startswith(etiket):
        raise InvalidInputError("Geçersiz anahtar biçimi.")
    konum, sayilar = len(etiket), []
    for _ in range(adet):
        if konum + 4 > len(veri):
            raise InvalidInputError("Geçersiz anahtar biçimi.")
        (uzunluk,) = struct.unpack(">I", veri[konum:konum + 4])
        konum += 4
        if uzunluk == 0 or konum + uzunluk > len(veri):
            raise InvalidInputError("Geçersiz anahtar biçimi.")
        sayilar.append(int.from_bytes(veri[konum:konum + uzunluk], "big"))
        konum += uzunluk
    if konum != len(veri):
        raise InvalidInputError("Geçersiz anahtar biçimi.")
    return sayilar


def public_key_to_bytes(acik: RSAPublicKey) -> bytes:
    return _sayilari_paketle(_ACIK_ETIKET, [acik.n, acik.e])


def public_key_from_bytes(veri: bytes) -> RSAPublicKey:
    n, e = _sayilari_ac(_ACIK_ETIKET, veri, 2)
    return RSAPublicKey(n, e)


def private_key_to_bytes(gizli: RSAPrivateKey) -> bytes:
    return _sayilari_paketle(_GIZLI_ETIKET, [gizli.n, gizli.e, gizli.d, gizli.p, gizli.q,
                                             gizli.dp, gizli.dq, gizli.qinv])


def private_key_from_bytes(veri: bytes) -> RSAPrivateKey:
    n, e, d, p, q, dp, dq, qinv = _sayilari_ac(_GIZLI_ETIKET, veri, 8)
    if p * q != n:
        raise InvalidInputError("Geçersiz anahtar biçimi.")
    return RSAPrivateKey(n, e, d, p, q, dp, dq, qinv)
