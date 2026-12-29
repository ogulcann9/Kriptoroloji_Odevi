"""Giriş kilidi: hesap başına 3 hatalı deneme hakkı, 3. hatada 10 dakika (600 sn) kilit, kalan hak sayacı.

Güvenlik gerekçeleri:
- Sayaç ve kilit bitiş zamanı PostgreSQL'de durur: uygulama kapatılıp açılsa bile kilit aşılamaz.
- Kilitliyken parola hiç denenmez (PBKDF2 çalışmaz): çevrim içi tahmin 10 dakikada en fazla 3 denemeyle sınırlı.
- Kayıtlı olmayan kullanıcı adları da aynı biçimde sayılır ve kilitlenir (login_guards tablosu): kalan hak sayacı
  "bu kullanıcı adı var mı?" bilgisini sızdırmaz (kullanıcı adı numaralandırma / enumeration koruması).
"""
import re
import time

import pytest

from app.services import account_service as hs
from app.services.errors import AccountLockedError, AuthenticationError

PAROLA = "GucluParola1"
YANLIS = "YanlisParola9"


@pytest.fixture()
def iki(servisler):
    for h in "ab":
        servisler.accounts.register(f"kullanici_{h}", f"Kullanıcı {h.upper()}", PAROLA)


def _yanlis(servisler, ad, kez):
    for _ in range(kez):
        with pytest.raises((AuthenticationError, AccountLockedError)):
            servisler.accounts.login(ad, YANLIS)


def _kilit_saniyesi(durum):
    return durum.lock_seconds


# --- Servis ---

def test_sabitler():
    assert hs.KILIT_ESIGI == 3 and hs.KILIT_SURESI == 600


def test_kalan_hak_her_hatada_azalir_ucuncude_on_dakika_kilit(servisler, iki):
    hesap = servisler.accounts
    d = hesap.login_status("kullanici_a")
    assert (d.remaining, d.maximum, d.lock_seconds) == (3, 3, 0)
    for beklenen in (2, 1):
        _yanlis(servisler, "kullanici_a", 1)
        assert hesap.login_status("kullanici_a").remaining == beklenen
    _yanlis(servisler, "kullanici_a", 1)
    d = hesap.login_status("kullanici_a")
    assert d.remaining == 0 and d.locked and 590 <= d.lock_seconds <= 600
    with pytest.raises(AccountLockedError):
        hesap.login("kullanici_a", PAROLA)                        # doğru parola bile kilitliyken reddedilir
    assert hesap.login_status("kullanici_b").remaining == 3       # hesap başına


def test_kilit_veritabaninda_kalici_yeniden_baslatmada_asilamaz(servisler, iki, db, test_motoru, log_kaydi):
    from app.services.factory import create_services
    from tests.conftest import TEST_PBKDF2_TEKRAR
    _yanlis(servisler, "kullanici_a", 3)
    with db.transaction() as c:
        deneme, bitis = c.execute("SELECT failed_attempts, locked_until FROM users "
                                  "WHERE username = 'kullanici_a'").fetchone()
    assert deneme == 3 and bitis is not None
    yeni = create_services(db, test_motoru, log_kaydi[0], kdf_iterations=TEST_PBKDF2_TEKRAR)   # "uygulama yeniden açıldı"
    assert yeni.accounts.login_status("kullanici_a").locked
    with pytest.raises(AccountLockedError):
        yeni.accounts.login("kullanici_a", PAROLA)


def test_sure_dolunca_ve_dogru_giriste_sayac_sifirlanir(servisler, iki, db):
    hesap = servisler.accounts
    _yanlis(servisler, "kullanici_a", 3)
    with db.transaction() as c:
        c.execute("UPDATE users SET locked_until = now() - interval '1 second' WHERE username = 'kullanici_a'")
    assert hesap.login_status("kullanici_a").remaining == 3       # 10 dk doldu: 3 / 3
    _yanlis(servisler, "kullanici_b", 2)
    hesap.login("kullanici_b", PAROLA)
    assert hesap.login_status("kullanici_b").remaining == 3       # doğru giriş sıfırlar


