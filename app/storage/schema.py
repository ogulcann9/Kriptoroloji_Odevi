"""Veritabanı şeması.

Tasarım kuralları (rehber Bölüm 2.4 ve değerlendirme Kriter 3):
* `messages` tablosunda düz metin sütunu YOKTUR; yalnızca iv, ciphertext, mac, signature saklanır.
* `users` tablosunda düz parola yoktur; tuz, PBKDF2 doğrulayıcısı ve tekrar sayısı saklanır. RSA gizli
  anahtarları yalnızca paroladan türetilen anahtarla şifrelenmiş hâlde (`*_private_key_enc`) durur.
* Her kullanıcı çifti için ayrı kanal; kanal anahtarı yalnızca iki üyenin RSA açık anahtarıyla sarmalanır.
  Üçüncü kişi için kayıt açılmasını bir tetikleyici (trigger) veritabanı düzeyinde de engeller.
* Ek özellikler (tek görünümlük ileti, giriş kilidi, okunmamış sayacı, tema) için gereken sütunlar vardır.
* Tek görünümlük ileti açıldığında iv, ciphertext ve mac NULL yapılır (kriptografik imha). `messages_imha_tutarli`
  kısıtı yalnızca tek görünümlük iletinin imha edilebileceğini ve imha edilmişse şifreli alanların gerçekten
  boş olduğunu veritabanı düzeyinde de güvenceye alır.
"""
import psycopg

TABLES = ("users", "channels", "channel_keys", "messages", "read_markers")

# İmha edilmemiş iletinin şifreli alanları dolu; imha edilmişse tek görünümlüdür ve şifreli alanları boştur.
IMHA_KOSULU = ("(destroyed_at IS NULL AND iv IS NOT NULL AND ciphertext IS NOT NULL AND mac IS NOT NULL) OR "
               "(destroyed_at IS NOT NULL AND view_once AND iv IS NULL AND ciphertext IS NULL AND mac IS NULL)")

DDL = """
CREATE TABLE users (
    id                    SERIAL PRIMARY KEY,
    username              VARCHAR(64) NOT NULL UNIQUE CHECK (username ~ '^[a-z0-9_]{3,20}$'),
    display_name          VARCHAR(50) NOT NULL CHECK (length(display_name) BETWEEN 1 AND 50),
    password_salt         BYTEA       NOT NULL,
    password_verifier     BYTEA       NOT NULL,
    kdf_iterations        INTEGER     NOT NULL CHECK (kdf_iterations > 0),
    wrap_public_key       BYTEA       NOT NULL,
    wrap_private_key_enc  BYTEA       NOT NULL,
    sign_public_key       BYTEA       NOT NULL,
    sign_private_key_enc  BYTEA       NOT NULL,
    failed_attempts       INTEGER     NOT NULL DEFAULT 0,
    locked_until          TIMESTAMPTZ,
    last_failed_at        TIMESTAMPTZ,
    theme                 VARCHAR(10) NOT NULL DEFAULT 'koyu' CHECK (theme IN ('acik', 'koyu')),
    created_at            TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE channels (
    id            SERIAL PRIMARY KEY,
    code          VARCHAR(50) NOT NULL UNIQUE,
    user_low_id   INTEGER     NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    user_high_id  INTEGER     NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
    CHECK (user_low_id < user_high_id),
    UNIQUE (user_low_id, user_high_id)
);

CREATE TABLE channel_keys (
    channel_id   INTEGER NOT NULL REFERENCES channels(id) ON DELETE CASCADE,
    user_id      INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    wrapped_key  BYTEA   NOT NULL,
    PRIMARY KEY (channel_id, user_id)
);

-- Kanal anahtarı yalnızca kanalın iki üyesi için yazılabilir (3 kullanıcı izolasyonu, ikinci savunma hattı).
CREATE FUNCTION channel_key_member_guard() RETURNS trigger AS $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM channels c WHERE c.id = NEW.channel_id
                   AND NEW.user_id IN (c.user_low_id, c.user_high_id)) THEN
        RAISE EXCEPTION 'Kanal anahtari yalnizca kanal uyelerine yazilabilir';
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER channel_keys_member_only
    BEFORE INSERT OR UPDATE ON channel_keys
    FOR EACH ROW EXECUTE FUNCTION channel_key_member_guard();

CREATE TABLE messages (
    id          BIGSERIAL PRIMARY KEY,
    channel_id  INTEGER     NOT NULL REFERENCES channels(id) ON DELETE CASCADE,
    sender_id   INTEGER     NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    iv          BYTEA       CHECK (length(iv) = 16),
    ciphertext  BYTEA       CHECK (length(ciphertext) >= 16 AND length(ciphertext) % 16 = 0),
    mac         BYTEA       CHECK (length(mac) = 32),
    signature   BYTEA       NOT NULL CHECK (length(signature) = 256),
    view_once   BOOLEAN     NOT NULL DEFAULT false,
    destroyed_at TIMESTAMPTZ,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT messages_imha_tutarli CHECK (__IMHA_KOSULU__)
);
CREATE INDEX messages_channel_idx ON messages (channel_id, id);

-- Kayıtlı olmayan kullanıcı adlarına yapılan hatalı girişler de sayılır ve kilitlenir: kalan hak sayacı
-- "bu kullanıcı adı var mı?" bilgisini sızdırmasın (kayıtlı hesapların sayacı users tablosundadır).
CREATE TABLE login_guards (
    username         VARCHAR(64) PRIMARY KEY,
    failed_attempts  INTEGER     NOT NULL DEFAULT 0,
    locked_until     TIMESTAMPTZ,
    last_failed_at   TIMESTAMPTZ
);

CREATE TABLE read_markers (
    user_id               INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    channel_id            INTEGER NOT NULL REFERENCES channels(id) ON DELETE CASCADE,
    last_read_message_id  BIGINT  NOT NULL DEFAULT 0,
    PRIMARY KEY (user_id, channel_id)
);
"""


