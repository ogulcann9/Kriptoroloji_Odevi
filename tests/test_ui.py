"""Arayüz akış testleri (ekransız): giriş, kayıt, ana ekran (hibrit zaman omurgası) ve 3 kullanıcı izolasyonu.

Kriter 2'nin arayüzdeki kanıtı: A–B konuşurken C, A–B kanalını İzolasyon Denetimi panelinde açtığında ekrandaki
HİÇBİR metin bileşeninde düz metin yoktur; yalnızca IV / şifreli metin / MAC hex olarak görünür ve C'nin mesaj
yazma kutusu kapalıdır.
"""
import pytest
from PyQt6.QtWidgets import QLabel, QLineEdit, QPlainTextEdit, QPushButton

from app.ui.main_window import MainWindow

PAROLA = "GucluParola1"
GIZLI = "Toplantı yarın 10:00'da, Kordon'daki ofiste"


def tum_metinler(kok) -> str:
    parcalar = []
    for tur in (QLabel, QPushButton, QLineEdit):
        parcalar += [w.text() for w in kok.findChildren(tur)]
    parcalar += [w.toPlainText() for w in kok.findChildren(QPlainTextEdit)]
    parcalar += [w.toolTip() for w in kok.findChildren(QPushButton)]
    return "\n".join(parcalar)


@pytest.fixture()
def pencere(qapp, denetleyiciler):
    p = MainWindow(*denetleyiciler)
    p.show(); qapp.processEvents()
    yield p
    p.close()


@pytest.fixture()
def uc_kullanici(denetleyiciler):
    auth, _ = denetleyiciler
    for h in "abc":
        auth.register(f"kullanici_{h}", f"Kullanıcı {h.upper()}", PAROLA, PAROLA)


def giris_yap(pencere, ad, parola=PAROLA, hatirla=False):
    g = pencere.giris
    g.select_other()
    g.giris_adi.setText(ad); g.parola.setText(parola); g.hatirla.setChecked(hatirla)
    g.giris_dugmesi.click()


# --- Giriş ekranı (G3) ---

def test_ilk_acilista_kart_yok_klasik_form(pencere):
    g = pencere.giris
    assert pencere.yigin.currentWidget() is g
    assert g.kartlar == {}
    assert g.giris_adi.isVisible() and not g.hatirla.isChecked()   # gizlilik: varsayılan kapalı


def test_hatali_giris_tek_tip_mesaj(pencere, uc_kullanici):
    giris_yap(pencere, "kullanici_a", "YanlisParola9")
    assert pencere.yigin.currentWidget() is pencere.giris
    assert "hatalı" in pencere.giris.hata_etiketi.text()
    assert pencere.giris.parola.text() == ""                  # parola alanı temizlenir


def test_hatirla_secilince_kart_cikar_ve_karttan_giris(pencere, uc_kullanici):
    giris_yap(pencere, "kullanici_a", hatirla=True)
    assert pencere.yigin.currentWidget() is pencere.ana
    pencere.ana.kullanici_degistir.click()
    g = pencere.giris
    assert list(g.kartlar) == ["kullanici_a"]                 # yalnızca 'hatırla' diyen A
    g.select_account("kullanici_a")
    assert not g.giris_adi.isVisible()                        # kartta giriş adı yazılmaz
    g.parola.setText(PAROLA); g.giris_dugmesi.click()
    assert pencere.yigin.currentWidget() is pencere.ana


def test_kart_carpi_ile_kaldirilir(pencere, uc_kullanici):
    giris_yap(pencere, "kullanici_a", hatirla=True)
    pencere.ana.kullanici_degistir.click()
    from PyQt6.QtCore import Qt
    from PyQt6.QtTest import QTest
    cark = pencere.giris.cark
    cark.konum = cark.secili_indeks                     # dönüş animasyonunu atla
    QTest.mouseClick(cark, Qt.MouseButton.LeftButton, pos=cark.kaldir_merkezi())
    assert pencere.giris.kartlar == {}


# --- Kayıt ekranı (K1K3_A) ---

