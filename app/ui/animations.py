"""Görsel animasyonlar (yalnızca arayüz; kripto ve veriyle ilgisi yoktur).

- AkanZemin: gece lacivertinden (#050E1D) mat Oxford mavisine (#002147) uzanan, üzerinde çok yavaş ve
  çok soluk ışık hareleri süzülen zemin (göz yormayan, parlamayan lüks bir derinlik). QSS animasyon desteklemediği için QPainter ile çizilir. Hareketler 35-60 sn'lik
  periyotlarla çok yavaştır (göz yormaz); bileşen görünmezken zamanlayıcı durur (boşuna işlemci harcamaz).
- ParlamaEfekti: düğmenin üzerine gelince etrafında yumuşakça beliren şampanya altını ışıltı; ayrılınca söner,
  basılınca hafifçe kısılır. Geçişler OutCubic eğrisiyle ~0,3 sn sürer.
- belirme_animasyonu: ekran açılırken / seçim değişince içeriğin saydamlıktan yumuşakça belirmesi.
"""
import math

from PyQt6.QtCore import QEasingCurve, QEvent, QObject, QPointF, QRectF, QTimer, QVariantAnimation
from PyQt6.QtGui import QColor, QImage, QLinearGradient, QPainter, QRadialGradient
from PyQt6.QtWidgets import QGraphicsDropShadowEffect, QGraphicsOpacityEffect, QWidget

KARE_ARALIGI_MS = 66          # ~15 kare/sn: hareler çok yumuşak ve yavaş olduğu için akıcı görünür, işlemciye hafif
ZEMIN_OLCEK = 4               # zemin 1/4 çözünürlükte çizilip yumuşakça büyütülür (degrade olduğu için fark edilmez)

# Mat lüks palet: gece laciverti -> Oxford mavisi -> gece laciverti
ZEMIN_RENKLERI = ("#050E1D", "#011A38", "#002147", "#040C1A")
# Süzülen ışık hareleri: (renk, saydamlık, yarıçap oranı, x periyodu sn, y periyodu sn, faz)
HARELER = (
    ("#0B3A70", 70, 0.62, 47.0, 59.0, 0.0),     # açık Oxford
    ("#94A3B8", 14, 0.46, 61.0, 41.0, 2.1),     # gümüş-mavi pus
    ("#D4AF37", 7, 0.40, 53.0, 67.0, 4.2),      # çok soluk şampanya ışığı
)
# Açık tema paleti (ana ekranda kullanıcı açık temayı seçerse): sisli açık mavi, aynı yavaş hareler
ACIK_ZEMIN_RENKLERI = ("#F4F7FC", "#E6EEF8", "#DCE6F4", "#EEF3FA")
ACIK_HARELER = (
    ("#FFFFFF", 120, 0.60, 47.0, 59.0, 0.0),
    ("#94A3B8", 18, 0.46, 61.0, 41.0, 2.1),
    ("#D4AF37", 10, 0.40, 53.0, 67.0, 4.2),
)