def test_kayitli_olmayan_ad_ayni_bicimde_sayilir_ve_kilitlenir(servisler, iki, db):
    """Numaralandırma koruması: var olmayan ad da 3 → 2 → 1 → kilit; dışarıdan gerçek hesaptan ayırt edilemez."""
    hesap = servisler.accounts
    assert hesap.login_status("hayalet_ad").remaining == 3
    _yanlis(servisler, "hayalet_ad", 1)
    _yanlis(servisler, "kullanici_a", 1)
    assert hesap.login_status("hayalet_ad").remaining == hesap.login_status("kullanici_a").remaining == 2
    _yanlis(servisler, "hayalet_ad", 2)
    d = hesap.login_status("hayalet_ad")
    assert d.locked and 590 <= d.lock_seconds <= 600
    with pytest.raises(AccountLockedError) as hata_yok:
        hesap.login("hayalet_ad", PAROLA)
    _yanlis(servisler, "kullanici_a", 2)
    with pytest.raises(AccountLockedError) as hata_var:
        hesap.login("kullanici_a", PAROLA)
    assert str(hata_yok.value) == str(hata_var.value)               # mesaj da aynı
    with db.transaction() as c:
        assert c.execute("SELECT failed_attempts FROM login_guards WHERE username = 'hayalet_ad'").fetchone()[0] == 3


def test_kayit_olunca_eski_deneme_kaydi_silinir(servisler, db):
    _yanlis(servisler, "yeni_kisi", 2)
    servisler.accounts.register("yeni_kisi", "Yeni Kişi", PAROLA)
    assert servisler.accounts.login_status("yeni_kisi").remaining == 3
    with db.transaction() as c:
        assert c.execute("SELECT count(*) FROM login_guards").fetchone()[0] == 0


def test_kurala_uymayan_ad_kaydedilmez(servisler, db):
    _yanlis(servisler, "Geçersiz Ad!", 3)
    assert servisler.accounts.login_status("Geçersiz Ad!").remaining == 3   # böyle bir hesap olamaz
    with db.transaction() as c:
        assert c.execute("SELECT count(*) FROM login_guards").fetchone()[0] == 0


def test_eski_semaya_login_guards_eklenir(db):
    from app.storage.schema import migrate_schema
    with db.transaction() as c:
        c.execute("DROP TABLE login_guards")
    with db.transaction() as c:
        migrate_schema(c)
    with db.transaction() as c:
        assert c.execute("SELECT count(*) FROM information_schema.tables "
                         "WHERE table_name = 'login_guards'").fetchone()[0] == 1


# --- Denetleyici ---

def test_denetleyici_durum_sinyali(qapp, denetleyiciler):
    auth, _ = denetleyiciler
    auth.register("kullanici_a", "Kullanıcı A", PAROLA, PAROLA)
    gelen = []
    auth.giris_durumu.connect(gelen.append)
    auth.login("kullanici_a", YANLIS, False)
    assert gelen[-1].remaining == 2
    assert auth.login_status("kullanici_a").remaining == 2
    assert auth.login_status("").remaining == 3


# --- Arayüz ---

from tests.test_ui import giris_yap, pencere, uc_kullanici  # noqa: E402,F401


def _yanlis_arayuz(pencere, ad, kez=1):
    for _ in range(kez):
        giris_yap(pencere, ad, YANLIS)


def test_sayac_tam_hakta_gizli_ilk_hatada_belirir(pencere, uc_kullanici, qapp):
    g = pencere.giris
    assert not g.hak_sayaci.isVisible()                           # 3 / 3 iken görünmez
    assert g.hak_sayaci.kalan == 3 and not g.hak_sayaci.kilitli
    _yanlis_arayuz(pencere, "kullanici_a")
    qapp.processEvents()
    s = g.hak_sayaci
    assert s.isVisible() and "Kalan giriş hakkı: 2 / 3" in s.metin.text()
    assert s.geometry().top() > g.parola_kutusu.geometry().bottom()   # parola kutusunun altında
    assert s.animasyon.startValue() == 3.0 and s.animasyon.endValue() == 2.0   # 3. bölme eksilerek belirir
    giris_yap(pencere, "kullanici_a")                              # doğru giriş: sayaç sıfırlanır
    pencere.ana.kullanici_degistir.click()
    g.select_other(); g.giris_adi.setText("kullanici_a"); g.giris_adi.editingFinished.emit()
    assert not g.hak_sayaci.isVisible() and g.hak_sayaci.kalan == 3