def test_kayit_canli_kurallar(pencere):
    pencere.giris.kayit_baglantisi.click()
    k = pencere.kayit
    assert pencere.yigin.currentWidget() is k
    k.giris_adi.setText("Ayşe")
    assert k.kural_giris_adi.text().startswith("✗")
    k.giris_adi.setText("ayse_sahin")
    assert k.kural_giris_adi.text().startswith("✓")
    k.parola.setText("kisa"); assert k.kural_parola.text().startswith("✗")
    k.parola.setText(PAROLA); k.parola_tekrar.setText(PAROLA + "x")
    assert k.kural_parola.text().startswith("✓") and k.kural_eslesme.text().startswith("✗")
    k.parola_tekrar.setText(PAROLA); assert k.kural_eslesme.text().startswith("✓")


def test_kayit_sonrasi_giris_ekrani_ve_gizlilik(pencere, uc_kullanici):
    pencere.giris.kayit_baglantisi.click()
    k = pencere.kayit
    k.giris_adi.setText("ayse_sahin"); k.gorunen_ad.setText("Ayşe Gül Şahin")
    k.parola.setText(PAROLA); k.parola_tekrar.setText(PAROLA)
    k.kayit_dugmesi.click()
    g = pencere.giris
    assert pencere.yigin.currentWidget() is g
    assert g.giris_adi.text() == "ayse_sahin" and "oluşturuldu" in g.bilgi_etiketi.text()
    assert g.kartlar == {}                                     # yeni kayıt olan kimsenin hesabını görmez
    assert k.ilerleme.value() == 100


def test_kayit_hatasi_ekranda_kalir(pencere, uc_kullanici):
    pencere.giris.kayit_baglantisi.click()
    k = pencere.kayit
    k.giris_adi.setText("kullanici_a"); k.gorunen_ad.setText("Taklit")
    k.parola.setText(PAROLA); k.parola_tekrar.setText(PAROLA)
    k.kayit_dugmesi.click()
    assert pencere.yigin.currentWidget() is k and "zaten" in k.hata_etiketi.text()


# --- Ana ekran (hibrit) ---

def test_ana_ekran_ray_ve_mesaj_gonderme(pencere, uc_kullanici):
    giris_yap(pencere, "kullanici_a")
    a = pencere.ana
    assert a.kimlik_etiketi.text() == "Kullanıcı A"
    assert len(a.ray_dugmeleri) == 2 and all(b.property("uye") for b in a.ray_dugmeleri.values())
    assert a.izolasyon_sayisi == 1                              # üyesi olunmayan kanal ayrı panelde
    a.open_channel_by_code("kullanici_a-kullanici_b")
    a.mesaj_kutusu.setText(GIZLI); a.gonder_dugmesi.click()
    assert a.mesaj_kutusu.text() == ""
    assert GIZLI in tum_metinler(a.mesaj_alani)
    paket = tum_metinler(a.paket_karti)
    assert GIZLI not in paket and "kullanici_a" in paket       # paket kartında yalnızca hex


def test_c_ab_kanalinda_yalnizca_sifreli_gorur(pencere, uc_kullanici):
    giris_yap(pencere, "kullanici_a")
    pencere.ana.open_channel_by_code("kullanici_a-kullanici_b")
    pencere.ana.mesaj_kutusu.setText(GIZLI); pencere.ana.gonder_dugmesi.click()
    pencere.ana.kullanici_degistir.click()

    giris_yap(pencere, "kullanici_c")
    a = pencere.ana
    a.open_channel_by_code("kullanici_a-kullanici_b")
    ekran = tum_metinler(pencere)
    assert GIZLI not in ekran and "Kordon" not in ekran        # pencerenin hiçbir yerinde düz metin yok
    assert a.izolasyon_paneli.isVisible() and "üyesi değilsiniz" in tum_metinler(a.izolasyon_paneli)
    assert not a.mesaj_kutusu.isEnabled() and not a.gonder_dugmesi.isEnabled()
    assert "ŞİFRELİ" in tum_metinler(a.izolasyon_paneli)


