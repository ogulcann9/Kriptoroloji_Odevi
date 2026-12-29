"""HMAC-SHA256 mesaj doğrulama kodu – saf Python ile sıfırdan yazılmıştır.

Dayandığı standartlar: RFC 2104 (HMAC), NIST FIPS 198-1; test vektörleri RFC 4231.
HMAC(K, m) = H((K' xor opad) || H((K' xor ipad) || m)),  ipad = 0x36..., opad = 0x5c...
"""
from .constant_time import bytes_equal
from .sha256 import BLOK_BOYU, SHA256, sha256

IPAD = 0x36
OPAD = 0x5C


class HMACSHA256:
    """Anahtarı bir kez hazırlanan HMAC-SHA256.

    (K' xor ipad) ve (K' xor opad) blokları tam 64 bayt olduğundan, bunları işledikten sonraki SHA-256
    ara durumları saklanır ve her hesaplamada yalnızca kopyalanır. PBKDF2 binlerce kez HMAC
    çağırdığından bu, her çağrıda iki sıkıştırma turundan tasarruf sağlar.
    """

    def __init__(self, anahtar: bytes) -> None:
        if not isinstance(anahtar, (bytes, bytearray)):
            raise TypeError("HMAC anahtarı bayt dizisi olmalıdır.")
        # Blok boyundan uzun anahtar önce özetlenir, kısa anahtar sıfırla doldurulur (RFC 2104, Bölüm 2).
        if len(anahtar) > BLOK_BOYU:
            anahtar = sha256(bytes(anahtar))
        anahtar = bytes(anahtar).ljust(BLOK_BOYU, b"\x00")
        self._ic = SHA256(bytes(b ^ IPAD for b in anahtar))
        self._dis = SHA256(bytes(b ^ OPAD for b in anahtar))

    @property
    def inner_state(self) -> tuple:
        return self._ic.state

    @property
    def outer_state(self) -> tuple:
        return self._dis.state

    def compute(self, mesaj: bytes) -> bytes:
        """32 baytlık HMAC etiketini döndürür."""
        ic = self._ic.copy()
        ic.update(mesaj)
        dis = self._dis.copy()
        dis.update(ic.digest())
        return dis.digest()

    def verify(self, mesaj: bytes, etiket: bytes) -> bool:
        """Etiketi sabit süreli karşılaştırmayla doğrular (zamanlama saldırısına karşı)."""
        return bytes_equal(self.compute(mesaj), etiket)


def hmac_sha256(anahtar: bytes, mesaj: bytes) -> bytes:
    """Tek seferlik HMAC-SHA256."""
    return HMACSHA256(anahtar).compute(mesaj)