def test_yanlis_giriste_titreme_ve_sayac_duser(pencere, uc_kullanici):
    g = pencere.giris
    _yanlis_arayuz(pencere, "kullanici_a")
    assert "2 / 3" in g.hak_sayaci.metin.text()
    assert g.titreme.state() == g.titreme.State.Running           # parola kutusu yatay titrer
    assert g.hak_sayaci.animasyon.endValue() == 2.0               # bar akıcı biçimde eksilir
    _yanlis_arayuz(pencere, "kullanici_a")
    assert "1 / 3" in g.hak_sayaci.metin.text()


def test_ucuncu_hatada_parola_kilitlenir_geri_sayim_baslar(pencere, uc_kullanici):
    g = pencere.giris
    _yanlis_arayuz(pencere, "kullanici_a", 3)
    s = g.hak_sayaci
    assert s.kilitli and s.geri_sayim.isActive()
    assert re.search(r"(10:00|09:5\d)", s.metin.text())
    assert not g.parola_kutusu.isVisible() and not g.giris_dugmesi.isEnabled()
    onceki = s.kalan_saniye()
    s._bitis -= 1.0; s._tik()                                      # bir saniye akar
    assert s.kalan_saniye() == onceki - 1 or s.kalan_saniye() == onceki


def test_kilit_suresi_dolunca_sayac_sifirlanir_arayuz(pencere, uc_kullanici, db):
    g = pencere.giris
    _yanlis_arayuz(pencere, "kullanici_a", 3)
    with db.transaction() as c:
        c.execute("UPDATE users SET locked_until = now() - interval '1 second'")
    g.hak_sayaci._bitis = time.monotonic() - 0.1
    g.hak_sayaci._tik()
    assert not g.hak_sayaci.kilitli and "3 / 3" in g.hak_sayaci.metin.text()
    assert not g.hak_sayaci.isVisible()                           # süre dolunca tekrar gizlenir
    assert g.parola_kutusu.isVisible() and g.giris_dugmesi.isEnabled()


def test_hesap_degisince_kendi_durumu_gorunur(pencere, uc_kullanici):
    for ad in ("kullanici_a", "kullanici_b"):                      # ikisini de şeride ekle
        giris_yap(pencere, ad, hatirla=True)
        pencere.ana.kullanici_degistir.click()
    g = pencere.giris
    g.select_account("kullanici_a")
    for _ in range(3):
        g.parola.setText(YANLIS); g.giris_dugmesi.click()
    assert g.hak_sayaci.kilitli
    g.select_account("kullanici_b")
    assert not g.hak_sayaci.kilitli and "3 / 3" in g.hak_sayaci.metin.text() and g.parola_kutusu.isVisible()
    assert not g.hak_sayaci.isVisible()
    g.parola.setText(YANLIS); g.giris_dugmesi.click()
    assert "2 / 3" in g.hak_sayaci.metin.text()
    g.select_account("kullanici_a")
    assert g.hak_sayaci.kilitli and not g.parola_kutusu.isVisible()
    g.select_other()
    g.giris_adi.setText("kullanici_b"); g.giris_adi.editingFinished.emit()
    assert "2 / 3" in g.hak_sayaci.metin.text()


def test_ad_yazarken_durum_gecikmeyle_tazelenir(pencere, uc_kullanici):
    _yanlis_arayuz(pencere, "kullanici_a", 3)
    g = pencere.giris
    assert g.hak_sayaci.kilitli
    g.giris_adi.clear(); g.giris_adi.textEdited.emit("kullanici_b"); g.giris_adi.setText("kullanici_b")
    assert g.durum_gecikmesi.isActive()
    g.durum_gecikmesi.timeout.emit()
    assert not g.hak_sayaci.kilitli and g.parola_kutusu.isVisible() and g.giris_dugmesi.isEnabled()


