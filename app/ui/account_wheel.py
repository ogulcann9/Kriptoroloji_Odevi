"""Hatırlanan hesaplar şeridi (giriş kartının en üstündeki yatay mini çark).

Avatarlar yatay bir şeritte dizilir: seçili hesap ortada büyük ve altın halkalı, sağında/solunda diğer hesaplar
ve "+ Başka hesapla" küçülüp solarak sıralanır. Şerit fareyle yatay sürüklenir (bırakınca atalet), tekerlekle
ya da ok tuşlarıyla adım adım döner; avatara tıklanınca o hesaba kayar. Seçili avatarın üzerine gelince
köşesinde × belirir ve hesap bu cihazın listesinden kaldırılabilir. Hareket hafif sönümlü bir yayla (spring)
hesaplanır: hızlı ama sıçramasız, göz yormayan bir yerleşme.

Seçim hareket bitmeden, hedef belli olduğu anda bildirilir (`secildi`); kayma yalnızca görseldir.
Bu bileşen yalnızca ad ve görünen adı bilir; parola ve anahtarlarla hiçbir ilgisi yoktur.
"""
import math
import time

from PyQt6.QtCore import QPoint, QPointF, QRectF, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QColor, QFont, QLinearGradient, QPainter, QPen
from PyQt6.QtWidgets import QSizePolicy, QWidget

from .theme import ALTIN, GUMUS, YAZI_TIPLERI, avatar_renkleri, bas_harfler

BASKA_HESAPLA = "Başka hesapla"


def _renk(hex_: str, alfa: float) -> QColor:
    c = QColor(hex_); c.setAlphaF(max(0.0, min(1.0, alfa)))
    return c


