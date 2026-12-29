"""Revize: hibrit ana ekran (Y1 zaman omurgası + Y2 cam çerçeve + altta yüzen mesaj kapsülü).

- Sol: yalnızca üyesi olunan sohbetler + OTURUM özeti; üyesi olunmayan kanallar İzolasyon Denetimi panelinde.
- Orta: cam çerçeve içinde dikey altın omurga; kendi iletileri sağda, karşı tarafınkiler solda.
- Sağ: tıklanan iletinin şifreli paketi (IV, şifreli metin, HMAC, RSA-PSS imza); × ile kapanır, yeniden açılır.
- Ayarlar paneli: parola, tema, otomatik oturum kilidi, anahtar parmak izleri.
"""
import json

import pytest
from PyQt6.QtCore import Qt
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QLabel

from app.common.preferences import Preferences
from tests.test_ui import GIZLI, PAROLA, giris_yap, pencere, tum_metinler, uc_kullanici  # noqa: F401


def _gonder(ana, metin):
    ana.mesaj_kutusu.setText(metin); ana.gonder_dugmesi.click()


# --- Tercihler (veritabanı gerekmez) ---

def test_tercihler_varsayilan_ve_kalici(tmp_path):
    yol = tmp_path / "tercihler.json"
    t = Preferences(yol)
    assert t.lock_minutes("ayse") == 15
    t.set_lock_minutes("ayse", 5)
    t2 = Preferences(yol)
    assert t2.lock_minutes("ayse") == 5
    assert t2.lock_minutes("baska") == 15                       # kullanıcı başına
    veri = json.loads(yol.read_text(encoding="utf-8"))
    assert set(veri["kullanicilar"]["ayse"]) == {"kilit_dk"}                     # yalnızca kilit süresi


def test_tercihler_gecersiz_degerleri_reddeder(tmp_path):
    yol = tmp_path / "tercihler.json"
    t = Preferences(yol)
    with pytest.raises(ValueError):
        t.set_lock_minutes("ayse", 7)
    yol.write_text('{"kullanicilar": {"ayse": {"kilit_dk": 3}}}', encoding="utf-8")
    assert t.lock_minutes("ayse") == 15                         # elle bozulan dosya
    yol.write_text("bozuk", encoding="utf-8")
    assert t.lock_minutes("ayse") == 15
    t.set_lock_minutes("ayse", 0)                               # 0 = kapalı
    assert t.lock_minutes("ayse") == 0


def test_bellekte_tercihler_dosyaya_yazmaz():
    t = Preferences(None)
    t.set_lock_minutes("ayse", 5)
    assert t.lock_minutes("ayse") == 5 and t.path is None


# --- Servis ve denetleyici ---

def test_mesaj_gorunumunde_imza_ve_parmak_izleri(pencere, uc_kullanici, db):
    giris_yap(pencere, "kullanici_a")
    a = pencere.ana
    a.open_channel_by_code("kullanici_a-kullanici_b")
    _gonder(a, GIZLI)
    d = a.denetleyici
    m = d.messages(a._acik.id)[-1]
    with db.transaction() as c:
        imza = c.execute("SELECT signature FROM messages WHERE id = %s", (m.id,)).fetchone()[0]
    assert m.signature_hex == bytes(imza).hex() and len(m.signature_hex) == 512
    izler = d.key_fingerprints()
    assert set(izler) == {"sarmalama", "imza"} and izler["sarmalama"] != izler["imza"]
    assert all(len(v) == 16 and int(v, 16) >= 0 for v in izler.values())


# --- Yerleşim ---

def test_hibrit_yerlesim(pencere, uc_kullanici):
    from app.ui.animations import AkanZemin
    from app.ui.timeline import MesajKapsulu, ZamanOmurgasi
    giris_yap(pencere, "kullanici_a")
    a = pencere.ana
    assert isinstance(a, AkanZemin)                                     # Oxford mavisi akan zemin tam ekran
    assert isinstance(a.mesaj_alani, ZamanOmurgasi) and isinstance(a.kapsul, MesajKapsulu)
    assert a.sohbet_cercevesi.isAncestorOf(a.mesaj_alani) and a.sohbet_cercevesi.isAncestorOf(a.kapsul)
    for w in (a.tek_dugmesi, a.mesaj_kutusu, a.sayac, a.gonder_dugmesi):
        assert a.kapsul.isAncestorOf(w)
    assert a.kapsul.maximumWidth() < a.sohbet_cercevesi.width()        # kenarlara yapışık bar değil
    assert not hasattr(a, "tema_dugmesi") and not hasattr(a, "parola_dugmesi")
    assert a.ayarlar_dugmesi.isVisible() and a.izolasyon_dugmesi.isVisible()
    assert "kullanici_a" in a.oturum_karti_metni() and "15 dk" in a.oturum_karti_metni()
    assert "önizleme" not in tum_metinler(a).lower()


