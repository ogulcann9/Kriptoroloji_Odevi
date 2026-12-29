"""Giriş ekranındaki kalan hak sayacı ve kilit geri sayımı (yalnızca görünüm; kilidi servis uygular).

- Hak tamken (3 / 3) sayaç görünmez; ilk hatalı girişte 3. bölmenin eksilme animasyonuyla belirir.
- Normal durumda: "Kalan giriş hakkı: 2 / 3" yazısı ve 3 bölmeli bar. Her hatalı girişte bar QPropertyAnimation
  ile akıcı biçimde eksilir; bölmeler daralırken renk şampanya altınından ambere, sonra mercan kırmızısına kayar.
- Kilitliyken (3. hatadan sonra): büyük, canlı akan geri sayım (10:00 → 09:59 …) ve saniye saniye ilerleyen
  kilit çubuğu. Süre bitince `kilit_bitti` sinyali verilir; ekran durumu servisten yeniden sorar.
Süre `time.monotonic()` ile tutulur: sistem saati değiştirilse bile geri sayım atlamaz (kilidin kendisi zaten
veritabanındaki bitiş zamanına göre serviste denetlenir).
"""
import math
import time

from PyQt6.QtCore import QEasingCurve, QPropertyAnimation, QRectF, Qt, QTimer, pyqtProperty, pyqtSignal
from PyQt6.QtGui import QColor, QPainter, QPainterPath
from PyQt6.QtWidgets import QHBoxLayout, QLabel, QVBoxLayout, QWidget

from .animations import belirme_animasyonu
from .theme import ALTIN

AZAMI_HAK = 3
KILIT_SURESI_SN = 600
AMBER, MERCAN = QColor("#E8A33D"), QColor("#E5675A")
OXFORD = QColor("#002147")


def _karistir(a: QColor, b: QColor, t: float) -> QColor:
    t = max(0.0, min(1.0, t))
    return QColor(round(a.red() + (b.red() - a.red()) * t), round(a.green() + (b.green() - a.green()) * t),
                  round(a.blue() + (b.blue() - a.blue()) * t))


def hak_rengi(doluluk: float) -> QColor:
    """3 → altın, 2 → amber, 1 ve altı → mercan; aradaki değerlerde yumuşak geçiş."""
    if doluluk >= 2.0:
        return _karistir(AMBER, QColor(ALTIN), doluluk - 2.0)
    return _karistir(MERCAN, AMBER, doluluk - 1.0)


def sure_metni(saniye: int) -> str:
    return f"{saniye // 60:02d}:{saniye % 60:02d}"


class _Bar(QWidget):
    """Sayacın çizim alanı: normalde 3 bölme, kilitliyken tek parça ilerleme çubuğu."""

    def __init__(self, sayac: "HakSayaci") -> None:
        super().__init__()
        self._s = sayac
        self.setFixedHeight(10)

    def paintEvent(self, olay) -> None:
        s = self._s
        p = QPainter(self); p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        g, y = self.width(), 2.0
        if s.kilitli:
            zemin = QRectF(0, y, g, 6)
            p.setBrush(QColor(229, 103, 90, 55)); p.drawRoundedRect(zemin, 3, 3)
            dolu = QRectF(0, y, g * s.kilit_ilerleme, 6)
            p.setBrush(QColor(ALTIN)); p.drawRoundedRect(dolu, 3, 3)
            p.end()
            return
        bosluk = 6.0
        bolme = (g - bosluk * (AZAMI_HAK - 1)) / AZAMI_HAK
        renk = hak_rengi(s.doluluk)
        for i in range(AZAMI_HAK):
            x = i * (bolme + bosluk)
            p.setBrush(QColor(255, 255, 255, 22)); p.drawRoundedRect(QRectF(x, y, bolme, 6), 3, 3)
            oran = max(0.0, min(1.0, s.doluluk - i))
            if oran > 0:
                yuk = 4 + 2 * oran                                      # eksilen bölme hem daralır hem incelir
                yol = QPainterPath()
                yol.addRoundedRect(QRectF(x, y + (6 - yuk) / 2, bolme * oran, yuk), yuk / 2, yuk / 2)
                p.fillPath(yol, renk)
        p.end()