def test_kullanici_degistir_oturumu_kapatir(pencere, uc_kullanici):
    giris_yap(pencere, "kullanici_a")
    sohbet = pencere.ana.denetleyici
    pencere.ana.kullanici_degistir.click()
    assert pencere.yigin.currentWidget() is pencere.giris
    assert sohbet.session.wrap_private_key is None
    assert pencere.ana.denetleyici is None and pencere.ana.ray_dugmeleri == {}


def test_degistirilen_kayit_butunluk_hatasi_gosterir(pencere, uc_kullanici, db):
    giris_yap(pencere, "kullanici_a")
    a = pencere.ana
    a.open_channel_by_code("kullanici_a-kullanici_b")
    a.mesaj_kutusu.setText(GIZLI); a.gonder_dugmesi.click()
    with db.transaction() as c:
        c.execute("UPDATE messages SET ciphertext = set_byte(ciphertext, 0, get_byte(ciphertext, 0) # 1)")
    a.open_channel_by_code("kullanici_a-kullanici_b")
    metin = tum_metinler(a.mesaj_alani)
    assert "Bütünlük hatası" in metin and GIZLI not in metin


# --- Faz 8: ek özellikler (arayüz) ---

def test_okunmamis_rozeti(pencere, uc_kullanici):
    giris_yap(pencere, "kullanici_a")
    a = pencere.ana
    a.open_channel_by_code("kullanici_a-kullanici_b")
    for metin in ("bir", "iki"):
        a.mesaj_kutusu.setText(metin); a.gonder_dugmesi.click()
    a.kullanici_degistir.click()
    giris_yap(pencere, "kullanici_b")
    b = pencere.ana
    # B girişte A-B kanalını otomatik açar; rozet C kanalında yok, A kanalı okundu sayılır
    b.open_channel_by_code("kullanici_b-kullanici_c")
    b.kullanici_degistir.click()
    giris_yap(pencere, "kullanici_a")
    pencere.ana.open_channel_by_code("kullanici_a-kullanici_c")
    pencere.ana.mesaj_kutusu.setText("C'ye"); pencere.ana.gonder_dugmesi.click()
    pencere.ana.kullanici_degistir.click()
    giris_yap(pencere, "kullanici_c")
    c = pencere.ana
    c.open_channel_by_code("kullanici_b-kullanici_c")
    assert c.rozetler["kullanici_a-kullanici_c"].text() == "1"
    assert c.rozetler["kullanici_a-kullanici_c"].isVisible()
    c.open_channel_by_code("kullanici_a-kullanici_c")
    assert not c.rozetler["kullanici_a-kullanici_c"].isVisible()
    assert "kullanici_a-kullanici_b" not in c.rozetler            # üye olunmayan kanalda rozet yok


def test_parola_degistirme_penceresi(pencere, uc_kullanici, denetleyiciler):
    giris_yap(pencere, "kullanici_a")
    a = pencere.ana
    a.ayarlar_dugmesi.click(); a.ayarlar_paneli.parola_dugmesi.click()
    d = a.parola_penceresi
    assert d.isVisible()
    d.mevcut.setText("YanlisParola9"); d.yeni.setText("YeniParola2"); d.tekrar.setText("YeniParola2")
    d.kaydet_dugmesi.click()
    assert "Mevcut" in d.hata_etiketi.text() and d.isVisible()
    d.mevcut.setText(PAROLA); d.kaydet_dugmesi.click()
    assert not d.isVisible()
    assert d.mevcut.text() == "" and d.yeni.text() == ""           # parolalar alanlarda kalmaz
    a.kullanici_degistir.click()
    giris_yap(pencere, "kullanici_a", "YeniParola2")
    assert pencere.yigin.currentWidget() is pencere.ana