def migrate_schema(baglanti: psycopg.Connection) -> None:
    """Eski şemayı (süreli mesaj sütunlu) yerinde tek görünümlük ileti şemasına yükseltir; tekrar çalıştırılabilir.
    Süreli iletilerin bitiş anı ek veriye bağlı olduğundan sütun kalkınca doğrulanamazlar: önce silinirler."""
    sutunlar = {r[0] for r in baglanti.execute(
        "SELECT column_name FROM information_schema.columns WHERE table_name = 'messages'")}
    if "expires_at" in sutunlar:
        baglanti.execute("DELETE FROM messages WHERE expires_at IS NOT NULL")
        baglanti.execute("ALTER TABLE messages DROP COLUMN expires_at")
    baglanti.execute("ALTER TABLE messages ADD COLUMN IF NOT EXISTS view_once BOOLEAN NOT NULL DEFAULT false")
    baglanti.execute("ALTER TABLE messages ADD COLUMN IF NOT EXISTS destroyed_at TIMESTAMPTZ")
    baglanti.execute("ALTER TABLE messages ALTER COLUMN iv DROP NOT NULL, ALTER COLUMN ciphertext DROP NOT NULL, "
                     "ALTER COLUMN mac DROP NOT NULL")
    baglanti.execute("""CREATE TABLE IF NOT EXISTS login_guards (
        username VARCHAR(64) PRIMARY KEY, failed_attempts INTEGER NOT NULL DEFAULT 0, locked_until TIMESTAMPTZ)""")
    # Hata zaman aşımı (kayan pencere) için son hatalı deneme anı.
    baglanti.execute("ALTER TABLE users ADD COLUMN IF NOT EXISTS last_failed_at TIMESTAMPTZ")
    baglanti.execute("ALTER TABLE login_guards ADD COLUMN IF NOT EXISTS last_failed_at TIMESTAMPTZ")
    var = baglanti.execute("SELECT count(*) FROM pg_constraint WHERE conname = 'messages_imha_tutarli'").fetchone()[0]
    if not var:
        baglanti.execute(f"ALTER TABLE messages ADD CONSTRAINT messages_imha_tutarli CHECK ({IMHA_KOSULU})")


def schema_exists(baglanti: psycopg.Connection) -> bool:
    satir = baglanti.execute(
        "SELECT count(*) FROM information_schema.tables WHERE table_schema = 'public' AND table_name = ANY(%s)",
        (list(TABLES),),
    ).fetchone()
    return satir[0] == len(TABLES)


def create_schema(baglanti: psycopg.Connection) -> None:
    baglanti.execute(DDL.replace("__IMHA_KOSULU__", IMHA_KOSULU))


def drop_schema(baglanti: psycopg.Connection) -> None:
    """Tüm tabloları siler (yalnızca testler ve `init_db.py --reset` için)."""
    for tablo in ("login_guards", *reversed(TABLES)):
        baglanti.execute(f"DROP TABLE IF EXISTS {tablo} CASCADE")
    baglanti.execute("DROP FUNCTION IF EXISTS channel_key_member_guard() CASCADE")
