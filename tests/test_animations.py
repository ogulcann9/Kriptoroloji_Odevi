"""Revize: giriş ekranının akan zemini ve düğmelerin yumuşak parlama animasyonu.

Animasyonlar yalnızca görseldir; burada doğru bağlandıkları, ekran gizlenince durdukları (boşuna işlemci
harcanmaz) ve uç değerlere doğru ulaştıkları denetlenir.
"""
from PyQt6.QtCore import QEvent
from PyQt6.QtGui import QEnterEvent
from PyQt6.QtCore import QPointF
from PyQt6.QtWidgets import QApplication, QPushButton

from app.ui.animations import AkanZemin, ParlamaEfekti


def test_akan_zemin_ilerler_ve_gizlenince_durur(qapp):
    z = AkanZemin()
    z.resize(400, 300); z.show(); qapp.processEvents()
    assert z.zamanlayici.isActive()
    once = z.faz
    z.ilerle()
    assert z.faz > once
    z.grab()                                   # boyama hatasız çalışır
    z.hide(); qapp.processEvents()
    assert not z.zamanlayici.isActive()        # görünmezken işlemci harcamaz
    z.close()


def _gir(w):
    QApplication.sendEvent(w, QEnterEvent(QPointF(5, 5), QPointF(5, 5), QPointF(5, 5)))


def test_parlama_uzerine_gelince_artar_ayrilinca_soner(qapp):
    d = QPushButton("Giriş yap")
    p = ParlamaEfekti(d)
    assert p.seviye == 0.0
    _gir(d)
    p.animasyon.setCurrentTime(p.animasyon.duration())     # animasyonu sonuna sar
    assert p.seviye == 1.0 and p.efekt.blurRadius() > 20 and p.efekt.color().alpha() > 100
    QApplication.sendEvent(d, QEvent(QEvent.Type.Leave))
    p.animasyon.setCurrentTime(p.animasyon.duration())
    assert p.seviye == 0.0 and p.efekt.color().alpha() == 0
    assert not p.efekt.isEnabled()                         # sönükken efekt kapalı (performans)


def test_devre_disi_dugme_parlamaz(qapp):
    d = QPushButton("x"); p = ParlamaEfekti(d)
    d.setEnabled(False)
    _gir(d)
    assert p.animasyon.state() != p.animasyon.State.Running and p.seviye == 0.0


def test_belirme_art_arda_cagrilinca_cokmez(qapp):
    from PyQt6.QtWidgets import QWidget
    from app.ui.animations import belirme_animasyonu
    w = QWidget()
    belirme_animasyonu(w); belirme_animasyonu(w, 200, 0.4)
    w._belirme.setCurrentTime(100)
    assert 0.4 < w.graphicsEffect().opacity() < 1.0
    w._belirme.setCurrentTime(200)
    assert w.graphicsEffect() is None                     # bitince efekt kaldırılır
    belirme_animasyonu(w)                                 # yeniden kullanılabilir
    assert w.graphicsEffect().opacity() == 0.0