def test_tema_kullanici_basina(pencere, uc_kullanici):
    from app.ui.theme import ACIK_TEMA_ISARETI
    giris_yap(pencere, "kullanici_a")
    assert ACIK_TEMA_ISARETI not in pencere.styleSheet()
    pencere.ana.ayarlar_dugmesi.click(); pencere.ana.ayarlar_paneli.tema_dugmeleri["acik"].click()
    assert ACIK_TEMA_ISARETI in pencere.styleSheet()
    pencere.ana.kullanici_degistir.click()
    assert ACIK_TEMA_ISARETI not in pencere.styleSheet()          # giriş ekranı varsayılan koyu
    giris_yap(pencere, "kullanici_b")
    assert ACIK_TEMA_ISARETI not in pencere.styleSheet()          # B'nin teması koyu
    pencere.ana.kullanici_degistir.click()
    giris_yap(pencere, "kullanici_a")
    assert ACIK_TEMA_ISARETI in pencere.styleSheet()              # A'nın seçimi hatırlandı


def test_kilit_mesaji_ekranda(pencere, uc_kullanici):
    from app.services.account_service import KILIT_ESIGI
    for _ in range(KILIT_ESIGI):
        giris_yap(pencere, "kullanici_a", "YanlisParola9")
    assert "dakika" in pencere.giris.hata_etiketi.text()          # 3. hatada kilit mesajı hemen görünür
    giris_yap(pencere, "kullanici_a")                              # doğru parola: düğme kapalı, giriş yok
    assert pencere.yigin.currentWidget() is pencere.giris
    assert not pencere.giris.giris_dugmesi.isEnabled()


# --- Revize: parolayı göster (👁) ---

def _goz_testi(alan):
    from PyQt6.QtWidgets import QLineEdit
    assert alan.echoMode() == QLineEdit.EchoMode.Password
    alan.setText("GizliDeneme1")
    alan.goster_eylemi.trigger()
    assert alan.echoMode() == QLineEdit.EchoMode.Normal
    alan.goster_eylemi.trigger()
    assert alan.echoMode() == QLineEdit.EchoMode.Password
    alan.goster_eylemi.trigger()
    alan.clear()                                                  # alan boşalınca yeniden gizlenir
    assert alan.echoMode() == QLineEdit.EchoMode.Password


def test_tum_parola_alanlarinda_goster_dugmesi(pencere, uc_kullanici):
    for alan in (pencere.giris.parola, pencere.kayit.parola, pencere.kayit.parola_tekrar):
        _goz_testi(alan)
    giris_yap(pencere, "kullanici_a")
    d = pencere.ana.parola_penceresi
    for alan in (d.mevcut, d.yeni, d.tekrar):
        _goz_testi(alan)


def test_giristen_sonra_parola_gizli_kalir(pencere, uc_kullanici):
    from PyQt6.QtWidgets import QLineEdit
    g = pencere.giris
    g.select_other(); g.giris_adi.setText("kullanici_a"); g.parola.setText(PAROLA)
    g.parola.goster_eylemi.trigger()
    g.giris_dugmesi.click()
    pencere.ana.kullanici_degistir.click()
    assert g.parola.echoMode() == QLineEdit.EchoMode.Password


# --- Revize: giriş ekranı görünümü ---

def test_giris_ekrani_akan_zemin_ve_parlayan_dugmeler(pencere):
    from app.ui.animations import AkanZemin
    assert isinstance(pencere.giris, AkanZemin)
    for d in (pencere.giris.giris_dugmesi, pencere.kayit.kayit_dugmesi,
              pencere.ana.gonder_dugmesi):
        assert d.parlama is not None


def test_giris_ekraninda_kilitli_uyari_yok(pencere):
    assert "kayıtlı kullanıcıları listelemez" not in tum_metinler(pencere.giris)


def test_kayit_ekrani_da_akan_zeminde_ve_pencerede_logo(pencere):
    from app.ui.animations import AkanZemin
    assert isinstance(pencere.kayit, AkanZemin)
    assert not pencere.windowIcon().isNull()
    from PyQt6.QtWidgets import QLabel
    assert pencere.ana.findChild(QLabel, "logo") is not None          # ana ekranın sol üstünde logo
