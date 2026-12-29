"""Revize 4: kayıt ekranı giriş ekranıyla aynı dar, dikey kart diline taşındı.

Canlı avatar önizlemesi, tek sütun alanlar, tek satırlık anahtar şeridi (kayıtta ilerleme çubuğuna dönüşür)
ve kartın altındaki "Zaten hesabınız var mı? Giriş yapın" bağlantısı. Veritabanı gerekmez.
"""
from PyQt6.QtCore import Qt
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QLabel

from app.ui.form_effects import OdakKutusu
from app.ui.register_view import RegisterView


def _kayit(qapp):
    k = RegisterView(); k.resize(1200, 800); k.show(); qapp.processEvents()
    return k


def test_dar_dikey_kart_ve_logo(qapp):
    k = _kayit(qapp)
    assert k._kart.maximumWidth() <= 480
    alanlar = [k.giris_adi, k.gorunen_ad, k.parola, k.parola_tekrar]
    konumlar = [a.mapTo(k, a.rect().topLeft()) for a in alanlar]
    assert [p.y() for p in konumlar] == sorted(p.y() for p in konumlar)       # alt alta
    assert len({p.x() for p in konumlar}) == 1                                # tek sütun
    assert all(isinstance(a.parent(), OdakKutusu) for a in alanlar)           # altın odak efekti
    assert k.marka.findChild(QLabel, "logo") is not None
    k.close()


def test_canli_avatar_onizlemesi(qapp):
    k = _kayit(qapp)
    assert k.onizleme.harfler == "?"
    k.giris_adi.setText("ayse_sahin")
    assert k.onizleme.harfler == "A" and k.onizleme_kullanici.text() == "@ayse_sahin"
    k.gorunen_ad.setText("Ayşe Gül Şahin")
    assert k.onizleme.harfler == "AŞ" and k.onizleme_ad.text() == "Ayşe Gül Şahin"
    k.reset()
    assert k.onizleme.harfler == "?"
    k.close()


def test_eski_buyuk_teknik_kutu_yok_tek_satir_serit(qapp):
    k = _kayit(qapp)
    assert k.findChildren(QLabel, "cip") == [] and k.findChildren(QLabel, "seritBaslik") == []
    s = k.durum_seridi
    assert "RSA-2048 & AES-256" in s.ozet.text() and not s.ayrinti.isVisibleTo(k)
    QTest.mouseClick(s.dugme, Qt.MouseButton.LeftButton)
    for terim in ("Miller-Rabin", "OAEP", "PSS", "PBKDF2"):
        assert terim in s.ayrinti.text()
    assert s.ayrinti.isVisibleTo(k)
    k.close()


def test_kayitta_serit_ilerleme_cubuguna_donusur(qapp):
    k = _kayit(qapp)
    assert not k.ilerleme.isVisibleTo(k)
    k.set_busy(True)
    k.set_progress("RSA-2048 imza anahtarı üretiliyor…", 35)
    assert k.ilerleme.isVisibleTo(k) and k.ilerleme.value() == 35
    assert "imza" in k.ilerleme_metni.text() and k.ilerleme_yuzde.text() == "%35"
    k.set_progress("Kanallar açılıyor, kanal anahtarları RSA-OAEP ile sarmalanıyor…", 85)
    assert k.ilerleme_metni.text() == "Kanallar açılıyor…"                    # dar şerit için kısaltılır
    assert "RSA-OAEP" in k.durum_seridi.toolTip()                             # tam metin ipucunda
    k.set_busy(False); k.show_error("Bu giriş adı zaten alınmış.")
    assert not k.ilerleme.isVisibleTo(k) and k.durum_seridi.durum == "hata"
    k.reset()
    assert k.durum_seridi.durum == "bekliyor"
    k.close()


def test_sade_alt_duzen_ve_girise_don_baglantisi(qapp):
    k = _kayit(qapp)
    assert k.kayit_dugmesi.text().startswith("Kayıt ol") and k._kart.isAncestorOf(k.kayit_dugmesi)
    assert k.girise_don.objectName() == "baglanti" and k.girise_don.text() == "Giriş yapın"
    assert not k._kart.isAncestorOf(k.girise_don)                             # kartın hemen altında
    assert "Zaten hesabınız var mı?" in "\n".join(e.text() for e in k.findChildren(QLabel))
    k.close()
