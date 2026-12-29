"""Revize 2-3: giriş ekranının yeni görsel dili.

Tek merkezli kartın üstündeki yatay avatar şeridi (çark), canlı odak efektleri, Caps Lock uyarısı, anahtar durumu şeridi, yazı tipleri ve bukalemun
logosu. Testler veritabanı istemez; görünümler doğrudan kurulur. Animasyonlar zamanlayıcıyla akar, burada
fizik adımları elle ilerletilerek sonuçları denetlenir.
"""
from PyQt6.QtCore import QEvent, QPoint, QPointF, Qt
from PyQt6.QtGui import QFocusEvent, QKeyEvent, QMouseEvent, QWheelEvent
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication

from app.common.remembered_accounts import RememberedAccount
from app.ui.account_wheel import HesapCarki
from app.ui.login_view import LoginView

HESAPLAR = [RememberedAccount("ayse", "Ayşe Gül"), RememberedAccount("mehmet", "Mehmet"),
            RememberedAccount("zeynep", "Zeynep")]


def _yerles(cark):
    """Fizik animasyonunu sonuna kadar ilerletir (testte olay döngüsü yok)."""
    for _ in range(600):
        if not cark.adim(1 / 60):
            break


def _cark(qapp, hesaplar=HESAPLAR):
    c = HesapCarki(); c.resize(420, 150)
    c.ogeleri_ayarla([(h.username, h.display_name) for h in hesaplar])
    olaylar = []
    c.secildi.connect(lambda ad: olaylar.append(("sec", ad)))
    c.kaldirma_istendi.connect(lambda ad: olaylar.append(("kaldir", ad)))
    return c, olaylar


# --- Çark ---

def test_cark_ogeleri_ve_baska_hesapla_sonda(qapp):
    c, _ = _cark(qapp)
    assert [o[0] for o in c.ogeler] == ["ayse", "mehmet", "zeynep", None]     # None = "Başka hesapla"
    assert c.secili_indeks == 0 and c.secili() == "ayse"


def test_cark_secim_hemen_bildirilir_ve_yayla_yerlesir(qapp):
    c, olaylar = _cark(qapp)
    c.sec(2)
    assert olaylar == [("sec", "zeynep")] and c.secili() == "zeynep"
    assert c.konum < 2                                                        # görsel dönüş henüz sürüyor
    _yerles(c)
    assert abs(c.konum - 2) < 1e-3 and abs(c.hiz) < 1e-3
    assert not c.adim(1 / 60)                                                 # yerleşince zamanlayıcı durur


def test_cark_tekerlekle_doner(qapp):
    c, olaylar = _cark(qapp)
    asagi = QWheelEvent(QPointF(190, 280), QPointF(190, 280), QPoint(0, 0), QPoint(0, -120),
                        Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier, Qt.ScrollPhase.NoScrollPhase, False)
    QApplication.sendEvent(c, asagi)
    assert c.secili() == "mehmet"
    yukari = QWheelEvent(QPointF(190, 280), QPointF(190, 280), QPoint(0, 0), QPoint(0, 120),
                         Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier, Qt.ScrollPhase.NoScrollPhase, False)
    QApplication.sendEvent(c, yukari); QApplication.sendEvent(c, yukari)
    assert c.secili() == "ayse"                                               # baştan öteye geçmez
    assert [o for o in olaylar if o[0] == "sec"] == [("sec", "mehmet"), ("sec", "ayse")]


def _surukle_olayi(c, nokta, dugme=Qt.MouseButton.LeftButton):
    QApplication.sendEvent(c, QMouseEvent(QEvent.Type.MouseMove, QPointF(nokta), c.mapToGlobal(QPointF(nokta)),
                                          Qt.MouseButton.NoButton, dugme, Qt.KeyboardModifier.NoModifier))


def test_cark_yatay_surukleyince_doner(qapp):
    c, _ = _cark(qapp)
    orta = c.rect().center()
    QTest.mousePress(c, Qt.MouseButton.LeftButton, pos=orta)
    for dx in range(0, 2 * c.ADIM + 1, 10):                                   # iki avatar boyu sola çek
        _surukle_olayi(c, orta - QPoint(dx, 0))
    QTest.mouseRelease(c, Qt.MouseButton.LeftButton, pos=orta - QPoint(2 * c.ADIM, 0))
    assert c.secili() in ("zeynep", None)                                     # sürükleme + atalet ileri taşır
    _yerles(c)
    assert abs(c.konum - c.secili_indeks) < 1e-3


