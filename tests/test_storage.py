"""Depolama katmanı testleri (PostgreSQL, ayrı test veritabanı).

Kanıtlanan kurallar: şemada düz metin sütunu yok, kanal anahtarı yalnızca iki üyeye yazılabilir
(veritabanı tetikleyicisiyle de korunur), mesaj kaydı sonrası hiçbir tabloda düz metin bulunmaz.
"""
import psycopg
import pytest

from app.crypto_engine.engine import CryptoEngine
from app.storage.repositories import (
    ChannelKeyRepository, ChannelRepository, MessageRepository, NewUser, ReadMarkerRepository,
    UserRepository,
)
from app.storage.schema import TABLES


def _kullanici(ad: str) -> NewUser:
    return NewUser(
        username=ad, display_name=ad.upper(), password_salt=b"s" * 16, password_verifier=b"v" * 32,
        kdf_iterations=10_000, wrap_public_key=b"wp", wrap_private_key_enc=b"wk",
        sign_public_key=b"sp", sign_private_key_enc=b"sk",
    )


@pytest.fixture()
def depolar(db):
    return {
        "user": UserRepository(db), "channel": ChannelRepository(db), "key": ChannelKeyRepository(db),
        "message": MessageRepository(db), "read": ReadMarkerRepository(db),
    }


@pytest.fixture()
def uc_kullanici(depolar):
    return [depolar["user"].create(_kullanici(ad)) for ad in ("kullanici_a", "kullanici_b", "kullanici_c")]


# --- Şema ---

def test_tum_tablolar_olusur(db):
    with db.transaction() as c:
        mevcut = {r[0] for r in c.execute(
            "SELECT table_name FROM information_schema.tables WHERE table_schema = 'public'")}
    assert set(TABLES) <= mevcut


def test_mesaj_tablosunda_duz_metin_sutunu_yok(db):
    with db.transaction() as c:
        sutunlar = {r[0] for r in c.execute(
            "SELECT column_name FROM information_schema.columns WHERE table_name = 'messages'")}
    assert sutunlar == {"id", "channel_id", "sender_id", "iv", "ciphertext", "mac", "signature",
                        "view_once", "destroyed_at", "created_at"}


def test_kullanici_tablosunda_duz_parola_ve_acik_gizli_anahtar_yok(db):
    with db.transaction() as c:
        sutunlar = {r[0] for r in c.execute(
            "SELECT column_name FROM information_schema.columns WHERE table_name = 'users'")}
    assert "password" not in sutunlar
    assert {"password_salt", "password_verifier", "kdf_iterations"} <= sutunlar
    gizli_sutunlar = {s for s in sutunlar if "private" in s}
    assert gizli_sutunlar == {"wrap_private_key_enc", "sign_private_key_enc"}   # yalnızca şifreli hâlleri


# --- Kullanıcı deposu ---

def test_kullanici_olustur_ve_bul(depolar):
    u = depolar["user"].create(_kullanici("kullanici_a"))
    assert u.id > 0 and u.failed_attempts == 0 and u.theme == "koyu"   # seçilen koyu tasarım varsayılan
    assert depolar["user"].get_by_username("kullanici_a") == u
    assert depolar["user"].get_by_id(u.id) == u
    assert depolar["user"].get_by_username("yok_boyle") is None


@pytest.mark.parametrize("gecersiz_ad", ["ab", "Buyuk", "türkçe", "bosluk var", "a" * 21])
def test_kullanici_adi_kurali_veritabaninda_da_denetlenir(depolar, gecersiz_ad):
    with pytest.raises(psycopg.errors.CheckViolation):
        depolar["user"].create(_kullanici(gecersiz_ad))


def test_ayni_kullanici_adi_iki_kez_olmaz(depolar):
    depolar["user"].create(_kullanici("kullanici_a"))
    with pytest.raises(psycopg.errors.UniqueViolation):
        depolar["user"].create(_kullanici("kullanici_a"))


def test_giris_denemesi_ve_tema_guncelleme(depolar, uc_kullanici):
    depo, a = depolar["user"], uc_kullanici[0]
    depo.register_failed_login(a.id, lock_seconds=None)
    depo.register_failed_login(a.id, lock_seconds=300)
    guncel = depo.get_by_id(a.id)
    assert guncel.failed_attempts == 2 and guncel.locked_until is not None
    depo.reset_failed_logins(a.id)
    depo.set_theme(a.id, "koyu")
    guncel = depo.get_by_id(a.id)
    assert guncel.failed_attempts == 0 and guncel.locked_until is None and guncel.theme == "koyu"


# --- Kanal ve kanal anahtarı ---

def test_kanal_sirasiz_cift_icin_tek(depolar, uc_kullanici):
    a, b, _ = uc_kullanici
    kanal = depolar["channel"].create(b.id, a.id, code="kullanici_a-kullanici_b")
    assert (kanal.user_low_id, kanal.user_high_id) == (a.id, b.id)
    assert depolar["channel"].get_between(b.id, a.id) == kanal
    with pytest.raises(psycopg.errors.UniqueViolation):
        depolar["channel"].create(a.id, b.id, code="baska-kod")