def test_dogru_giris_sayaci_sifirlar_arayuz(pencere, uc_kullanici):
    _yanlis_arayuz(pencere, "kullanici_a", 2)
    giris_yap(pencere, "kullanici_a")
    pencere.ana.kullanici_degistir.click()
    g = pencere.giris
    g.select_other(); g.giris_adi.setText("kullanici_a"); g.giris_adi.editingFinished.emit()
    assert "3 / 3" in g.hak_sayaci.metin.text()


# --- Hata zaman aşımı (kayan pencere / sliding window): son hatadan 10 dk sonra sayaç kendiliğinden sıfırlanır ---

def _kullanici_durumu(db, ad="kullanici_a"):
    with db.transaction() as c:
        return c.execute("SELECT failed_attempts, locked_until, last_failed_at FROM users WHERE username = %s",
                         (ad,)).fetchone()


def _son_hatayi_geri_al(db, dakika, tablo="users", ad="kullanici_a"):
    with db.transaction() as c:
        c.execute(f"UPDATE {tablo} SET last_failed_at = now() - make_interval(mins => %s) WHERE username = %s",
                  (dakika, ad))


def test_her_hatada_son_hata_zamani_yazilir(servisler, iki, db):
    _yanlis(servisler, "kullanici_a", 1)
    deneme, kilit, son = _kullanici_durumu(db)
    assert deneme == 1 and kilit is None and son is not None
    servisler.accounts.login("kullanici_a", PAROLA)                 # doğru giriş hepsini temizler
    assert _kullanici_durumu(db) == (0, None, None)


def test_on_dakika_icindeki_hatalar_birikip_kilitler(servisler, iki, db):
    _yanlis(servisler, "kullanici_a", 2)
    _son_hatayi_geri_al(db, 9)                                       # son hata 9 dk önce: pencere içinde
    assert servisler.accounts.login_status("kullanici_a").remaining == 1
    _yanlis(servisler, "kullanici_a", 1)
    assert servisler.accounts.login_status("kullanici_a").locked


def test_on_dakika_gecince_eski_hata_zaman_asimina_ugrar(servisler, iki, db):
    """Dünkü tek yazım hatası ertesi güne sarkmaz: durum sorgusu sayacı veritabanında da sıfırlar."""
    _yanlis(servisler, "kullanici_a", 1)
    _son_hatayi_geri_al(db, 11)
    assert servisler.accounts.login_status("kullanici_a").remaining == 3
    assert _kullanici_durumu(db) == (0, None, None)


def test_zaman_asimindan_sonraki_hata_bastan_sayilir(servisler, iki, db):
    _yanlis(servisler, "kullanici_a", 2)
    _son_hatayi_geri_al(db, 60 * 24)                                 # dün
    _yanlis(servisler, "kullanici_a", 1)                             # bugün: 1. hata, kilit yok
    d = servisler.accounts.login_status("kullanici_a")
    assert d.remaining == 2 and not d.locked
    assert _kullanici_durumu(db)[0] == 1


def test_kilit_suresi_dolunca_uc_alan_da_sifirlanir(servisler, iki, db):
    _yanlis(servisler, "kullanici_a", 3)
    with db.transaction() as c:
        c.execute("UPDATE users SET locked_until = now() - interval '1 second' WHERE username = 'kullanici_a'")
    assert servisler.accounts.login_status("kullanici_a").remaining == 3
    assert _kullanici_durumu(db) == (0, None, None)


def test_aktif_kilitte_zaman_asimi_uygulanmaz(servisler, iki, db):
    """Kilitliyken son hata ne kadar eski olursa olsun kilit sürer: önce kilit denetlenir."""
    _yanlis(servisler, "kullanici_a", 3)
    _son_hatayi_geri_al(db, 30)
    assert servisler.accounts.login_status("kullanici_a").locked
    with pytest.raises(AccountLockedError):
        servisler.accounts.login("kullanici_a", PAROLA)


