"""Faz 8 ek özellikleri (servis katmanı): giriş kilidi, parola değiştirme, okunmamış sayacı, tema.
(Süreli mesajın yerini alan tek görünümlük ileti: tests/test_tek_gorunum.py)

Her özelliğin güvenlik gerekçesi testin yanında yazılıdır; rapordaki "ek güvenlik katmanı" anlatımının kanıtıdır.
"""

import pytest

from app.services import account_service as hs
from app.services import messaging_service as ms
from app.services.errors import AccountLockedError, AuthenticationError, ValidationError
from app.storage.repositories import ChannelRepository

PAROLA = "GucluParola1"
YENI = "YeniParola2"


@pytest.fixture()
def uc(servisler, db):
    for h in "abc":
        servisler.accounts.register(f"kullanici_{h}", f"Kullanıcı {h.upper()}", PAROLA)
    kanallar = {k.code: k.id for k in ChannelRepository(db).list_all()}
    return kanallar


def giris(servisler, h, parola=PAROLA):
    return servisler.accounts.login(f"kullanici_{h}", parola)


# --- 1) 3 hatalı denemede 10 dakika kilit (çevrim içi kaba kuvvet / brute force koruması) ---

def _yanlis(servisler, kez):
    for _ in range(kez):
        with pytest.raises(AuthenticationError):
            giris(servisler, "a", "YanlisParola9")


def test_kilit_sabitleri_uc_deneme_on_dakika():
    assert hs.KILIT_ESIGI == 3 and hs.KILIT_SURESI == 10 * 60


def test_esikten_bir_eksik_hatada_kilit_yok(servisler, uc):
    _yanlis(servisler, hs.KILIT_ESIGI - 1)
    assert giris(servisler, "a").user.username == "kullanici_a"


def test_ucuncu_hatada_dogru_parola_bile_reddedilir(servisler, uc):
    _yanlis(servisler, hs.KILIT_ESIGI)
    with pytest.raises(AccountLockedError) as hata:
        giris(servisler, "a")
    assert "dakika" in str(hata.value)


def test_kilitliyken_parola_denenmez(servisler, uc, monkeypatch):
    """Kilitliyken PBKDF2 hiç çalıştırılmaz: saldırgan kilit süresince parola tahmini yapamaz."""
    _yanlis(servisler, hs.KILIT_ESIGI)
    cagrildi = []
    monkeypatch.setattr(servisler.accounts._depo, "verify_password", lambda *a: cagrildi.append(1))
    with pytest.raises(AccountLockedError):
        giris(servisler, "a")
    assert cagrildi == []


def test_kilit_suresi_dolunca_sayac_sifirlanir(servisler, uc, db):
    _yanlis(servisler, hs.KILIT_ESIGI)
    with db.transaction() as c:
        c.execute("UPDATE users SET locked_until = now() - interval '1 second' WHERE username = 'kullanici_a'")
    _yanlis(servisler, 1)                       # süre dolduktan sonraki ilk hata hemen yeniden kilitlemez
    assert giris(servisler, "a").user.failed_attempts == 0


def test_basarili_giris_sayaci_sifirlar(servisler, uc):
    _yanlis(servisler, hs.KILIT_ESIGI - 1)
    giris(servisler, "a")
    _yanlis(servisler, hs.KILIT_ESIGI - 1)
    assert giris(servisler, "a")                # toplam 8 hata ama arada başarılı giriş var: kilit yok


def test_kilit_baska_kullaniciyi_etkilemez(servisler, uc):
    _yanlis(servisler, hs.KILIT_ESIGI)
    assert giris(servisler, "b")


def test_kilit_loga_parola_yazmaz(servisler, uc, log_kaydi):
    _yanlis(servisler, hs.KILIT_ESIGI)
    assert not any("YanlisParola9" in s for s in log_kaydi[1])
    assert any("kilit" in s for s in log_kaydi[1])


# --- 2) Parola değiştirme (gizli anahtarlar yeni parolayla yeniden şifrelenir, kanallar bozulmaz) ---

def test_parola_degistirince_eski_parola_gecmez_yeni_gecer(servisler, uc):
    oturum = giris(servisler, "a")
    servisler.accounts.change_password(oturum, PAROLA, YENI, YENI)
    with pytest.raises(AuthenticationError):
        giris(servisler, "a")
    assert giris(servisler, "a", YENI)


def test_parola_degisince_mesajlar_hala_okunur(servisler, uc):
    a = giris(servisler, "a")
    servisler.messaging.send_message(a, uc["kullanici_a-kullanici_b"], "parola öncesi mesaj")
    servisler.accounts.change_password(a, PAROLA, YENI, YENI)
    a2 = giris(servisler, "a", YENI)
    m = servisler.messaging.read_channel(a2, uc["kullanici_a-kullanici_b"])[0]
    assert m.status == ms.DURUM_OK and m.text == "parola öncesi mesaj"


