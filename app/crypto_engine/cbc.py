"""CBC (Cipher Block Chaining) çalışma kipi – AES-256 ile.

Dayandığı standart: NIST SP 800-38A Bölüm 6.2.
Şifreleme: C0 = IV,  Ci = E_K(Pi xor Ci-1).   Çözme: Pi = D_K(Ci) xor Ci-1.
Her mesajda yeni ve rastgele bir IV kullanılmalıdır; aynı düz metin böylece farklı şifreli metin verir.
CBC tek başına bütünlük sağlamaz; bu projede her şifreli metin HMAC-SHA256 ile korunur (Encrypt-then-MAC).
"""
from .aes import BLOK_BOYU, AES256
from .errors import DecryptionError, InvalidInputError
from .padding import pkcs7_pad, pkcs7_unpad


def _xor(a: bytes, b: bytes) -> bytes:
    return bytes(x ^ y for x, y in zip(a, b))


def _iv_denetle(iv: bytes) -> None:
    if len(iv) != BLOK_BOYU:
        raise InvalidInputError("IV 16 bayt olmalıdır.")


def cbc_encrypt_raw(anahtar: bytes, iv: bytes, duz_metin: bytes) -> bytes:
    """Dolgusuz CBC şifreleme; girdi 16 baytın katı olmalıdır (SP 800-38A test vektörleri için)."""
    _iv_denetle(iv)
    if len(duz_metin) % BLOK_BOYU:
        raise InvalidInputError("Dolgusuz CBC girdisi 16 baytın katı olmalıdır.")
    aes = AES256(anahtar)
    onceki, cikti = iv, []
    for i in range(0, len(duz_metin), BLOK_BOYU):
        onceki = aes.encrypt_block(_xor(duz_metin[i:i + BLOK_BOYU], onceki))
        cikti.append(onceki)
    return b"".join(cikti)


def cbc_decrypt_raw(anahtar: bytes, iv: bytes, sifreli_metin: bytes) -> bytes:
    """Dolgusuz CBC çözme."""
    _iv_denetle(iv)
    if not sifreli_metin or len(sifreli_metin) % BLOK_BOYU:
        raise DecryptionError("Şifre çözme başarısız.")
    aes = AES256(anahtar)
    onceki, cikti = iv, []
    for i in range(0, len(sifreli_metin), BLOK_BOYU):
        blok = sifreli_metin[i:i + BLOK_BOYU]
        cikti.append(_xor(aes.decrypt_block(blok), onceki))
        onceki = blok
    return b"".join(cikti)


def cbc_encrypt(anahtar: bytes, iv: bytes, duz_metin: bytes) -> bytes:
    """AES-256-CBC + PKCS#7: uygulamanın mesaj ve gizli anahtar şifrelemede kullandığı fonksiyon."""
    return cbc_encrypt_raw(anahtar, iv, pkcs7_pad(duz_metin))


def cbc_decrypt(anahtar: bytes, iv: bytes, sifreli_metin: bytes) -> bytes:
    """Çözer ve dolguyu kaldırır. Çağıran taraf bunu yalnızca MAC/imza doğrulandıktan SONRA çağırmalıdır."""
    return pkcs7_unpad(cbc_decrypt_raw(anahtar, iv, sifreli_metin))
