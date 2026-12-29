"""Depo (repository) sınıfları: SQL yalnızca burada yazılır, üst katmanlar dataclass nesneleriyle çalışır.

Depolar şifreleme yapmaz ve düz metin görmez; kendilerine verilen baytları (özet, şifreli anahtar,
şifreli mesaj) olduğu gibi saklar. Tüm sorgular parametrelidir (SQL enjeksiyonuna karşı).
Her yöntem kendi transaction() bloğunu açar; servis katmanı bunları dıştan tek bir transaction() içine
alırsa iç bloklar SAVEPOINT olur ve hata durumunda hepsi birlikte geri alınır.
"""
from dataclasses import dataclass
from datetime import datetime

from .database import Database


def _b(deger) -> bytes:
    return bytes(deger) if deger is not None else None


# --- Kayıt nesneleri ---

@dataclass(frozen=True)
class NewUser:
    username: str
    display_name: str
    password_salt: bytes
    password_verifier: bytes
    kdf_iterations: int
    wrap_public_key: bytes
    wrap_private_key_enc: bytes
    sign_public_key: bytes
    sign_private_key_enc: bytes


@dataclass(frozen=True)
class UserRecord:
    id: int
    username: str
    display_name: str
    password_salt: bytes
    password_verifier: bytes
    kdf_iterations: int
    wrap_public_key: bytes
    wrap_private_key_enc: bytes
    sign_public_key: bytes
    sign_private_key_enc: bytes
    failed_attempts: int
    locked_until: datetime | None
    theme: str
    created_at: datetime
    last_failed_at: datetime | None = None


@dataclass(frozen=True)
class ChannelRecord:
    id: int
    code: str
    user_low_id: int
    user_high_id: int
    created_at: datetime

    def has_member(self, user_id: int) -> bool:
        return user_id in (self.user_low_id, self.user_high_id)

    def other_member(self, user_id: int) -> int:
        return self.user_high_id if user_id == self.user_low_id else self.user_low_id


@dataclass(frozen=True)
class MessageRecord:
    id: int
    channel_id: int
    sender_id: int
    sender_username: str
    iv: bytes | None                    # tek görünümlük ileti imha edildiyse None
    ciphertext: bytes | None
    mac: bytes | None
    signature: bytes
    view_once: bool
    destroyed_at: datetime | None
    created_at: datetime


_KULLANICI_SUTUNLARI = (
    "id, username, display_name, password_salt, password_verifier, kdf_iterations, wrap_public_key, "
    "wrap_private_key_enc, sign_public_key, sign_private_key_enc, failed_attempts, locked_until, theme, created_at, "
    "last_failed_at"
)


def _kullanici(satir) -> UserRecord | None:
    if satir is None:
        return None
    s = list(satir)
    for i in (3, 4, 6, 7, 8, 9):
        s[i] = _b(s[i])
    return UserRecord(*s)


# --- Depolar ---

