"""Canlı oturum ve anahtar durumu şeridi (giriş kartındaki mikro bileşen).

Tek satırlık şerit, girişin o anki kriptografik durumunu gösterir: anahtar deposu kilitli → parola hazır →
doğrulanıyor → (hata ise) reddedildi. Tıklanınca girişte gerçekte çalışan adımlar açılır. Metinler
account_service.login ve keystore akışıyla birebir aynıdır. Şerit hiçbir kripto işlemi yapmaz; yalnızca
görünümün durumunu (parola yazıldı mı, işlem sürüyor mu, hata geldi mi) yansıtır.

Kayıt ekranı aynı şeridi kendi durum metinleri ve ayrıntısıyla kullanır; kayıt sürerken şerit altın renkli
canlı bir ilerleme çubuğuna dönüşür (servisin bildirdiği gerçek adımlar ve yüzdeler).
"""
from PyQt6.QtCore import QPointF, Qt, QTimer
from PyQt6.QtGui import QColor, QPainter
from PyQt6.QtWidgets import QFrame, QHBoxLayout, QLabel, QProgressBar, QPushButton, QVBoxLayout, QWidget

from app.common.crypto_params import PBKDF2_ITERATIONS, SALT_SIZE

TUR = f"{PBKDF2_ITERATIONS:,}".replace(",", ".")

DURUMLAR = {
    "kilitli": ("#D4AF37", 2.6, "Anahtar deposu kilitli · RSA-2048 şifreli"),
    "hazir": ("#CBD5E1", 1.8, f"Parola hazır · PBKDF2 · {TUR} tur bekliyor"),
    "dogrulaniyor": ("#E6CB73", 0.7, "PBKDF2 → HKDF → anahtarlar açılıyor…"),
    "hata": ("#E57373", 2.2, "Doğrulama reddedildi · depo kilitli kaldı"),
}

AYRINTI = "\n".join((
    f"1  Parola + {SALT_SIZE} B tuz → PBKDF2-HMAC-SHA256",
    f"   {TUR} tur → ana anahtar",
    "2  HKDF → doğrulayıcı · enc · mac alt anahtarları",
    "3  Doğrulayıcı sabit sürede karşılaştırılır",
    "4  RSA-2048 sarmalama + imza anahtarları",
    "   AES-256-CBC + HMAC-SHA256 ile çözülür",
    "5  Parola ve anahtarlar yalnızca bellekte kalır",
))


class NabizNoktasi(QWidget):
    """Durum renginde, yavaşça nefes alan nokta."""

    def __init__(self) -> None:
        super().__init__()
        self.setFixedSize(16, 16)
        self.renk = QColor("#D4AF37")
        self.periyot = 2.6
        self._faz = 0.0
        self._zaman = QTimer(self); self._zaman.setInterval(50)
        self._zaman.timeout.connect(self._ilerle)

    def showEvent(self, olay) -> None:
        self._zaman.start(); super().showEvent(olay)

    def hideEvent(self, olay) -> None:
        self._zaman.stop(); super().hideEvent(olay)

    def _ilerle(self) -> None:
        self._faz = (self._faz + 0.05 / self.periyot) % 1.0
        self.update()

    def paintEvent(self, olay) -> None:
        p = QPainter(self); p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        merkez = QPointF(8, 8)
        hale = QColor(self.renk); hale.setAlphaF(0.45 * (1 - self._faz))
        p.setBrush(hale); p.drawEllipse(merkez, 3 + 5 * self._faz, 3 + 5 * self._faz)
        p.setBrush(self.renk); p.drawEllipse(merkez, 3.2, 3.2)
        p.end()


class AnahtarDurumSeridi(QFrame):
    def __init__(self, durumlar: dict = DURUMLAR, ayrinti: str = AYRINTI, baslangic: str = "kilitli",
                 ipucu_basligi: str = "Girişte yerelde çalışan kripto adımları:") -> None:
        super().__init__()
        self._durumlar = durumlar
        self.setObjectName("anahtarSeridi")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        v = QVBoxLayout(self); v.setContentsMargins(8, 5, 8, 5); v.setSpacing(4)
        satir = QHBoxLayout(); satir.setSpacing(6)
        self.nokta = NabizNoktasi(); satir.addWidget(self.nokta)
        self.ozet = QLabel(); self.ozet.setObjectName("seritOzet")
        self.ozet.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        satir.addWidget(self.ozet, 1)
        self.dugme = QPushButton("ayrıntı ▾"); self.dugme.setObjectName("seritDugme")
        self.dugme.setCursor(Qt.CursorShape.PointingHandCursor)
        self.dugme.setToolTip(ipucu_basligi + "\n\n" + ayrinti)
        satir.addWidget(self.dugme)
        self.yuzde = QLabel(); self.yuzde.setObjectName("seritYuzde"); self.yuzde.hide()
        satir.addWidget(self.yuzde)
        v.addLayout(satir)
        # İlerleme modu (kayıt): ince altın çubuk, yalnızca işlem sürerken görünür
        self.ilerleme = QProgressBar(); self.ilerleme.setObjectName("seritCubuk")
        self.ilerleme.setRange(0, 100); self.ilerleme.setTextVisible(False); self.ilerleme.hide()
        v.addWidget(self.ilerleme)
        self.ayrinti = QLabel(ayrinti); self.ayrinti.setObjectName("seritAyrinti")
        self.ayrinti.hide()
        v.addWidget(self.ayrinti)
        self.dugme.clicked.connect(self.ac_kapa)
        self.durum = ""
        self.durum_ayarla(baslangic)

    def durum_ayarla(self, durum: str) -> None:
        if durum == self.durum:
            return
        self.durum = durum
        renk, periyot, metin = self._durumlar[durum]
        self.nokta.renk = QColor(renk); self.nokta.periyot = periyot; self.nokta.update()
        self.ozet.setText(metin)

    def ilerleme_goster(self, durum: str, metin: str, yuzde: int, tam_metin: str = "") -> None:
        """Şeridi canlı ilerleme çubuğuna dönüştürür (ayrıntı kapanır, yüzde ve çubuk görünür)."""
        self.durum_ayarla(durum)
        self.ozet.setText(metin)
        self.setToolTip(tam_metin or metin)
        self.yuzde.setText(f"%{yuzde}"); self.yuzde.show()
        if not self.ilerleme.isVisibleTo(self):
            from .animations import belirme_animasyonu
            self.ilerleme.show()
            belirme_animasyonu(self.ilerleme, 300)
        self.ilerleme.setValue(yuzde)
        self.dugme.hide(); self.ayrinti.hide()

    def ilerlemeyi_gizle(self, durum: str) -> None:
        self.ilerleme.hide(); self.ilerleme.setValue(0)
        self.yuzde.hide(); self.yuzde.clear()
        self.setToolTip("")
        self.dugme.show(); self.dugme.setText("ayrıntı ▾")
        self.durum = ""                              # metin ilerleme yazısında kalmasın: yeniden kur
        self.durum_ayarla(durum)

    def ac_kapa(self) -> None:
        acik = not self.ayrinti.isVisibleTo(self)
        self.ayrinti.setVisible(acik)
        self.dugme.setText("gizle ▴" if acik else "ayrıntı ▾")
        if acik:
            from .animations import belirme_animasyonu
            belirme_animasyonu(self.ayrinti, 320)

    def mouseReleaseEvent(self, olay) -> None:      # şeridin herhangi bir yerine tıklamak da açar/kapatır
        if olay.button() == Qt.MouseButton.LeftButton and self.dugme.isVisibleTo(self):
            self.ac_kapa()
        super().mouseReleaseEvent(olay)
