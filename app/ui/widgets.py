"""Ekranların ortak küçük yapı taşları."""
from PyQt6 import sip
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QAction, QColor, QIcon
from PyQt6.QtWidgets import QGraphicsDropShadowEffect, QLabel, QLineEdit, QWidget

from .theme import VARLIKLAR, avatar_stili, bas_harfler


def etiket(metin: str, ad: str = "", sar: bool = False) -> QLabel:
    e = QLabel(metin)
    if ad:
        e.setObjectName(ad)
    e.setWordWrap(sar)
    return e


def alan(yer_tutucu: str = "", parola: bool = False) -> QLineEdit:
    a = QLineEdit()
    a.setPlaceholderText(yer_tutucu)
    if parola:
        a.setEchoMode(QLineEdit.EchoMode.Password)
        parola_goster_dugmesi(a)
    return a


def parola_goster_dugmesi(a: QLineEdit) -> QAction:
    """Parola alanının sağına 👁 düğmesi ekler: yazım hatasını kayıttan önce görebilmek için. Alan
    boşaltılınca (giriş sonrası, pencere kapanınca) parola kendiliğinden yeniden gizlenir."""
    goz, goz_kapali = QIcon(str(VARLIKLAR / "goz.svg")), QIcon(str(VARLIKLAR / "goz_kapali.svg"))
    eylem = a.addAction(goz, QLineEdit.ActionPosition.TrailingPosition)
    eylem.setToolTip("Parolayı göster")

    def ayarla(goster: bool) -> None:
        a.setEchoMode(QLineEdit.EchoMode.Normal if goster else QLineEdit.EchoMode.Password)
        eylem.setIcon(goz_kapali if goster else goz)
        eylem.setToolTip("Parolayı gizle" if goster else "Parolayı göster")

    eylem.triggered.connect(lambda: ayarla(a.echoMode() == QLineEdit.EchoMode.Password))
    a.textChanged.connect(lambda metin: None if metin else ayarla(False))
    a.goster_eylemi = eylem
    return eylem


def golge(w: QWidget, bulaniklik: int = 60, dikey: int = 18, saydamlik: int = 120) -> None:
    efekt = QGraphicsDropShadowEffect(w)
    efekt.setBlurRadius(bulaniklik)
    efekt.setOffset(0, dikey)
    efekt.setColor(QColor(0, 0, 0, saydamlik))
    w.setGraphicsEffect(efekt)


def avatar(kullanici_adi: str, gorunen_ad: str, cap: int = 32) -> QLabel:
    a = QLabel(bas_harfler(gorunen_ad))
    a.setFixedSize(cap, cap)
    a.setAlignment(Qt.AlignmentFlag.AlignCenter)
    a.setStyleSheet(avatar_stili(kullanici_adi, cap // 2) + f"font-size: {max(11, cap // 3)}px;")
    return a


def durum_ver(w: QWidget, ozellik: str, deger) -> None:
    """QSS'te [ozellik="..."] seçicisinin yeniden uygulanması için özelliği ayarlayıp stili tazeler."""
    w.setProperty(ozellik, deger)
    w.style().unpolish(w)
    w.style().polish(w)


# Pencereden çıkarılan ama Qt'nin henüz silmediği bileşenler. Python referansı burada tutulur; aksi hâlde
# örneğin bir kartın × düğmesi kendi tıklama olayı sürerken bellekten silinir ve uygulama çöker.
_SILINECEKLER: list = []


def temizle(yerlesim) -> None:
    """Yerleşimdeki tüm bileşenleri HEMEN pencereden çıkarır (önceki kullanıcının metni ekranda/ağaçta
    kalmasın); asıl silme Qt olay döngüsüne bırakılır (deleteLater)."""
    _SILINECEKLER[:] = [w for w in _SILINECEKLER if not sip.isdeleted(w)]
    while yerlesim.count():
        oge = yerlesim.takeAt(0)
        w = oge.widget()
        if w is not None:
            w.hide()
            w.setParent(None)
            _SILINECEKLER.append(w)
            w.deleteLater()
        elif oge.layout() is not None:
            temizle(oge.layout())


class MesajEtiketi(QLabel):
    """Hata/bilgi satırı: boşken gizlenir, böylece formda boş yer kaplamaz."""

    def __init__(self, ad: str) -> None:
        super().__init__("")
        self.setObjectName(ad)
        self.setWordWrap(True)
        self.hide()

    def setText(self, metin: str) -> None:   # noqa: N802 — Qt adı
        super().setText(metin)
        self.setVisible(bool(metin))

    def clear(self) -> None:
        self.setText("")