class UserRepository:
    def __init__(self, db: Database) -> None:
        self._db = db

    def create(self, yeni: NewUser) -> UserRecord:
        with self._db.transaction() as c:
            satir = c.execute(
                f"""INSERT INTO users (username, display_name, password_salt, password_verifier, kdf_iterations,
                        wrap_public_key, wrap_private_key_enc, sign_public_key, sign_private_key_enc)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING {_KULLANICI_SUTUNLARI}""",
                (yeni.username, yeni.display_name, yeni.password_salt, yeni.password_verifier,
                 yeni.kdf_iterations, yeni.wrap_public_key, yeni.wrap_private_key_enc,
                 yeni.sign_public_key, yeni.sign_private_key_enc),
            ).fetchone()
        return _kullanici(satir)

    def get_by_id(self, user_id: int) -> UserRecord | None:
        with self._db.transaction() as c:
            return _kullanici(c.execute(f"SELECT {_KULLANICI_SUTUNLARI} FROM users WHERE id = %s",
                                        (user_id,)).fetchone())

    def get_by_username(self, username: str) -> UserRecord | None:
        with self._db.transaction() as c:
            return _kullanici(c.execute(f"SELECT {_KULLANICI_SUTUNLARI} FROM users WHERE username = %s",
                                        (username,)).fetchone())

    def list_all(self) -> list[UserRecord]:
        with self._db.transaction() as c:
            return [_kullanici(s) for s in c.execute(f"SELECT {_KULLANICI_SUTUNLARI} FROM users ORDER BY id")]

    def update_credentials(self, user_id: int, tuz: bytes, dogrulayici: bytes, tekrar: int,
                           wrap_gizli_sifreli: bytes, sign_gizli_sifreli: bytes) -> None:
        """Parola değişikliği: yeni doğrulayıcı ve yeni parolayla yeniden şifrelenmiş gizli anahtarlar."""
        with self._db.transaction() as c:
            c.execute(
                """UPDATE users SET password_salt = %s, password_verifier = %s, kdf_iterations = %s,
                       wrap_private_key_enc = %s, sign_private_key_enc = %s WHERE id = %s""",
                (tuz, dogrulayici, tekrar, wrap_gizli_sifreli, sign_gizli_sifreli, user_id),
            )

    def register_failed_login(self, user_id: int, lock_seconds: int | None) -> None:
        with self._db.transaction() as c:
            c.execute(
                """UPDATE users SET failed_attempts = failed_attempts + 1, last_failed_at = now(),
                       locked_until = CASE WHEN %(sure)s::int IS NULL THEN locked_until
                                           ELSE now() + make_interval(secs => %(sure)s::int) END
                   WHERE id = %(id)s""",
                {"sure": lock_seconds, "id": user_id},
            )

    def reset_failed_logins(self, user_id: int) -> None:
        with self._db.transaction() as c:
            c.execute("UPDATE users SET failed_attempts = 0, locked_until = NULL, last_failed_at = NULL "
                      "WHERE id = %s", (user_id,))

    def expire_failed_logins(self, user_id: int, window_seconds: int) -> bool:
        """Süresi dolmuş kilidi ya da pencere dışında kalmış eski hataları sıfırlar (veritabanı saatiyle).
        Aktif kilide dokunmaz. Sıfırlama yapıldıysa True döner."""
        with self._db.transaction() as c:
            sonuc = c.execute(
                f"""UPDATE users SET failed_attempts = 0, locked_until = NULL, last_failed_at = NULL
                    WHERE id = %(id)s AND {_ZAMAN_ASIMI_KOSULU}""",
                {"id": user_id, "pencere": window_seconds},
            )
            return sonuc.rowcount > 0

    def set_theme(self, user_id: int, tema: str) -> None:
        with self._db.transaction() as c:
            c.execute("UPDATE users SET theme = %s WHERE id = %s", (tema, user_id))


# Kilit süresi dolmuşsa ya da kilit yokken son hatanın üzerinden pencere kadar zaman geçmişse sayaç
# zaman aşımına uğrar. Son hata anı bilinmeyen eski kayıtlar da (geçişten önce) zaman aşımına uğramış sayılır.
_ZAMAN_ASIMI_KOSULU = """(
    (locked_until IS NOT NULL AND locked_until <= now())
    OR (locked_until IS NULL AND failed_attempts > 0
        AND (last_failed_at IS NULL OR last_failed_at <= now() - make_interval(secs => %(pencere)s::int))))"""