class HakSayaci(QWidget):
    kilit_bitti = pyqtSignal()

    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("hakSayaci")
        self.kalan = AZAMI_HAK
        self.kilitli = False
        self._doluluk = float(AZAMI_HAK)
        self._kilit_ilerleme = 0.0
        self._bitis = 0.0
        v = QVBoxLayout(self); v.setContentsMargins(8, 4, 8, 2); v.setSpacing(4)
        ust = QHBoxLayout(); ust.setSpacing(8)
        self.metin = QLabel(); self.metin.setObjectName("hakMetni")
        ust.addWidget(self.metin, 1)
        v.addLayout(ust)
        self.saat = QLabel("10:00"); self.saat.setObjectName("kilitSaati")
        self.saat.setAlignment(Qt.AlignmentFlag.AlignCenter); self.saat.hide()
        v.addWidget(self.saat)
        self.bar = _Bar(self); v.addWidget(self.bar)

        self.animasyon = QPropertyAnimation(self, b"doluluk", self)
        self.animasyon.setDuration(560); self.animasyon.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.kilit_animasyonu = QPropertyAnimation(self, b"kilit_ilerleme", self)
        self.kilit_animasyonu.setDuration(1000)                     # saniyeler arasında kesintisiz akış
        self.geri_sayim = QTimer(self); self.geri_sayim.setInterval(1000)
        self.geri_sayim.timeout.connect(self._tik)
        self._metni_yaz()
        self.hide()                                                  # hak tamken yer kaplamaz

    # --- canlandırılan özellikler ---

    def _doluluk_al(self) -> float:
        return self._doluluk

    def _doluluk_ver(self, deger: float) -> None:
        self._doluluk = float(deger)
        self._renk_uygula()
        self.bar.update()

    doluluk = pyqtProperty(float, _doluluk_al, _doluluk_ver)

    def _ilerleme_al(self) -> float:
        return self._kilit_ilerleme

    def _ilerleme_ver(self, deger: float) -> None:
        self._kilit_ilerleme = float(deger)
        self.bar.update()

    kilit_ilerleme = pyqtProperty(float, _ilerleme_al, _ilerleme_ver)

    # --- durum ---

    def durum_ayarla(self, kalan: int, kilit_sn: int = 0) -> None:
        if kilit_sn > 0:
            self.kalan, self.kilitli = 0, True
            self._bitis = time.monotonic() + kilit_sn
            self.animasyon.stop()
            self._doluluk = 0.0
            self._ilerleme_ver(1 - kilit_sn / KILIT_SURESI_SN)
            self.saat.show()
            self.geri_sayim.start()
            self._metni_yaz()
            self._gorunurluk(True)
            return
        onceki_kilitli = self.kilitli
        self.kilitli = False
        self.geri_sayim.stop(); self.kilit_animasyonu.stop(); self.saat.hide()
        self.kalan = max(0, min(AZAMI_HAK, kalan))
        hedef = float(self.kalan)
        if self.kalan >= AZAMI_HAK:                               # hak tam: sayaç gizlenir, bar dolu bekler
            self.animasyon.stop()
            self._doluluk_ver(hedef)
            self._metni_yaz()
            self._gorunurluk(False)
            return
        if not self.isVisible() and not onceki_kilitli:
            self._doluluk_ver(float(AZAMI_HAK))                   # belirirken dolu bardan eksilerek başlar
        if onceki_kilitli:
            self._doluluk_ver(hedef)
        elif hedef != self._doluluk:
            self.animasyon.stop()
            self.animasyon.setStartValue(self._doluluk); self.animasyon.setEndValue(hedef)
            self.animasyon.start()
        self._metni_yaz()
        self._gorunurluk(True)

    def _gorunurluk(self, gorunur: bool) -> None:
        if gorunur and self.isHidden():
            self.show()
            belirme_animasyonu(self, 320, 0.0)                    # yumuşakça belirir
        elif not gorunur:
            self.hide()

    def kalan_saniye(self) -> int:
        return max(0, math.ceil(self._bitis - time.monotonic() - 1e-6)) if self.kilitli else 0

    def _tik(self) -> None:
        kalan = self.kalan_saniye()
        if kalan <= 0:
            self.geri_sayim.stop()
            self._ilerleme_ver(1.0)
            self.kilit_bitti.emit()
            return
        self.kilit_animasyonu.stop()
        self.kilit_animasyonu.setStartValue(self._kilit_ilerleme)
        self.kilit_animasyonu.setEndValue(1 - max(0, kalan - 1) / KILIT_SURESI_SN)
        self.kilit_animasyonu.start()
        self._metni_yaz()

    def _metni_yaz(self) -> None:
        if self.kilitli:
            kalan = self.kalan_saniye()
            self.saat.setText(sure_metni(kalan))
            self.metin.setText(f"🔒 Hesap kilitlendi · kalan süre {sure_metni(kalan)}")
            self.metin.setProperty("durum", "kilit")
        else:
            self.metin.setText(f"Kalan giriş hakkı: {self.kalan} / {AZAMI_HAK}")
            self.metin.setProperty("durum", "normal")
        self._renk_uygula()

    def _renk_uygula(self) -> None:
        renk = QColor(ALTIN) if self.kilitli else hak_rengi(self._doluluk)
        self.metin.setStyleSheet(f"color: {renk.name()};")
