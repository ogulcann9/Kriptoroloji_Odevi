"""Kripto motorunun hata sınıfları.

Üst katmanlar yalnızca bu sınıfları yakalar. Hata mesajları kasıtlı olarak genel tutulur: hangi adımın
başarısız olduğunu ayrıntılı söylemek saldırgana bilgi sızdırabilir (ör. dolgu kâhini saldırısı).
"""


class CryptoError(Exception):
    """Kripto motorundaki tüm hataların ortak üst sınıfı."""


class InvalidInputError(CryptoError, ValueError):
    """Geçersiz parametre: yanlış uzunlukta anahtar, negatif tekrar sayısı vb."""


class IntegrityError(CryptoError):
    """MAC veya imza doğrulaması başarısız: veri değiştirilmiş ya da sahte."""


class DecryptionError(CryptoError):
    """Şifre çözme başarısız (bozuk dolgu, hatalı OAEP vb.). Ayrıntı bilerek verilmez."""