class LoginGuardRepository:
    """Kayıtlı olmayan kullanıcı adlarının hatalı giriş sayacı ve kilidi (numaralandırma koruması)."""

    def __init__(self, db: Database) -> None:
        self._db = db

    def get(self, username: str) -> tuple[int, datetime | None]:
        with self._db.transaction() as c:
            satir = c.execute("SELECT failed_attempts, locked_until FROM login_guards WHERE username = %s",
                              (username,)).fetchone()
        return (satir[0], satir[1]) if satir else (0, None)

    def register_failed(self, username: str, lock_seconds: int | None) -> None:
        with self._db.transaction() as c:
            c.execute(
                """INSERT INTO login_guards (username, failed_attempts, last_failed_at, locked_until)
                   VALUES (%(ad)s, 1, now(), CASE WHEN %(sure)s::int IS NULL THEN NULL
                                          ELSE now() + make_interval(secs => %(sure)s::int) END)
                   ON CONFLICT (username) DO UPDATE SET
                       failed_attempts = login_guards.failed_attempts + 1, last_failed_at = now(),
                       locked_until = CASE WHEN %(sure)s::int IS NULL THEN login_guards.locked_until
                                           ELSE now() + make_interval(secs => %(sure)s::int) END""",
                {"ad": username, "sure": lock_seconds},
            )

    def reset(self, username: str) -> None:
        with self._db.transaction() as c:
            c.execute("DELETE FROM login_guards WHERE username = %s", (username,))

    def expire(self, username: str, window_seconds: int) -> None:
        """Zaman aşımına uğramış kaydı siler (kurallar kullanıcı tablosundakiyle aynı)."""
        with self._db.transaction() as c:
            c.execute(f"DELETE FROM login_guards WHERE username = %(ad)s AND {_ZAMAN_ASIMI_KOSULU}",
                      {"ad": username, "pencere": window_seconds})


class ChannelRepository:
    def __init__(self, db: Database) -> None:
        self._db = db

    _SUTUNLAR = "id, code, user_low_id, user_high_id, created_at"

    def create(self, user1_id: int, user2_id: int, code: str) -> ChannelRecord:
        alt, ust = sorted((user1_id, user2_id))
        with self._db.transaction() as c:
            satir = c.execute(
                f"INSERT INTO channels (code, user_low_id, user_high_id) VALUES (%s, %s, %s) RETURNING {self._SUTUNLAR}",
                (code, alt, ust),
            ).fetchone()
        return ChannelRecord(*satir)

    def get(self, channel_id: int) -> ChannelRecord | None:
        with self._db.transaction() as c:
            satir = c.execute(f"SELECT {self._SUTUNLAR} FROM channels WHERE id = %s", (channel_id,)).fetchone()
        return ChannelRecord(*satir) if satir else None

    def get_between(self, user1_id: int, user2_id: int) -> ChannelRecord | None:
        alt, ust = sorted((user1_id, user2_id))
        with self._db.transaction() as c:
            satir = c.execute(f"SELECT {self._SUTUNLAR} FROM channels WHERE user_low_id = %s AND user_high_id = %s",
                              (alt, ust)).fetchone()
        return ChannelRecord(*satir) if satir else None

    def list_for_user(self, user_id: int) -> list[ChannelRecord]:
        with self._db.transaction() as c:
            return [ChannelRecord(*s) for s in c.execute(
                f"SELECT {self._SUTUNLAR} FROM channels WHERE %s IN (user_low_id, user_high_id) ORDER BY id",
                (user_id,))]

    def list_all(self) -> list[ChannelRecord]:
        with self._db.transaction() as c:
            return [ChannelRecord(*s) for s in c.execute(f"SELECT {self._SUTUNLAR} FROM channels ORDER BY id")]


class ChannelKeyRepository:
    def __init__(self, db: Database) -> None:
        self._db = db

    def add(self, channel_id: int, user_id: int, sarmal_anahtar: bytes) -> None:
        with self._db.transaction() as c:
            c.execute("INSERT INTO channel_keys (channel_id, user_id, wrapped_key) VALUES (%s, %s, %s)",
                      (channel_id, user_id, sarmal_anahtar))

    def get(self, channel_id: int, user_id: int) -> bytes | None:
        with self._db.transaction() as c:
            satir = c.execute("SELECT wrapped_key FROM channel_keys WHERE channel_id = %s AND user_id = %s",
                              (channel_id, user_id)).fetchone()
        return _b(satir[0]) if satir else None


