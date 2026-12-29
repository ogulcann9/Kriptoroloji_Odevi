"""Marka ögeleri: Mühür'ün bukalemun amblemi ve yazı markası.

Amblem `assets/logo.svg` dosyasında elle yazılmış tek kalın çizgiden oluşur (hazır görsel yok): sivri miğferli
baş ve kavisli sırt bukalemunu, sarmal kuyruk korunan kapalı döngüyü, tek keskin göz bütünlüğü gözeten
doğrulamayı simgeler. Zemin mat Oxford mavisi, çizgi şampanya altınıdır.
`assets/app_icon.ico` aynı SVG'den scripts/ikon_uret.py ile üretilir (16-256 px); pencere/görev çubuğu ikonu
ve masaüstü kısayolu bunu kullanır. Uygulama içindeki logo SVG'den her boyutta keskin çizilir.
"""
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QIcon, QPixmap
from PyQt6.QtWidgets import QApplication, QHBoxLayout, QLabel, QWidget

from .theme import UYGULAMA_ADI, VARLIKLAR

LOGO_DOSYASI = VARLIKLAR / "logo.svg"
IKON_DOSYASI = VARLIKLAR / "app_icon.ico"


def logo_ikonu() -> QIcon:
    """Pencere ve görev çubuğu ikonu (çok çözünürlüklü .ico; yoksa SVG)."""
    return QIcon(str(IKON_DOSYASI if IKON_DOSYASI.exists() else LOGO_DOSYASI))


def logo_pixmap(boyut: int) -> QPixmap:
    """Ekran ölçeğine (ör. %150) göre keskin çizilmiş logo."""
    oran = QApplication.instance().devicePixelRatio() if QApplication.instance() else 1.0
    pm = QIcon(str(LOGO_DOSYASI)).pixmap(int(boyut * oran), int(boyut * oran))
    pm.setDevicePixelRatio(oran)
    return pm


def marka_bileseni(boyut: int = 32, yazi_adi: str = "markaYazi") -> QWidget:
    """Logo + 'MÜHÜR' yazı markası (sol üst köşe)."""
    w = QWidget(); w.setObjectName("markaBileseni")
    h = QHBoxLayout(w); h.setContentsMargins(0, 0, 0, 0); h.setSpacing(10)
    logo = QLabel(); logo.setObjectName("logo"); logo.setPixmap(logo_pixmap(boyut))
    logo.setFixedSize(boyut, boyut); logo.setScaledContents(True)     # ekran ölçeğinden bağımsız tam sığar
    h.addWidget(logo)
    yazi = QLabel(UYGULAMA_ADI); yazi.setObjectName(yazi_adi)
    h.addWidget(yazi)
    return w
