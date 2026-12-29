"""Form alanlarının canlı odak efektleri ve Caps Lock uyarısı (yalnızca görsel kolaylık).

- OdakKutusu: yazı kutusunu sarar. Kutuya tıklanınca kutu birkaç piksel büyüyerek öne "yaklaşır", etrafında
  yumuşak bir şampanya altını hale belirir ve kenarında yavaşça dönen bir ışık halkası akar; etiketi de renk
  değiştirir. Yazarken her tuşta kısa bir ışık nabzı atar. Hale, gölge efekti yerine katmanlı yuvarlak
  dikdörtgenlerle çizilir (akan zeminde her karede yeniden hesaplanan gölgeye göre çok ucuz).
- CapsLockUyarisi: parola alanındayken Caps Lock açıksa "⇧ Caps Lock açık" uyarısını gösterir. Durum Windows'ta
  GetKeyState ile okunur (Qt'de taşınabilir bir sorgu yok); diğer sistemlerde uyarı hiç görünmez.
"""
import sys

from PyQt6.QtCore import QEasingCurve, QEvent, QObject, QRectF, Qt, QTimer, QVariantAnimation
from PyQt6.QtGui import QColor, QConicalGradient, QPainter, QPen
from PyQt6.QtWidgets import QLabel, QLineEdit, QSizePolicy, QVBoxLayout, QWidget

from .widgets import durum_ver

BOS_KENAR, ODAK_KENAR = 8, 5         # odakta kutu her yönde 3 px büyür
ALAN_YUKSEKLIGI = 40
ETIKET_RENGI, ETIKET_ODAK_RENGI = QColor("#CBD5E1"), QColor("#D4AF37")


def _karistir(a: QColor, b: QColor, k: float) -> str:
    return QColor(int(a.red() + (b.red() - a.red()) * k), int(a.green() + (b.green() - a.green()) * k),
                  int(a.blue() + (b.blue() - a.blue()) * k)).name()