class AkanZemin(QWidget):
    """Arka planı yavaşça akan lüks mavi degrade olan bileşen. Ekranlar bundan türeyebilir."""

    def __init__(self, ust=None) -> None:
        super().__init__(ust)
        self.faz = 0.0                                   # saniye cinsinden animasyon zamanı
        self.zemin_renkleri, self.hareler, self.karartma = ZEMIN_RENKLERI, HARELER, 120
        self._onbellek: tuple | None = None              # (faz, boyut, resim): alt bileşen boyamalarında yeniden çizilmez
        self.zamanlayici = QTimer(self)
        self.zamanlayici.setInterval(KARE_ARALIGI_MS)
        self.zamanlayici.timeout.connect(self.ilerle)

    def zemin_paleti(self, acik: bool) -> None:
        """Koyu (Oxford mavisi) ya da açık tema paletine geçer."""
        self.zemin_renkleri, self.hareler, self.karartma = (
            (ACIK_ZEMIN_RENKLERI, ACIK_HARELER, 40) if acik else (ZEMIN_RENKLERI, HARELER, 120))
        self._onbellek = None
        self.update()

    def ilerle(self) -> None:
        self.faz += KARE_ARALIGI_MS / 1000
        self.update()

    def showEvent(self, olay) -> None:
        self.zamanlayici.start()
        super().showEvent(olay)

    def hideEvent(self, olay) -> None:
        self.zamanlayici.stop()
        super().hideEvent(olay)

    def paintEvent(self, olay) -> None:
        # Yanıp sönen imleç, nabız noktası, çark gibi küçük alanlar da bu boyamayı tetikler; zemin yalnızca
        # zaman ilerlediğinde ya da boyut değiştiğinde yeniden hesaplanır, aksi hâlde önbellekten kesilir.
        anahtar = (self.faz, self.width(), self.height())
        if self._onbellek is None or self._onbellek[0] != anahtar:
            w, h = max(1, self.width() // ZEMIN_OLCEK), max(1, self.height() // ZEMIN_OLCEK)
            resim = QImage(w, h, QImage.Format.Format_RGB32)
            self._zemini_ciz(QPainter(resim), w, h)
            self._onbellek = (anahtar, resim)
        resim = self._onbellek[1]
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        p.drawImage(QRectF(self.rect()), resim)
        p.end()

    def _zemini_ciz(self, p: QPainter, w: int, h: int) -> None:
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        t = self.faz

        # 1) Taban: köşegen degrade; açısı 90 sn'lik periyotla hafifçe salınır.
        aci = math.radians(35 + 12 * math.sin(2 * math.pi * t / 90))
        cx, cy, r = w / 2, h / 2, math.hypot(w, h) / 2
        dx, dy = math.cos(aci) * r, math.sin(aci) * r
        taban = QLinearGradient(QPointF(cx - dx, cy - dy), QPointF(cx + dx, cy + dy))
        for i, renk in enumerate(self.zemin_renkleri):
            taban.setColorAt(i / (len(self.zemin_renkleri) - 1), QColor(renk))
        p.fillRect(0, 0, w, h, taban)

        # 2) Süzülen ışık hareleri (Lissajous yörüngeleri: tekrar etmeyen, doğal bir akış).
        p.setPen(QColor(0, 0, 0, 0))
        for renk, alfa, oran, px, py, faz in self.hareler:
            x = w * (0.5 + 0.38 * math.sin(2 * math.pi * t / px + faz))
            y = h * (0.5 + 0.34 * math.cos(2 * math.pi * t / py + faz * 0.7))
            yaricap = max(w, h) * oran
            hale = QRadialGradient(QPointF(x, y), yaricap)
            ic, dis = QColor(renk), QColor(renk)
            ic.setAlpha(alfa); dis.setAlpha(0)
            hale.setColorAt(0.0, ic); hale.setColorAt(1.0, dis)
            p.setBrush(hale)
            p.drawEllipse(QPointF(x, y), yaricap, yaricap)

        # 3) Kenar karartması (vignette): odak ortada kalsın, köşeler derinleşsin.
        kenar = QRadialGradient(QPointF(cx, cy), r)
        kenar.setColorAt(0.55, QColor(0, 0, 0, 0))
        kenar.setColorAt(1.0, QColor(0, 0, 0, self.karartma))
        p.fillRect(0, 0, w, h, kenar)
        p.end()


class ParlamaEfekti(QObject):
    """Düğmeye yumuşak hover/basma ışıltısı ekler. `dugme.parlama` olarak erişilebilir."""

    def __init__(self, dugme: QWidget, renk: str = "#D4AF37", azami_bulaniklik: float = 30,
                 azami_alfa: int = 110, sure_ms: int = 300) -> None:
        super().__init__(dugme)
        self._dugme = dugme
        self._renk = QColor(renk)
        self._azami_bulaniklik = azami_bulaniklik
        self._azami_alfa = azami_alfa
        self._sure = sure_ms
        self._uzerinde = False
        self.seviye = 0.0
        self.efekt = QGraphicsDropShadowEffect(dugme)
        dugme.setGraphicsEffect(self.efekt)
        self.animasyon = QVariantAnimation(self)
        self.animasyon.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.animasyon.valueChanged.connect(self._uygula)
        self._uygula(0.0)
        dugme.installEventFilter(self)
        dugme.parlama = self

    def eventFilter(self, nesne, olay) -> bool:
        tur = olay.type()
        if tur == QEvent.Type.Enter:
            self._uzerinde = True
            if self._dugme.isEnabled():
                self._git(1.0)
        elif tur == QEvent.Type.Leave:
            self._uzerinde = False
            self._git(0.0)
        elif tur == QEvent.Type.MouseButtonPress and self._dugme.isEnabled():
            self._git(0.55, 120)                      # basınca hafifçe kısılır: "dokunma" hissi
        elif tur == QEvent.Type.MouseButtonRelease:
            self._git(1.0 if self._uzerinde and self._dugme.isEnabled() else 0.0, 220)
        elif tur == QEvent.Type.EnabledChange and not self._dugme.isEnabled():
            self._git(0.0, 150)
        return False

    def _git(self, hedef: float, sure: int | None = None) -> None:
        self.animasyon.stop()
        if abs(hedef - self.seviye) < 1e-6:
            return
        self.animasyon.setStartValue(self.seviye)
        self.animasyon.setEndValue(hedef)
        self.animasyon.setDuration(sure or self._sure)
        self.animasyon.start()

    def _uygula(self, k) -> None:
        self.seviye = float(k)
        renk = QColor(self._renk)
        renk.setAlpha(int(round(self._azami_alfa * self.seviye)))
        self.efekt.setColor(renk)
        self.efekt.setBlurRadius(6 + (self._azami_bulaniklik - 6) * self.seviye)
        self.efekt.setOffset(0, 2 + 4 * self.seviye)
        # Sönükken efekt tamamen kapatılır: aksi hâlde akan zeminin her karesinde boşuna yeniden çizilir.
        self.efekt.setEnabled(self.seviye > 0.001)


def belirme_animasyonu(w: QWidget, sure_ms: int = 650, baslangic: float = 0.0) -> None:
    """İçeriği saydamlıktan tam görünüre yumuşakça getirir; bitince efekt kaldırılır (performans).
    Art arda çağrılırsa (ör. çark hızla dönerken) önceki animasyon durdurulur ve aynı efekt yeniden kullanılır;
    böylece silinmiş bir efekte erişilmez."""
    anim = getattr(w, "_belirme", None)
    if anim is None:
        anim = QVariantAnimation(w)
        anim.setEndValue(1.0)
        anim.setEasingCurve(QEasingCurve.Type.OutCubic)

        def uygula(v) -> None:
            efekt = w.graphicsEffect()
            if isinstance(efekt, QGraphicsOpacityEffect):
                efekt.setOpacity(float(v))

        anim.valueChanged.connect(uygula)
        anim.finished.connect(lambda: w.setGraphicsEffect(None))
        w._belirme = anim
    anim.stop()
    if not isinstance(w.graphicsEffect(), QGraphicsOpacityEffect):
        w.setGraphicsEffect(QGraphicsOpacityEffect(w))
    w.graphicsEffect().setOpacity(baslangic)
    anim.setStartValue(baslangic)
    anim.setDuration(sure_ms)
    anim.start()