class HesapCarki(QWidget):
    secildi = pyqtSignal(object)            # kullanıcı adı ya da None ("Başka hesapla")
    onaylandi = pyqtSignal()                # seçili avatara yeniden tıklandı / Enter: parolaya geç
    kaldirma_istendi = pyqtSignal(str)

    ADIM = 74                               # komşu avatarlar arası yatay mesafe (piksel)
    BUYUK, KUCUK = 66, 30                   # ortadaki ve en uzaktaki avatar çapı
    YAY = 110.0
    SONUM = 2 * math.sqrt(110.0) * 0.9
    AZAMI_HIZ = 14.0                        # avatar/sn

    def __init__(self, ust=None) -> None:
        super().__init__(ust)
        self.zamanlayici = QTimer(self); self.zamanlayici.setInterval(16)      # ~60 kare/sn, yalnızca hareketteyken
        self.zamanlayici.timeout.connect(self._tik)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setFixedHeight(104)
        self.setMinimumWidth(300)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.ogeler: list[tuple[str | None, str]] = []
        self.secili_indeks = 0
        self.konum = 0.0                    # görsel konum (avatar indeksi, ondalıklı)
        self.hiz = 0.0
        self.hedef = 0.0
        self.vurgu: list[float] = []        # avatar başına üzerine gelme düzeyi (0..1), yumuşakça değişir
        self._uzerindeki: int | None = None
        self._carpi_uzerinde = False
        self._surukleme: dict | None = None
        self._tekerlek = 0
        self._son = time.perf_counter()

    # ------------------------------------------------------------------ veri ve seçim

    def ogeleri_ayarla(self, hesaplar: list[tuple[str, str]], secilecek: str | None = None) -> None:
        self.ogeler = list(hesaplar) + [(None, BASKA_HESAPLA)]
        self.vurgu = [0.0] * len(self.ogeler)
        self._uzerindeki = None
        adlar = [o[0] for o in self.ogeler]
        indeks = adlar.index(secilecek) if secilecek is not None and secilecek in adlar else 0
        self.konum = min(self.konum, len(self.ogeler) - 1)
        self.sec(indeks, zorla=True)

    def secili(self) -> str | None:
        return self.ogeler[self.secili_indeks][0] if self.ogeler else None

    def sec(self, indeks: int, zorla: bool = False) -> None:
        indeks = max(0, min(len(self.ogeler) - 1, indeks))
        degisti = indeks != self.secili_indeks or zorla
        self.secili_indeks = indeks
        self.hedef = float(indeks)
        self._baslat()
        if degisti:
            self.secildi.emit(self.secili())

    # ------------------------------------------------------------------ fizik

    def _baslat(self) -> None:
        self._son = time.perf_counter()
        if not self.zamanlayici.isActive():
            self.zamanlayici.start()

    def _tik(self) -> None:
        simdi = time.perf_counter()
        dt = min(0.05, simdi - self._son); self._son = simdi
        if not self.adim(dt):
            self.zamanlayici.stop()
        self.update()

    def adim(self, dt: float) -> bool:
        """Fiziği dt saniye ilerletir. Hâlâ hareket varsa True (zamanlayıcı sürer)."""
        hareketli = False
        if self._surukleme is None:
            ivme = self.YAY * (self.hedef - self.konum) - self.SONUM * self.hiz
            self.hiz += ivme * dt
            self.konum += self.hiz * dt
            if abs(self.hedef - self.konum) < 1e-3 and abs(self.hiz) < 1e-3:
                self.konum, self.hiz = self.hedef, 0.0
            else:
                hareketli = True
        for i in range(len(self.vurgu)):
            hedef = 1.0 if i == self._uzerindeki and self.isEnabled() else 0.0
            fark = hedef - self.vurgu[i]
            if abs(fark) < 0.004:
                self.vurgu[i] = hedef
            else:
                self.vurgu[i] += fark * min(1.0, dt * 12)
                hareketli = True
        return hareketli

    # ------------------------------------------------------------------ geometri

    def _yerlesim(self, indeks: int) -> tuple[QPointF, float, float]:
        """Avatarın merkezi, çapı ve saydamlığı."""
        d = indeks - self.konum
        mesafe = abs(d)
        x = self.width() / 2 + self.ADIM * d * (1 - 0.10 * min(mesafe, 2.5))
        yakinlik = max(0.0, 1 - mesafe * 0.55) ** 1.4
        cap = self.KUCUK + (self.BUYUK - self.KUCUK) * yakinlik
        if 0 <= indeks < len(self.vurgu):
            cap *= 1 + 0.07 * self.vurgu[indeks]
        alfa = max(0.0, 1 - mesafe * 0.30)
        kenar = min(x, self.width() - x)                 # kenarlara yaklaşınca yumuşakça kaybolur
        alfa *= max(0.0, min(1.0, (kenar - cap / 2) / 26))
        return QPointF(x, self.height() / 2), cap, alfa

    def oge_capi(self, indeks: int) -> float:
        return self._yerlesim(indeks)[1]

    def _carpi(self, merkez: QPointF, cap: float) -> tuple[QPointF, float]:
        uzak = cap / 2 * 0.74                            # avatarın sağ üst köşesi (45°)
        return QPointF(merkez.x() + uzak, merkez.y() - uzak), 10.0

    def _isabet(self, nokta: QPointF) -> tuple[int | None, bool]:
        """Tıklanan avatar ve × üzerinde olup olmadığı (öndeki önce denenir)."""
        sira = sorted(range(len(self.ogeler)), key=lambda i: abs(i - self.konum))
        for i in sira:
            merkez, cap, alfa = self._yerlesim(i)
            if alfa < 0.15:
                continue
            if i == self.secili_indeks and self.ogeler[i][0] is not None:
                cm, r = self._carpi(merkez, cap)
                if math.hypot(nokta.x() - cm.x(), nokta.y() - cm.y()) <= r + 3:
                    return i, True
            if math.hypot(nokta.x() - merkez.x(), nokta.y() - merkez.y()) <= cap / 2 + 4:
                return i, False
        return None, False

    def oge_merkezi(self, indeks: int) -> QPoint:
        return self._yerlesim(indeks)[0].toPoint()

    def kaldir_merkezi(self) -> QPoint | None:
        """Seçili hesabın × düğmesinin merkezi (avatar ortadayken; 'Başka hesapla'da yoktur)."""
        if not self.ogeler or self.secili() is None or abs(self.konum - self.secili_indeks) > 0.5:
            return None
        merkez, cap, _ = self._yerlesim(self.secili_indeks)
        return self._carpi(merkez, cap)[0].toPoint()

    # ------------------------------------------------------------------ fare ve klavye

    def mousePressEvent(self, olay) -> None:
        if olay.button() != Qt.MouseButton.LeftButton or not self.ogeler:
            return
        x = olay.position().x()
        self._surukleme = {"x0": x, "k0": self.konum, "ornekler": [(time.perf_counter(), x)], "tasindi": False}
        self.hiz = 0.0
        self.setFocus(Qt.FocusReason.MouseFocusReason)

    def mouseMoveEvent(self, olay) -> None:
        nokta = olay.position()
        if self._surukleme is not None:
            s = self._surukleme
            fark = s["x0"] - nokta.x()
            if abs(fark) > 5:
                s["tasindi"] = True
            ham = s["k0"] + fark / self.ADIM
            son = len(self.ogeler) - 1
            # Uçlarda lastik etkisi: uçtan ötesi direnerek, üçte bir oranında ilerler.
            if ham < 0:
                ham *= 0.35
            elif ham > son:
                ham = son + (ham - son) * 0.35
            self.konum = ham
            s["ornekler"] = (s["ornekler"] + [(time.perf_counter(), nokta.x())])[-6:]
            self.update()
            return
        indeks, carpi = self._isabet(nokta)
        if indeks != self._uzerindeki or carpi != self._carpi_uzerinde:
            self._uzerindeki, self._carpi_uzerinde = indeks, carpi
            self.setCursor(Qt.CursorShape.PointingHandCursor if indeks is not None else Qt.CursorShape.ArrowCursor)
            ad = self.ogeler[indeks][1] if indeks is not None else ""
            self.setToolTip("Bu hesabı bu cihazdan unut" if carpi else ad)
            self._baslat()

    def leaveEvent(self, olay) -> None:
        self._uzerindeki, self._carpi_uzerinde = None, False
        self._baslat()
        super().leaveEvent(olay)

    def mouseReleaseEvent(self, olay) -> None:
        s, self._surukleme = self._surukleme, None
        if s is None:
            return
        if not s["tasindi"]:
            self.konum = s["k0"]
            indeks, carpi = self._isabet(olay.position())
            if indeks is None:
                self._baslat()
            elif carpi:
                self.kaldirma_istendi.emit(self.ogeler[indeks][0])
            elif indeks == self.secili_indeks:
                self.onaylandi.emit()
            else:
                self.sec(indeks)
            return
        (t0, x0), (t1, x1) = s["ornekler"][0], s["ornekler"][-1]
        hiz = -((x1 - x0) / max(t1 - t0, 0.001)) / self.ADIM
        self.hiz = max(-self.AZAMI_HIZ, min(self.AZAMI_HIZ, hiz))
        self.sec(int(round(self.konum + self.hiz * 0.16)))

    def wheelEvent(self, olay) -> None:
        if not self.ogeler:
            return
        delta = olay.angleDelta()
        self._tekerlek += delta.y() if abs(delta.y()) >= abs(delta.x()) else -delta.x()
        while abs(self._tekerlek) >= 120:           # dokunmatik yüzeylerin küçük adımları birikir
            yon = 1 if self._tekerlek < 0 else -1   # aşağı / sağa kaydırma = sonraki hesap
            self._tekerlek += 120 * yon
            self.sec(self.secili_indeks + yon)
        olay.accept()

    def keyPressEvent(self, olay) -> None:
        tus = olay.key()
        if tus in (Qt.Key.Key_Right, Qt.Key.Key_Down):
            self.sec(self.secili_indeks + 1)
        elif tus in (Qt.Key.Key_Left, Qt.Key.Key_Up):
            self.sec(self.secili_indeks - 1)
        elif tus in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space):
            self.onaylandi.emit()
        elif tus == Qt.Key.Key_Delete and self.secili() is not None:
            self.kaldirma_istendi.emit(self.secili())
        else:
            super().keyPressEvent(olay)

    def changeEvent(self, olay) -> None:
        super().changeEvent(olay)
        self._baslat()

    # ------------------------------------------------------------------ çizim

    def _yazi(self, aile: str, piksel: float, agirlik=QFont.Weight.Bold) -> QFont:
        f = QFont(aile); f.setPixelSize(max(1, int(round(piksel)))); f.setWeight(agirlik)
        return f

    def paintEvent(self, olay) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        taban = 1.0 if self.isEnabled() else 0.5
        for i in sorted(range(len(self.ogeler)), key=lambda i: -abs(i - self.konum)):
            merkez, cap, alfa = self._yerlesim(i)
            if alfa > 0.02:
                p.setOpacity(alfa * taban)
                self._avatar_ciz(p, i, merkez, cap)
        p.end()

    def _avatar_ciz(self, p: QPainter, i: int, merkez: QPointF, cap: float) -> None:
        ad, gorunen = self.ogeler[i]
        on = max(0.0, 1 - abs(i - self.konum))           # ortaya yakınlık (seçili konumda 1)
        vurgu = self.vurgu[i] if i < len(self.vurgu) else 0.0
        r = cap / 2

        # Ortadaki avatara yumuşak altın hale (katmanlı daireler: gölge efektinden çok daha ucuz)
        hale = 0.6 * on + 0.3 * vurgu
        if hale > 0.02:
            p.setPen(Qt.PenStyle.NoPen)
            for katman in range(4, 0, -1):
                p.setBrush(_renk(ALTIN, 0.05 * hale * (5 - katman) / 4))
                genis = r + katman * 3.0
                p.drawEllipse(merkez, genis, genis)

        if ad is None:
            p.setBrush(_renk("#0a1a33", 0.95))
            p.setPen(QPen(_renk(GUMUS, 0.55 + 0.35 * max(on, vurgu)), 1.4, Qt.PenStyle.DashLine))
            p.drawEllipse(merkez, r, r)
            p.setPen(_renk("#E2E8F0", 0.95)); p.setFont(self._yazi(YAZI_TIPLERI()["baslik"], cap * 0.46))
            p.drawText(QRectF(merkez.x() - r, merkez.y() - r - cap * 0.03, cap, cap), Qt.AlignmentFlag.AlignCenter, "+")
        else:
            r1, r2 = avatar_renkleri(ad)
            g = QLinearGradient(merkez.x() - r, merkez.y() - r, merkez.x() + r, merkez.y() + r)
            g.setColorAt(0, QColor(r1)); g.setColorAt(1, QColor(r2))
            p.setPen(Qt.PenStyle.NoPen); p.setBrush(g)
            p.drawEllipse(merkez, r, r)
            p.setPen(QColor("#ffffff"))
            p.setFont(self._yazi(YAZI_TIPLERI()["baslik"], cap * 0.36, QFont.Weight.ExtraBold))
            p.drawText(QRectF(merkez.x() - r, merkez.y() - r, cap, cap), Qt.AlignmentFlag.AlignCenter,
                       bas_harfler(gorunen))

        # Halka: seçili = ince şampanya altını, diğerleri = üzerine gelince gümüş
        if on > 0.5:
            p.setPen(QPen(_renk(ALTIN, 0.9), 2.0)); p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawEllipse(merkez, r + 4, r + 4)
        elif vurgu > 0.02:
            p.setPen(QPen(_renk(GUMUS, 0.6 * vurgu), 1.4)); p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawEllipse(merkez, r + 3, r + 3)

        # Seçili hesabın üzerine gelince × (bu cihazdan unut)
        if ad and i == self.secili_indeks and on > 0.5 and vurgu > 0.02:
            cm, cr = self._carpi(merkez, cap)
            uzerinde = self._carpi_uzerinde and self._uzerindeki == i
            p.setOpacity(p.opacity() * vurgu)
            p.setBrush(_renk("#3b1d24", 0.95) if uzerinde else _renk("#0b1628", 0.95))
            p.setPen(QPen(_renk("#E57373" if uzerinde else "#CBD5E1", 0.9), 1.1))
            p.drawEllipse(cm, cr, cr)
            p.setPen(QPen(_renk("#E57373" if uzerinde else "#E2E8F0", 1), 1.7, cap=Qt.PenCapStyle.RoundCap))
            d = cr * 0.38
            p.drawLine(QPointF(cm.x() - d, cm.y() - d), QPointF(cm.x() + d, cm.y() + d))
            p.drawLine(QPointF(cm.x() - d, cm.y() + d), QPointF(cm.x() + d, cm.y() - d))