class OdakKutusu(QWidget):
    def __init__(self, alan: QLineEdit, etiket: QLabel | None = None, ust=None, yukseklik: int = ALAN_YUKSEKLIGI,
                 bos_kenar: int = BOS_KENAR, odak_kenar: int = ODAK_KENAR) -> None:
        super().__init__(ust)
        self._bos, self._odak = bos_kenar, odak_kenar
        self.alan, self.etiket = alan, etiket
        self.seviye = 0.0                 # odak düzeyi 0..1
        self.nabiz = 0.0                  # yazarken kısa ışık atımı 0..1
        self._aci = 0.0
        yerlesim = QVBoxLayout(self)
        yerlesim.setContentsMargins(bos_kenar, bos_kenar, bos_kenar, bos_kenar)
        alan.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        if yukseklik != ALAN_YUKSEKLIGI:
            alan.setProperty("kompakt", True)          # temada QLineEdit[kompakt="true"]: 36 px (kompakt formlar)
        yerlesim.addWidget(alan)
        self.setFixedHeight(yukseklik + 2 * bos_kenar)

        self.animasyon = QVariantAnimation(self)
        self.animasyon.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.animasyon.valueChanged.connect(self._uygula)
        self._nabiz_anim = QVariantAnimation(self)
        self._nabiz_anim.setStartValue(1.0); self._nabiz_anim.setEndValue(0.0); self._nabiz_anim.setDuration(450)
        self._nabiz_anim.setEasingCurve(QEasingCurve.Type.OutQuad)
        self._nabiz_anim.valueChanged.connect(self._nabiz_uygula)
        self._halka = QTimer(self); self._halka.setInterval(33)          # dönen ışık halkası (yalnızca odakta)
        self._halka.timeout.connect(self._halka_ilerle)
        alan.installEventFilter(self)
        alan.textChanged.connect(lambda metin: self._yazildi() if metin else None)

    # --- olaylar ---

    def eventFilter(self, nesne: QObject, olay: QEvent) -> bool:
        if olay.type() == QEvent.Type.FocusIn:
            self._git(1.0)
            self._halka.start()
            if self.etiket is not None:
                durum_ver(self.etiket, "odak", True)
        elif olay.type() == QEvent.Type.FocusOut:
            self._git(0.0)
            if self.etiket is not None:
                durum_ver(self.etiket, "odak", False)
        return False

    def _yazildi(self, *_) -> None:
        self.nabiz = 1.0
        self._nabiz_anim.stop(); self._nabiz_anim.start()
        self.update()

    def _git(self, hedef: float) -> None:
        self.animasyon.stop()
        self.animasyon.setStartValue(self.seviye); self.animasyon.setEndValue(hedef)
        self.animasyon.setDuration(280 if hedef else 220)
        self.animasyon.start()

    def _uygula(self, k) -> None:
        self.seviye = float(k)
        kenar = round(self._bos - (self._bos - self._odak) * self.seviye)
        self.layout().setContentsMargins(kenar, kenar, kenar, kenar)
        if self.etiket is not None:
            self.etiket.setStyleSheet(f"color: {_karistir(ETIKET_RENGI, ETIKET_ODAK_RENGI, self.seviye)};")
        if self.seviye <= 0.001:
            self._halka.stop()
        self.update()

    def _nabiz_uygula(self, k) -> None:
        self.nabiz = float(k)
        self.update()

    def _halka_ilerle(self) -> None:
        self._aci = (self._aci - 6) % 360      # ~6 sn'de bir tam tur: yavaş, sakin
        self.update()

    # --- çizim ---

    def paintEvent(self, olay) -> None:
        guc = min(1.0, self.seviye + 0.6 * self.nabiz)
        if guc <= 0.001:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        kutu = QRectF(self.alan.geometry())
        p.setPen(Qt.PenStyle.NoPen)
        for katman in range(1, 5):                       # yumuşak hale
            genis = katman * 1.25
            renk = QColor("#D4AF37"); renk.setAlphaF(0.08 * guc * (5 - katman) / 4)
            p.setBrush(renk)
            p.drawRoundedRect(kutu.adjusted(-genis, -genis, genis, genis), 9 + genis, 9 + genis)
        if self.seviye > 0.01:                            # kenarda akan ışık halkası
            halka = QConicalGradient(kutu.center(), self._aci)
            for durak, hex_, alfa in ((0.0, "#E6CB73", 0.95), (0.25, "#94A3B8", 0.30), (0.5, "#D4AF37", 0.06),
                                      (0.75, "#94A3B8", 0.30), (1.0, "#E6CB73", 0.95)):
                c = QColor(hex_); c.setAlphaF(alfa * self.seviye); halka.setColorAt(durak, c)
            p.setPen(QPen(halka, 1.6)); p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(kutu.adjusted(-1.2, -1.2, 1.2, 1.2), 10, 10)
        p.end()


def capslock_acik() -> bool:
    if sys.platform != "win32":
        return False
    import ctypes
    return bool(ctypes.windll.user32.GetKeyState(0x14) & 1)     # VK_CAPITAL; düşük bit = açık


class CapsLockUyarisi(QLabel):
    def __init__(self, alan: QLineEdit, sorgu=capslock_acik) -> None:
        super().__init__("⇧  Caps Lock açık")
        self.setObjectName("capsUyari")
        self.setToolTip("Büyük harf kilidi açık; parola büyük/küçük harfe duyarlıdır.")
        self.sorgu = sorgu
        self._alan = alan
        self.hide()
        alan.installEventFilter(self)

    def eventFilter(self, nesne: QObject, olay: QEvent) -> bool:
        tur = olay.type()
        if tur in (QEvent.Type.FocusIn, QEvent.Type.KeyPress, QEvent.Type.KeyRelease):
            self.guncelle()
        elif tur == QEvent.Type.FocusOut:
            self.hide()
        return False

    def guncelle(self) -> None:
        acik = bool(self.sorgu())
        if acik and not self.isVisible():
            from .animations import belirme_animasyonu
            self.show()
            belirme_animasyonu(self, 260)
        elif not acik:
            self.hide()