def test_sohbet_listesinde_yalnizca_kendi_kanallari(pencere, uc_kullanici):
    giris_yap(pencere, "kullanici_c")
    c = pencere.ana
    assert set(c.ray_dugmeleri) == {"kullanici_a-kullanici_c", "kullanici_b-kullanici_c"}
    assert "kullanici_a-kullanici_b" not in tum_metinler(c.sohbet_listesi)
    assert "1" in c.izolasyon_dugmesi.text()


def test_tekerlek_ile_sohbet_gecisi(pencere, uc_kullanici):
    giris_yap(pencere, "kullanici_a")
    a = pencere.ana
    a.open_channel_by_code("kullanici_a-kullanici_b")
    a.sohbet_listesi.kaydir(1)
    assert a._acik.code == "kullanici_a-kullanici_c"
    a.sohbet_listesi.kaydir(1)                                          # sonda kalır
    assert a._acik.code == "kullanici_a-kullanici_c"
    a.sohbet_listesi.kaydir(-1)
    assert a._acik.code == "kullanici_a-kullanici_b"


def test_omurgada_kendi_saga_karsi_sola(pencere, uc_kullanici, qapp):
    giris_yap(pencere, "kullanici_a")
    pencere.ana.open_channel_by_code("kullanici_a-kullanici_b")
    _gonder(pencere.ana, "A'dan merhaba")
    pencere.ana.kullanici_degistir.click()
    giris_yap(pencere, "kullanici_b")
    b = pencere.ana
    b.open_channel_by_code("kullanici_a-kullanici_b")
    _gonder(b, "B'den selam")
    qapp.processEvents()
    satirlar = b.mesaj_alani.satirlar()
    assert [s.mesaj.text for s in satirlar] == ["A'dan merhaba", "B'den selam"]      # kronolojik
    orta = b.mesaj_alani.width() / 2
    karsi, kendi = satirlar
    assert not karsi.kendi and karsi.balon.geometry().right() < orta
    assert kendi.kendi and kendi.balon.geometry().left() > orta


# --- Paket kartı ---

def test_paket_karti_tiklanan_iletinin_sifreli_alanlarini_gosterir(pencere, uc_kullanici, qapp):
    giris_yap(pencere, "kullanici_a")
    a = pencere.ana
    a.open_channel_by_code("kullanici_a-kullanici_b")
    _gonder(a, GIZLI); _gonder(a, "ikinci ileti")
    qapp.processEvents()
    ilk = a.mesaj_alani.satirlar()[0]
    QTest.mouseClick(ilk.balon, Qt.MouseButton.LeftButton)
    k = a.paket_karti
    assert k.isVisible() and k.mesaj_id == ilk.mesaj.id
    metin = tum_metinler(k).replace("\n", "")
    for alan in (ilk.mesaj.iv_hex, ilk.mesaj.mac_hex, ilk.mesaj.ciphertext_hex[:64], ilk.mesaj.signature_hex[:64]):
        assert alan in metin
    assert GIZLI not in tum_metinler(k) and "kullanici_a" in metin
    assert ilk.balon.property("secili") is True
    k.kapat_dugmesi.click()
    assert not k.isVisible() and a.paket_ac_dugmesi.isVisible()
    a.paket_ac_dugmesi.click()
    assert k.isVisible() and not a.paket_ac_dugmesi.isVisible()


# --- İzolasyon Denetimi ---

