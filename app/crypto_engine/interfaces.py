"""Kripto motorunun soyut arayüzleri (abc.ABC).

Servis katmanı yalnızca ICryptoEngine'i tanır; hangi algoritmanın nasıl yazıldığını bilmez (bağımlılığın
tersine çevrilmesi ilkesi / Dependency Inversion). Küçük ilkel arayüzler (ISymmetricCipher vb.) cephe
sınıfına bağımlılık enjeksiyonuyla verilir; böylece bir algoritma, diğer katmanlar değişmeden değiştirilebilir.
"""
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any

# RSA anahtarları motor dışına opak nesne olarak çıkar; üst katman içlerine erişmez.
PublicKey = Any
PrivateKey = Any


@dataclass(frozen=True)
class SealedBox:
    """Encrypt-then-MAC çıktısı: depoya yalnızca bu üç alan (ve imza) yazılır, düz metin asla."""
    iv: bytes
    ciphertext: bytes
    mac: bytes


# --- İlkel arayüzler (her biri tek sorumluluk) ---

class IRandomSource(ABC):
    @abstractmethod
    def random_bytes(self, n: int) -> bytes: ...


class IHashFunction(ABC):
    @abstractmethod
    def digest(self, veri: bytes) -> bytes: ...


class IMessageAuthenticator(ABC):
    @abstractmethod
    def compute(self, anahtar: bytes, veri: bytes) -> bytes: ...

    @abstractmethod
    def verify(self, anahtar: bytes, veri: bytes, etiket: bytes) -> bool: ...


class IKeyDerivation(ABC):
    @abstractmethod
    def derive(self, parola: bytes, tuz: bytes, tekrar: int, uzunluk: int) -> bytes: ...

    @abstractmethod
    def expand(self, ana_anahtar: bytes, etiket: bytes, uzunluk: int) -> bytes: ...


class ISymmetricCipher(ABC):
    @abstractmethod
    def encrypt(self, anahtar: bytes, iv: bytes, veri: bytes) -> bytes: ...

    @abstractmethod
    def decrypt(self, anahtar: bytes, iv: bytes, veri: bytes) -> bytes: ...


class IKeyWrapper(ABC):
    @abstractmethod
    def generate_keypair(self) -> tuple[PublicKey, PrivateKey]: ...

    @abstractmethod
    def wrap(self, acik: PublicKey, anahtar: bytes, etiket: bytes) -> bytes: ...

    @abstractmethod
    def unwrap(self, gizli: PrivateKey, sarmal: bytes, etiket: bytes) -> bytes: ...


class ISigner(ABC):
    @abstractmethod
    def sign(self, gizli: PrivateKey, veri: bytes) -> bytes: ...

    @abstractmethod
    def verify(self, acik: PublicKey, veri: bytes, imza: bytes) -> bool: ...


# --- Cephe (facade) arayüzü: servislerin gördüğü tek kapı ---

class ICryptoEngine(ABC):
    @abstractmethod
    def random_bytes(self, n: int) -> bytes: ...

    @abstractmethod
    def fingerprint(self, veri: bytes) -> str:
        """Loglar için kısa, geri döndürülemez parmak izi (SHA-256 özetinin ilk 16 hex karakteri)."""

    @abstractmethod
    def constant_time_equals(self, a: bytes, b: bytes) -> bool: ...

    @abstractmethod
    def derive_password_key(self, parola: bytes, tuz: bytes, tekrar: int) -> bytes: ...

    @abstractmethod
    def derive_subkey(self, ana_anahtar: bytes, etiket: bytes, uzunluk: int) -> bytes: ...

    @abstractmethod
    def authenticated_payload(self, ek_veri: bytes, iv: bytes, sifreli: bytes) -> bytes: ...

    @abstractmethod
    def seal(self, enc_key: bytes, mac_key: bytes, duz_metin: bytes, ek_veri: bytes) -> SealedBox: ...

    @abstractmethod
    def open(self, enc_key: bytes, mac_key: bytes, kutu: SealedBox, ek_veri: bytes) -> bytes: ...

    @abstractmethod
    def generate_rsa_keypair(self) -> tuple[PublicKey, PrivateKey]: ...

    @abstractmethod
    def wrap_key(self, acik: PublicKey, anahtar: bytes, etiket: bytes = b"") -> bytes: ...

    @abstractmethod
    def unwrap_key(self, gizli: PrivateKey, sarmal: bytes, etiket: bytes = b"") -> bytes: ...

    @abstractmethod
    def sign(self, gizli: PrivateKey, veri: bytes) -> bytes: ...

    @abstractmethod
    def verify_signature(self, acik: PublicKey, veri: bytes, imza: bytes) -> bool: ...

    @abstractmethod
    def serialize_public_key(self, acik: PublicKey) -> bytes: ...

    @abstractmethod
    def deserialize_public_key(self, veri: bytes) -> PublicKey: ...

    @abstractmethod
    def serialize_private_key(self, gizli: PrivateKey) -> bytes: ...

    @abstractmethod
    def deserialize_private_key(self, veri: bytes) -> PrivateKey: ...