def test_kullanicinin_kanallari(depolar, uc_kullanici):
    a, b, c = uc_kullanici
    ab = depolar["channel"].create(a.id, b.id, code="kullanici_a-kullanici_b")
    ac = depolar["channel"].create(a.id, c.id, code="kullanici_a-kullanici_c")
    depolar["channel"].create(b.id, c.id, code="kullanici_b-kullanici_c")
    assert [k.id for k in depolar["channel"].list_for_user(a.id)] == [ab.id, ac.id]
    assert len(depolar["channel"].list_all()) == 3


def test_kanal_anahtari_yalnizca_uyelere_yazilabilir(depolar, uc_kullanici):
    a, b, c = uc_kullanici
    kanal = depolar["channel"].create(a.id, b.id, code="kullanici_a-kullanici_b")
    depolar["key"].add(kanal.id, a.id, b"sarmal-a")
    depolar["key"].add(kanal.id, b.id, b"sarmal-b")
    assert depolar["key"].get(kanal.id, a.id) == b"sarmal-a"
    assert depolar["key"].get(kanal.id, c.id) is None
    # Üçüncü kullanıcı için kayıt, servis hatası olsa bile veritabanı tetikleyicisi tarafından reddedilir
    with pytest.raises(psycopg.errors.RaiseException):
        depolar["key"].add(kanal.id, c.id, b"sarmal-c")


# --- Mesaj ---

def test_mesaj_kaydet_ve_listele(depolar, uc_kullanici):
    a, b, _ = uc_kullanici
    kanal = depolar["channel"].create(a.id, b.id, code="kullanici_a-kullanici_b")
    m1 = depolar["message"].add(kanal.id, a.id, b"\x01" * 16, b"c" * 32, b"m" * 32, b"s" * 256)
    m2 = depolar["message"].add(kanal.id, b.id, b"\x02" * 16, b"d" * 16, b"n" * 32, b"t" * 256)
    mesajlar = depolar["message"].list_for_channel(kanal.id)
    assert [m.id for m in mesajlar] == [m1.id, m2.id]
    assert mesajlar[0].iv == b"\x01" * 16 and mesajlar[0].sender_username == "kullanici_a"


@pytest.mark.parametrize("iv, mac, imza", [(b"x" * 15, b"m" * 32, b"s" * 256),
                                            (b"x" * 16, b"m" * 31, b"s" * 256),
                                            (b"x" * 16, b"m" * 32, b"s" * 10)])
def test_mesaj_alan_uzunluklari_veritabaninda_denetlenir(depolar, uc_kullanici, iv, mac, imza):
    a, b, _ = uc_kullanici
    kanal = depolar["channel"].create(a.id, b.id, code="kullanici_a-kullanici_b")
    with pytest.raises(psycopg.errors.CheckViolation):
        depolar["message"].add(kanal.id, a.id, iv, b"c" * 16, mac, imza)


def test_okunma_isareti_ve_okunmamis_sayisi(depolar, uc_kullanici):
    a, b, _ = uc_kullanici
    kanal = depolar["channel"].create(a.id, b.id, code="kullanici_a-kullanici_b")
    ids = [depolar["message"].add(kanal.id, a.id, bytes(16), b"c" * 16, b"m" * 32, b"s" * 256).id
           for _ in range(3)]
    assert depolar["read"].unread_count(b.id, kanal.id) == 3
    assert depolar["read"].unread_count(a.id, kanal.id) == 0       # kendi mesajları okunmamış sayılmaz
    depolar["read"].mark_read(b.id, kanal.id, ids[1])
    assert depolar["read"].unread_count(b.id, kanal.id) == 1


# --- Depoda düz metin yok (kanıt testi) ---

def _tum_tablolarin_metni(db) -> bytes:
    """Tüm tabloların tüm satırlarını ham bayt olarak birleştirir (bytea alanları dahil)."""
    toplam = b""
    with db.transaction() as c:
        for tablo in TABLES:
            for satir in c.execute(f"SELECT * FROM {tablo}"):
                for deger in satir:
                    toplam += bytes(deger) if isinstance(deger, (bytes, memoryview)) else str(deger).encode()
    return toplam


def test_sifreli_mesaj_sonrasi_hicbir_tabloda_duz_metin_yok(depolar, uc_kullanici, db):
    a, b, _ = uc_kullanici
    motor = CryptoEngine()
    kanal = depolar["channel"].create(a.id, b.id, code="kullanici_a-kullanici_b")
    duz = "Bu cok gizli bir mesajdir: Ankara saat 21:00".encode("utf-8")
    enc, mac = motor.random_bytes(32), motor.random_bytes(32)
    kutu = motor.seal(enc, mac, duz, b"kullanici_a-kullanici_b|kullanici_a")
    depolar["message"].add(kanal.id, a.id, kutu.iv, kutu.ciphertext, kutu.mac, b"s" * 256)

    icerik = _tum_tablolarin_metni(db)
    for parca in (duz, duz.hex().encode(), b"gizli bir mesaj", b"Ankara"):
        assert parca not in icerik
    assert kutu.ciphertext in icerik     # karşılaştırma doğru çalışıyor: şifreli metin gerçekten orada