def test_cark_yatay_dizilir_ortadaki_buyuk(qapp):
    c, _ = _cark(qapp)
    _yerles(c)
    m0, m1 = c.oge_merkezi(0), c.oge_merkezi(1)
    assert m1.x() > m0.x() and abs(m1.y() - m0.y()) <= 2                      # yatay şerit
    assert abs(m0.x() - c.width() // 2) <= 2                                  # seçili ortada
    assert c.oge_capi(0) > c.oge_capi(1) > c.oge_capi(2)                      # ortadaki büyük, yanlar küçük


def test_cark_kart_tiklayinca_secilir(qapp):
    c, olaylar = _cark(qapp)
    _yerles(c)
    QTest.mouseClick(c, Qt.MouseButton.LeftButton, pos=c.oge_merkezi(1))
    assert c.secili() == "mehmet"


def test_cark_carpi_yalnizca_aktif_hesapta_ve_kaldirma_ister(qapp):
    c, olaylar = _cark(qapp)
    _yerles(c)
    QTest.mouseClick(c, Qt.MouseButton.LeftButton, pos=c.kaldir_merkezi())
    assert ("kaldir", "ayse") in olaylar
    c.sec(3); _yerles(c)                                                      # "Başka hesapla" kaldırılamaz
    assert c.kaldir_merkezi() is None


def test_cark_ustune_gelince_buyur(qapp):
    c, _ = _cark(qapp)
    _yerles(c)
    nokta = QPointF(c.oge_merkezi(1))
    QApplication.sendEvent(c, QMouseEvent(QEvent.Type.MouseMove, nokta, c.mapToGlobal(nokta),
                                          Qt.MouseButton.NoButton, Qt.MouseButton.NoButton,
                                          Qt.KeyboardModifier.NoModifier))
    for _ in range(60):
        c.adim(1 / 60)
    assert c.vurgu[1] > 0.95 and c.vurgu[0] < 0.05
    c.grab()                                                                  # boyama hatasız


def test_cark_bos_listede_yalnizca_baska_hesapla(qapp):
    c, _ = _cark(qapp, [])
    assert c.ogeler == [(None, "Başka hesapla")] and c.secili() is None
    c.grab()


# --- Giriş ekranı ---

def test_hesap_yokken_yer_tutucu_kullanici(qapp):
    g = LoginView()
    assert g.giris_adi.placeholderText() == "kullanici"
    assert g.cark.secili() is None


def test_carktan_secilen_hesap_sag_panelde(qapp):
    g = LoginView(); g.show()
    g.set_accounts(HESAPLAR)
    assert list(g.kartlar) == ["ayse", "mehmet", "zeynep"]
    assert g.secili_ad.text() == "Ayşe Gül" and g.secili_kullanici.text() == "@ayse"
    g.cark.sec(1)
    assert g.secili_ad.text() == "Mehmet" and not g.giris_adi.isVisible()
    assert g.parola.hasFocus() or QApplication.focusWidget() is None          # ekransız ortamda odak olmayabilir
    g.cark.sec(3)
    assert g.giris_adi.isVisible() and not g.secili_kimlik.isVisible()
    g.close()


def test_odak_efekti_kutu_buyur_ve_etiket_tepki_verir(qapp):
    g = LoginView(); g.show()
    kutu = g.parola_kutusu
    bos = kutu.layout().contentsMargins().top()
    QApplication.sendEvent(g.parola, QFocusEvent(QEvent.Type.FocusIn, Qt.FocusReason.MouseFocusReason))
    kutu.animasyon.setCurrentTime(kutu.animasyon.duration())
    assert kutu.seviye == 1.0
    assert kutu.layout().contentsMargins().top() < bos                        # kutu öne "yaklaşır"
    assert kutu.etiket.property("odak") is True
    kutu.grab()
    QApplication.sendEvent(g.parola, QFocusEvent(QEvent.Type.FocusOut, Qt.FocusReason.MouseFocusReason))
    kutu.animasyon.setCurrentTime(kutu.animasyon.duration())
    assert kutu.seviye == 0.0 and kutu.layout().contentsMargins().top() == bos
    assert g.ad_kutusu.etiket is not None                                     # giriş adında da var
    g.close()


def test_yazarken_nabiz(qapp):
    g = LoginView()
    g.parola.setText("a")
    assert g.parola_kutusu.nabiz > 0


def test_caps_lock_uyarisi(qapp):
    g = LoginView(); g.show()
    durum = {"acik": True}
    g.caps_uyarisi.sorgu = lambda: durum["acik"]
    QApplication.sendEvent(g.parola, QKeyEvent(QEvent.Type.KeyRelease, Qt.Key.Key_CapsLock,
                                               Qt.KeyboardModifier.NoModifier))
    assert g.caps_uyarisi.isVisibleTo(g) and "Caps Lock açık" in g.caps_uyarisi.text()
    durum["acik"] = False
    QApplication.sendEvent(g.parola, QKeyEvent(QEvent.Type.KeyRelease, Qt.Key.Key_CapsLock,
                                               Qt.KeyboardModifier.NoModifier))
    assert not g.caps_uyarisi.isVisibleTo(g)
    g.close()


def test_anahtar_durum_seridi_gercek_akisi_yansitir(qapp):
    g = LoginView(); g.show()
    s = g.anahtar_seridi
    assert s.durum == "kilitli" and "kilitli" in s.ozet.text()
    g.parola.setText("x")
    assert s.durum == "hazir" and "PBKDF2" in s.ozet.text()
    g.set_busy(True)
    assert s.durum == "dogrulaniyor"
    g.set_busy(False); g.show_error("Giriş adı veya parola hatalı.")
    assert s.durum == "hata"
    assert not s.ayrinti.isVisibleTo(g)
    QTest.mouseClick(s.dugme, Qt.MouseButton.LeftButton)                      # tıklayınca teknik ayrıntı
    metin = s.ayrinti.text()
    assert s.ayrinti.isVisibleTo(g)
    for terim in ("PBKDF2-HMAC-SHA256", "10.000", "HKDF", "AES-256-CBC", "HMAC-SHA256", "RSA-2048"):
        assert terim in metin
    assert s.dugme.toolTip()                                                  # üzerine gelince de özet
    g.close()


# --- Yazı tipleri ve logo ---

def test_yazi_tipi_zinciri_yuklu_olani_secer():
    from app.ui.theme import yazi_tipi_sec
    assert yazi_tipi_sec(("Yok Font", "Bahnschrift", "Segoe UI"), {"Segoe UI", "Bahnschrift"}) == "Bahnschrift"
    assert yazi_tipi_sec(("Yok Font", "Hic Yok"), {"Arial"}) == "Hic Yok"     # hiçbiri yoksa son yedek


def test_stil_baslik_ve_mono_yazi_tipleri(qapp):
    from app.ui.theme import YAZI_TIPLERI, stil
    s = stil("koyu")
    assert YAZI_TIPLERI()["baslik"] in s and YAZI_TIPLERI()["mono"] in s
    assert "__" not in s                                                      # yer tutucu kalmadı


def test_logo_pencere_ikonu_ve_sol_ust(qapp):
    from PyQt6.QtWidgets import QLabel
    from app.ui.branding import logo_ikonu
    assert not logo_ikonu().isNull()
    g = LoginView()
    assert g.marka.findChild(QLabel, "logo").pixmap() is not None
    assert not g.marka.findChild(QLabel, "logo").pixmap().isNull()


# --- Revize 3: tek merkezli kart, palet, ikon, konsolsuz başlatma ---

def test_tek_merkezli_kart_ve_serit_kartin_ustunde(qapp):
    from PyQt6.QtWidgets import QFrame
    g = LoginView(); g.set_accounts(HESAPLAR)
    assert g.findChild(QFrame, "ayrac") is None                               # ikiye bölünmüş düzen yok
    assert g._kart.isAncestorOf(g.cark) and g._kart.isAncestorOf(g.anahtar_seridi)
    assert g._kart.maximumWidth() <= 480
    assert g.cark.isVisibleTo(g)


def test_hesap_yokken_serit_gizli(qapp):
    g = LoginView()
    assert not g.cark.isVisibleTo(g) and g.giris_adi.isVisibleTo(g)


def test_oxford_mavisi_ve_sampanya_paleti_neon_yok(qapp):
    from app.ui.theme import stil
    s = stil("koyu").lower()
    assert "#002147" in s and "#050e1d" in s and "#d4af37" in s
    for neon in ("#36c5f0", "#5fd3f3", "#9fe6fa", "#7fd9f5", "#4f7cff", "54,197,240", "120,200,255"):
        assert neon not in s


def test_kalin_yazi_tipleri(qapp):
    from app.ui.theme import BASLIK_ZINCIRI, stil
    assert BASLIK_ZINCIRI[:3] == ("Montserrat", "Bahnschrift", "Segoe UI Semibold")
    s = stil("koyu")
    assert "font-weight: 800" in s and "letter-spacing: 2px" in s


def test_cok_cozunurluklu_ico(qapp):
    import struct
    from app.ui.branding import IKON_DOSYASI
    veri = IKON_DOSYASI.read_bytes()
    ayrilmis, tur, adet = struct.unpack("<HHH", veri[:6])
    assert (ayrilmis, tur) == (0, 1)
    boyutlar = {veri[6 + 16 * i] or 256 for i in range(adet)}
    assert {16, 32, 48, 256} <= boyutlar


def test_baslat_bat_konsolsuz():
    from pathlib import Path
    bat = (Path(__file__).resolve().parent.parent / "baslat.bat").read_text(encoding="utf-8")
    assert 'start "" ".venv\\Scripts\\pythonw.exe" -m app.main' in bat