class MessageRepository:
    def __init__(self, db: Database) -> None:
        self._db = db

    _SECIM = """SELECT m.id, m.channel_id, m.sender_id, u.username, m.iv, m.ciphertext, m.mac, m.signature,
                       m.view_once, m.destroyed_at, m.created_at
                FROM messages m JOIN users u ON u.id = m.sender_id"""

    @staticmethod
    def _kayit(s) -> MessageRecord:
        return MessageRecord(s[0], s[1], s[2], s[3], _b(s[4]), _b(s[5]), _b(s[6]), _b(s[7]), s[8], s[9], s[10])

    def add(self, channel_id: int, sender_id: int, iv: bytes, sifreli: bytes, mac: bytes, imza: bytes,
            view_once: bool = False) -> MessageRecord:
        with self._db.transaction() as c:
            yeni_id = c.execute(
                """INSERT INTO messages (channel_id, sender_id, iv, ciphertext, mac, signature, view_once)
                   VALUES (%s, %s, %s, %s, %s, %s, %s) RETURNING id""",
                (channel_id, sender_id, iv, sifreli, mac, imza, view_once),
            ).fetchone()[0]
            return self._kayit(c.execute(f"{self._SECIM} WHERE m.id = %s", (yeni_id,)).fetchone())

    def get(self, message_id: int) -> MessageRecord | None:
        with self._db.transaction() as c:
            satir = c.execute(f"{self._SECIM} WHERE m.id = %s", (message_id,)).fetchone()
        return self._kayit(satir) if satir else None

    def destroy(self, message_id: int) -> bool:
        """Kriptografik imha: tek görünümlük iletinin iv, ciphertext ve mac alanlarını kalıcı olarak boşaltır.
        Koşullu UPDATE yalnızca bir kez başarılı olur; aynı ileti iki kez açılmaya çalışılırsa ikincisi False alır."""
        with self._db.transaction() as c:
            return c.execute(
                """UPDATE messages SET iv = NULL, ciphertext = NULL, mac = NULL, destroyed_at = now()
                   WHERE id = %s AND view_once AND destroyed_at IS NULL""", (message_id,)).rowcount == 1

    def list_for_channel(self, channel_id: int) -> list[MessageRecord]:
        with self._db.transaction() as c:
            return [self._kayit(s) for s in c.execute(f"{self._SECIM} WHERE m.channel_id = %s ORDER BY m.id",
                                                       (channel_id,))]

    def revision(self, channel_id: int) -> tuple[int, int, int]:
        """(mesaj sayısı, en büyük kimlik, imha edilen sayısı): arayüz yalnızca bu değişince kanalı yeniden okur."""
        with self._db.transaction() as c:
            satir = c.execute(
                """SELECT count(*), COALESCE(max(id), 0), count(destroyed_at) FROM messages
                   WHERE channel_id = %s""", (channel_id,)).fetchone()
        return int(satir[0]), int(satir[1]), int(satir[2])


class ReadMarkerRepository:
    def __init__(self, db: Database) -> None:
        self._db = db

    def mark_read(self, user_id: int, channel_id: int, son_mesaj_id: int) -> None:
        with self._db.transaction() as c:
            c.execute(
                """INSERT INTO read_markers (user_id, channel_id, last_read_message_id) VALUES (%s, %s, %s)
                   ON CONFLICT (user_id, channel_id) DO UPDATE
                   SET last_read_message_id = GREATEST(read_markers.last_read_message_id, EXCLUDED.last_read_message_id)""",
                (user_id, channel_id, son_mesaj_id),
            )

    def unread_count(self, user_id: int, channel_id: int) -> int:
        """Kullanıcının o kanalda okumadığı, başkasının gönderdiği mesaj sayısı."""
        with self._db.transaction() as c:
            return c.execute(
                """SELECT count(*) FROM messages m
                   WHERE m.channel_id = %(k)s AND m.sender_id <> %(u)s
                     AND m.id > COALESCE((SELECT last_read_message_id FROM read_markers
                                          WHERE user_id = %(u)s AND channel_id = %(k)s), 0)""",
                {"k": channel_id, "u": user_id},
            ).fetchone()[0]