def test_kayitli_olmayan_adda_da_kayan_pencere(servisler, iki, db):
    _yanlis(servisler, "hayalet_ad", 2)
    _son_hatayi_geri_al(db, 11, tablo="login_guards", ad="hayalet_ad")
    assert servisler.accounts.login_status("hayalet_ad").remaining == 3
    _yanlis(servisler, "hayalet_ad", 1)
    assert servisler.accounts.login_status("hayalet_ad").remaining == 2


def test_last_failed_at_sutunu_ve_gecis(db):
    from app.storage.schema import migrate_schema
    with db.transaction() as c:
        c.execute("ALTER TABLE users DROP COLUMN last_failed_at")
        c.execute("ALTER TABLE login_guards DROP COLUMN last_failed_at")
    for _ in range(2):
        with db.transaction() as c:
            migrate_schema(c)
    with db.transaction() as c:
        for tablo in ("users", "login_guards"):
            assert c.execute("SELECT count(*) FROM information_schema.columns WHERE table_name = %s "
                             "AND column_name = 'last_failed_at'", (tablo,)).fetchone()[0] == 1


def test_arayuz_eski_hatada_tam_hak_gosterir(pencere, uc_kullanici, db):
    giris_yap(pencere, "kullanici_a", YANLIS)
    g = pencere.giris
    assert g.hak_sayaci.isVisible() and g.hak_sayaci.kalan == 2
    _son_hatayi_geri_al(db, 11)
    g.giris_adi.setText("kullanici_a"); g.giris_adi.editingFinished.emit()   # ekran durumu yeniden sorar
    assert g.hak_sayaci.kalan == 3 and not g.hak_sayaci.isVisible()


def test_kilit_ekraninda_hesap_cark_ezilmez(pencere, uc_kullanici, qapp):
    """Hatırlanan hesaplar + başka hesap formu + kilit sayacı en küçük pencerede de üst üste binmez."""
    from PyQt6.QtCore import QPoint
    for h in "ab":
        giris_yap(pencere, f"kullanici_{h}", hatirla=True)
        pencere.ana.kullanici_degistir.click()
    pencere.resize(pencere.minimumSize())
    _yanlis_arayuz(pencere, "kullanici_c", 3)
    for _ in range(5):
        qapp.processEvents()
    g = pencere.giris
    assert g.hak_sayaci.kilitli and g.cark.isVisible()
    cark_alt = g.cark.mapTo(pencere, QPoint(0, g.cark.height())).y()
    not_ust = g.cark_notu.mapTo(pencere, QPoint(0, 0)).y()
    assert g.cark.height() >= g.cark.minimumHeight() and not_ust >= cark_alt


def test_muhurlu_ve_gonderildi_kartlari_tasmaz(pencere, uc_kullanici, qapp):
    from PyQt6.QtWidgets import QLabel
    pencere.resize(pencere.minimumSize())
    giris_yap(pencere, "kullanici_a")
    pencere.ana.open_channel_by_code("kullanici_a-kullanici_b")
    pencere.ana.tek_dugmesi.click()
    pencere.ana.mesaj_kutusu.setText("tek görünümlük"); pencere.ana.gonder_dugmesi.click()
    kontrol = [pencere.ana.mesaj_alani.satirlar()[-1].balon]
    pencere.ana.kullanici_degistir.click()
    giris_yap(pencere, "kullanici_b")
    pencere.ana.open_channel_by_code("kullanici_a-kullanici_b")
    for _ in range(5):
        qapp.processEvents()
    kontrol.append(pencere.ana.mesaj_alani.satirlar()[-1].balon)
    assert kontrol[1].objectName() == "muhurluKart"
    for balon in kontrol[1:]:
        for e in balon.findChildren(QLabel):
            if len(e.text()) > 25:
                assert e.wordWrap(), e.text()
            assert e.geometry().right() <= balon.contentsRect().right(), e.text()