def test_izolasyon_paneli_yalnizca_sifreli(pencere, uc_kullanici):
    giris_yap(pencere, "kullanici_a")
    pencere.ana.open_channel_by_code("kullanici_a-kullanici_b")
    _gonder(pencere.ana, GIZLI)
    pencere.ana.kullanici_degistir.click()
    giris_yap(pencere, "kullanici_c")
    c = pencere.ana
    assert not c.izolasyon_paneli.isVisible()
    c.izolasyon_dugmesi.click()
    p = c.izolasyon_paneli
    assert p.isVisible() and list(p.kanal_dugmeleri) == ["kullanici_a-kullanici_b"]
    metin = tum_metinler(p)
    assert "ŞİFRELİ" in metin and "üyesi değilsiniz" in metin
    assert GIZLI not in tum_metinler(pencere)
    p.kapat_dugmesi.click()
    assert not p.isVisible()


# --- Ayarlar paneli ---

def test_ayarlar_paneli_icerigi_ve_parola(pencere, uc_kullanici):
    giris_yap(pencere, "kullanici_a")
    a = pencere.ana
    a.ayarlar_dugmesi.click()
    p = a.ayarlar_paneli
    assert p.isVisible()
    metin = tum_metinler(p)
    for baslik in ("Parola", "Tema", "Otomatik oturum kilidi", "Cihaz & anahtar parmak izi"):
        assert baslik in metin
    assert "Varsayılan ileti süresi" not in metin and not hasattr(p, "sure_dugmeleri")   # süreli mesaj kalktı
    izler = a.denetleyici.key_fingerprints()
    assert all(" ".join(v[i:i + 4] for i in range(0, 16, 4)) in metin for v in izler.values())
    p.parola_dugmesi.click()
    assert a.parola_penceresi.isVisible()
    a.parola_penceresi.reject()
    p.kapat_dugmesi.click()
    assert not p.isVisible()


def test_ayarlar_tema_ve_kilit(pencere, uc_kullanici):
    from app.ui.theme import ACIK_TEMA_ISARETI
    giris_yap(pencere, "kullanici_a")
    a = pencere.ana
    a.ayarlar_dugmesi.click()
    p = a.ayarlar_paneli
    p.tema_dugmeleri["acik"].click()
    assert ACIK_TEMA_ISARETI in pencere.styleSheet() and p.tema_dugmeleri["acik"].property("secili") is True
    p.tema_dugmeleri["koyu"].click()
    assert ACIK_TEMA_ISARETI not in pencere.styleSheet()
    p.kilit_dugmeleri[5].click()
    assert a.denetleyici.lock_minutes == 5 and a.kilit_zamanlayici.interval() == 5 * 60_000
    assert a.kilit_zamanlayici.isActive() and "5 dk" in a.oturum_karti_metni()
    p.kilit_dugmeleri[0].click()
    assert not a.kilit_zamanlayici.isActive() and "Kapalı" in a.oturum_karti_metni()


def test_otomatik_oturum_kilidi_giris_ekranina_doner(pencere, uc_kullanici):
    giris_yap(pencere, "kullanici_a")
    a = pencere.ana
    oturum = a.denetleyici.session
    a.denetleyici.set_lock_minutes(5); a.kilidi_kur()
    a.kilit_zamanlayici.timeout.emit()
    assert pencere.yigin.currentWidget() is pencere.giris
    assert oturum.wrap_private_key is None and a.denetleyici is None
    assert "kilitlendi" in pencere.giris.bilgi_etiketi.text()


# --- Mikro animasyonlar ---

def test_kapsul_odak_ve_gonderim_animasyonu(pencere, uc_kullanici, qapp):
    giris_yap(pencere, "kullanici_a")
    a = pencere.ana
    a.open_channel_by_code("kullanici_a-kullanici_b")
    a.mesaj_kutusu.setFocus(); qapp.processEvents()
    assert a.kapsul.animasyon.endValue() == 1.0                         # altın odak parlaması + yükselme
    a.mesaj_kutusu.setText("abc")
    assert a.sayac.text().startswith("3")
    _gonder(a, "yeni ileti")
    assert a.kapsul.nabiz_animasyonu.state() == a.kapsul.nabiz_animasyonu.State.Running
    son = a.mesaj_alani.satirlar()[-1]
    assert son.mesaj.text == "yeni ileti" and getattr(son, "_belirme", None) is not None
    assert a.paket_karti.mesaj_id == son.mesaj.id                       # gönderilen paket hemen kartta