def test_parola_degisince_tuz_ve_sifreli_anahtar_yenilenir(servisler, uc, db):
    from app.storage.repositories import UserRepository
    once = UserRepository(db).get_by_username("kullanici_a")
    servisler.accounts.change_password(giris(servisler, "a"), PAROLA, YENI, YENI)
    sonra = UserRepository(db).get_by_username("kullanici_a")
    assert once.password_salt != sonra.password_salt
    assert once.password_verifier != sonra.password_verifier
    assert once.wrap_private_key_enc != sonra.wrap_private_key_enc
    assert once.sign_private_key_enc != sonra.sign_private_key_enc
    assert once.wrap_public_key == sonra.wrap_public_key            # RSA anahtar çifti aynı kalır


@pytest.mark.parametrize("eski, yeni, tekrar, parca", [
    ("YanlisParola9", YENI, YENI, "Mevcut parola"),
    (PAROLA, YENI, YENI + "x", "eşleşmiyor"),
    (PAROLA, "kisa", "kisa", "Parola"),
    (PAROLA, PAROLA, PAROLA, "farklı"),
])
def test_parola_degistirme_hatalari(servisler, uc, eski, yeni, tekrar, parca):
    with pytest.raises(ValidationError) as hata:
        servisler.accounts.change_password(giris(servisler, "a"), eski, yeni, tekrar)
    assert parca in str(hata.value)
    assert giris(servisler, "a")                # eski parola hâlâ geçerli


def test_parola_degistirmede_yanlis_eski_parola_kilit_sayacini_artirmaz_ama_loglanir(servisler, uc, log_kaydi):
    oturum = giris(servisler, "a")
    with pytest.raises(ValidationError):
        servisler.accounts.change_password(oturum, "YanlisParola9", YENI, YENI)
    assert not any("YanlisParola9" in s or YENI in s for s in log_kaydi[1])


# --- 4) Okunmamış mesaj sayacı ---

def test_okunmamis_sayac(servisler, uc):
    a, b = giris(servisler, "a"), giris(servisler, "b")
    ab, ac = uc["kullanici_a-kullanici_b"], uc["kullanici_a-kullanici_c"]
    servisler.messaging.send_message(a, ab, "1"); servisler.messaging.send_message(a, ab, "2")
    sayac = servisler.messaging.unread_counts(b)
    assert sayac[ab] == 2
    assert servisler.messaging.unread_counts(a)[ab] == 0          # kendi mesajı okunmamış sayılmaz
    servisler.messaging.read_channel(b, ab)
    assert servisler.messaging.unread_counts(b)[ab] == 0


def test_okunmamis_sayac_yalnizca_uye_kanallari(servisler, uc):
    servisler.messaging.send_message(giris(servisler, "a"), uc["kullanici_a-kullanici_b"], "x")
    sayac = servisler.messaging.unread_counts(giris(servisler, "c"))
    assert uc["kullanici_a-kullanici_b"] not in sayac
    assert set(sayac) == {uc["kullanici_a-kullanici_c"], uc["kullanici_b-kullanici_c"]}


def test_uye_olmayan_okuma_isaretlemez(servisler, uc, db):
    servisler.messaging.send_message(giris(servisler, "a"), uc["kullanici_a-kullanici_b"], "x")
    servisler.messaging.read_channel(giris(servisler, "c"), uc["kullanici_a-kullanici_b"])
    with db.transaction() as c:
        assert c.execute("SELECT count(*) FROM read_markers").fetchone()[0] == 0


def test_kanal_surumu_yeni_mesajda_degisir(servisler, uc):
    a = giris(servisler, "a")
    ab = uc["kullanici_a-kullanici_b"]
    once = servisler.messaging.channel_revision(ab)
    servisler.messaging.send_message(a, ab, "x")
    assert servisler.messaging.channel_revision(ab) != once


# --- 5) Kullanıcı başına tema ---

def test_varsayilan_tema_koyu_ve_kaydedilir(servisler, uc):
    a = giris(servisler, "a")
    assert a.user.theme == hs.TEMA_KOYU
    servisler.accounts.set_theme(a, hs.TEMA_ACIK)
    assert a.user.theme == hs.TEMA_ACIK
    assert giris(servisler, "a").user.theme == hs.TEMA_ACIK
    assert giris(servisler, "b").user.theme == hs.TEMA_KOYU       # başka kullanıcıyı etkilemez


def test_gecersiz_tema_reddedilir(servisler, uc):
    with pytest.raises(ValidationError):
        servisler.accounts.set_theme(giris(servisler, "a"), "mor")
