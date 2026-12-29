"""Servis katmanı hataları. Mesajları doğrudan arayüzde gösterilebilecek şekilde Türkçe ve sadedir."""


class ServiceError(Exception):
    """Tüm servis hatalarının üst sınıfı."""


class ValidationError(ServiceError):
    """Kullanıcı girdisi kurala uymuyor (kullanıcı adı, parola, mesaj uzunluğu vb.)."""


class AuthenticationError(ServiceError):
    """Giriş başarısız. Kullanıcı adının var olup olmadığını belli etmemek için mesaj her zaman aynıdır."""

    def __init__(self) -> None:
        super().__init__("Kullanıcı adı veya parola hatalı.")


class AccountLockedError(ServiceError):
    """Art arda çok fazla hatalı giriş: hesap bir süre kilitli (çevrim içi kaba kuvvet / brute force koruması)."""


class AccessDeniedError(ServiceError):
    """Kullanıcı, üyesi olmadığı bir kanalda işlem yapmaya çalıştı."""


class KeyIntegrityError(ServiceError):
    """Saklanan gizli anahtar açılamadı (kayıt değiştirilmiş veya başka kullanıcıya ait)."""


class ViewOnceError(ServiceError):
    """Tek görünümlük ileti açılamaz: daha önce açılıp imha edilmiş ya da açma hakkı yok (ör. gönderenin kendisi)."""
