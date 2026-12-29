"""Ana ekranın zaman omurgası, mesaj kapsülü ve paket kartı (yalnızca görünüm; şifreleme yapmaz).

- ZamanOmurgasi: mesaj alanının ortasından geçen dikey altın çizgi. Her ileti çizgiye bir düğümle bağlanır;
  kendi iletileriniz çizginin sağında, karşı tarafınkiler solunda durur, saat çizginin öbür yanında yazar.
  İletiler yukarıdan aşağı kronolojik akar (en yenisi en altta, yazma kapsülünün hemen üstünde).
- MesajKapsulu: sohbet çerçevesinin altında ortalanmış, yüzen oval yazma kapsülü (① | mesaj | sayaç | Gönder).
- TekGorunumDugmesi: kapsülün solundaki aç/kapa düğmesi; daire ve ortasındaki "1" QPainter ile vektörel çizilir
  (yazı tipindeki ① karakteri küçük boyutta yamuk ve pikselli göründüğü için kullanılmaz).
  Tek görünümlük kip açıkken kapsülün içinde ince ikinci bir altın çizgi durur.
  Odakta şampanya altını hale ve hafif "yaklaşma" (kenar boşluğu daralır, kapsül büyür); gönderimde altın nabız.
- PaketKarti: tıklanan iletinin veritabanındaki şifreli alanları (IV, şifreli metin, HMAC-SHA256, RSA-PSS imza).
  Alanlar denetleyiciden hazır hex olarak gelir; kart yalnızca gösterir.
QSS animasyon desteklemediği için çizimler QPainter, geçişler QVariantAnimation (OutCubic) ile yapılır.
"""
from PyQt6.QtCore import QEasingCurve, QEvent, QPointF, QRectF, Qt, QVariantAnimation, pyqtSignal
from PyQt6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen
from PyQt6.QtWidgets import QAbstractButton, QFrame, QHBoxLayout, QPushButton, QSizePolicy, QVBoxLayout, QWidget

from app.controllers.chat_controller import (
    DURUM_BUTUNLUK_HATASI, DURUM_IMHA, DURUM_MUHURLU, DURUM_OK, DURUM_TEK_GONDERILDI,
)

from .theme import ALTIN
from .widgets import durum_ver, etiket

ORTA_BOSLUK = 76              # omurganın iki yanındaki boşluk (düğüm + bağlantı çizgisi)
BALON_AZAMI = 440


def _saat(zaman) -> str:
    try:
        return zaman.astimezone().strftime("%H:%M")
    except (AttributeError, ValueError):
        return ""


def _satirla(h: str, genislik: int = 32) -> str:
    return "\n".join(h[i:i + genislik] for i in range(0, len(h), genislik))


# ------------------------------------------------------------------ zaman omurgası

class Balon(QFrame):
    """Tıklanabilen ileti balonu: tıklayınca o iletinin şifreli paketi kartta açılır."""

    tiklandi = pyqtSignal(object)

    def __init__(self, mesaj, ad: str) -> None:
        super().__init__()
        self.mesaj = mesaj
        self.setObjectName(ad)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip("Tıklayın: bu iletinin veritabanındaki şifreli paketi sağda açılır")
        self.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Preferred)
        self.setMaximumWidth(BALON_AZAMI)

    def mouseReleaseEvent(self, olay) -> None:
        if olay.button() == Qt.MouseButton.LeftButton:
            self.tiklandi.emit(self.mesaj)
        super().mouseReleaseEvent(olay)


class OmurgaSatiri(QWidget):
    """Omurgadaki bir ileti: balon bir yanda, saat öbür yanda; ortada düğüm (ZamanOmurgasi çizer)."""

    def __init__(self, mesaj, balon: Balon, kendi: bool) -> None:
        super().__init__()
        self.mesaj, self.balon, self.kendi = mesaj, balon, kendi
        h = QHBoxLayout(self); h.setContentsMargins(0, 0, 0, 0); h.setSpacing(ORTA_BOSLUK)
        sol, sag = QHBoxLayout(), QHBoxLayout()
        sol.setContentsMargins(0, 0, 0, 0); sag.setContentsMargins(0, 0, 0, 0)
        self.saat = etiket(_saat(mesaj.created_at), "omurgaSaat")
        if kendi:
            sol.addStretch(1); sol.addWidget(self.saat)
            sag.addWidget(balon); sag.addStretch(1)
        else:
            sol.addStretch(1); sol.addWidget(balon)
            sag.addWidget(self.saat); sag.addStretch(1)
        h.addLayout(sol, 1); h.addLayout(sag, 1)

    def dugum_y(self) -> float:
        return self.balon.geometry().center().y()


class ZamanOmurgasi(QWidget):
    """Mesaj alanı: ortadan dikey altın omurga geçer, satırların düğümleri çizgi üzerine çizilir."""

    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("mesajAlani")
        self.yerlesim = QVBoxLayout(self)
        # Yatay kenar boşluğu yok: satırın ortası omurganın tam üstüne düşer.
        self.yerlesim.setContentsMargins(0, 18, 0, 18); self.yerlesim.setSpacing(18)
        self.secili_id = None
        self.acik_tema = False

    def genislikleri_ayarla(self) -> None:
        """Balon, omurganın kendi yanındaki yarıyı aşmasın (dar pencerede de çizginin öbür yanına taşmaz)."""
        yari = max(160, (self.width() - ORTA_BOSLUK) // 2 - 8)
        azami = min(BALON_AZAMI, yari)
        for s in self.satirlar():
            s.balon.setMaximumWidth(azami)
            metin = getattr(s.balon, "metin_etiketi", None)
            if metin is not None:
                metin.ensurePolished()                   # QSS yazı boyutu uygulanmadan ölçülürse balon gereksiz kırılır
                metin.setMinimumWidth(min(metin.fontMetrics().horizontalAdvance(metin.text()) + 8, azami - 30))

    def resizeEvent(self, olay) -> None:
        super().resizeEvent(olay)
        self.genislikleri_ayarla()

    def satirlar(self) -> list[OmurgaSatiri]:
        sonuc = []
        for i in range(self.yerlesim.count()):
            w = self.yerlesim.itemAt(i).widget()
            if isinstance(w, OmurgaSatiri):
                sonuc.append(w)
        return sonuc

    def paintEvent(self, olay) -> None:
        satirlar = self.satirlar()
        if not satirlar:
            return
        p = QPainter(self); p.setRenderHint(QPainter.RenderHint.Antialiasing)
        x = self.width() / 2
        ust = satirlar[0].geometry().top() + satirlar[0].dugum_y() - 30
        alt = satirlar[-1].geometry().top() + satirlar[-1].dugum_y() + 30
        from PyQt6.QtGui import QLinearGradient
        g = QLinearGradient(x, ust, x, alt)
        g.setColorAt(0, QColor(212, 175, 55, 0)); g.setColorAt(0.12, QColor(212, 175, 55, 150))
        g.setColorAt(0.88, QColor(212, 175, 55, 150)); g.setColorAt(1, QColor(212, 175, 55, 0))
        p.setPen(QPen(g, 2)); p.drawLine(QPointF(x, ust), QPointF(x, alt))
        bos = QColor("#F4F7FC" if self.acik_tema else "#050E1D")
        for s in satirlar:
            y = s.geometry().top() + s.dugum_y()
            balon = s.balon.geometry().translated(s.geometry().topLeft())
            ucu = balon.left() if s.kendi else balon.right()
            p.setPen(QPen(QColor(212, 175, 55, 110), 1.2))
            p.drawLine(QPointF(x + (7 if s.kendi else -7), y), QPointF(ucu, y))
            secili = s.mesaj.id == self.secili_id
            if secili:
                p.setPen(Qt.PenStyle.NoPen)
                for k in range(4, 0, -1):
                    c = QColor(ALTIN); c.setAlpha(16 * (5 - k)); p.setBrush(c)
                    p.drawEllipse(QPointF(x, y), 6 + k * 3, 6 + k * 3)
            p.setPen(QPen(QColor(ALTIN), 1.6)); p.setBrush(QColor(ALTIN) if secili else bos)
            p.drawEllipse(QPointF(x, y), 6 if secili else 4.5, 6 if secili else 4.5)
        p.end()


# ------------------------------------------------------------------ tek görünümlük düğmesi

GUMUS_MAVI = QColor("#9FB3C8")
GECE_MAVISI = QColor("#0B1B33")


class TekGorunumDugmesi(QAbstractButton):
    """Vektörel ① düğmesi. Pasif: ince gümüş-mavi halka ve rakam. Aktif: şampanya altını dolu daire, hale ve
    koyu lacivert "1". Rakam yazı tipi metni olarak değil yol (QPainterPath) olarak çizilir: sınır kutusunun
    merkezi dairenin merkezine oturtulur, böylece her boyutta tam ortalı ve keskin görünür."""

    CAP = 36
    YARICAP = 12.5

    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("tekDugme")
        self.setCheckable(True)
        self.setFixedSize(self.CAP, self.CAP)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self._ustunde = False

    def enterEvent(self, olay) -> None:
        self._ustunde = True; self.update(); super().enterEvent(olay)

    def leaveEvent(self, olay) -> None:
        self._ustunde = False; self.update(); super().leaveEvent(olay)

    def _rakam_yolu(self, merkez: QPointF) -> QPainterPath:
        yazi = QFont("Bahnschrift"); yazi.setPixelSize(15); yazi.setWeight(QFont.Weight.Bold)
        yol = QPainterPath(); yol.addText(0, 0, yazi, "1")
        return yol.translated(merkez - yol.boundingRect().center())

    def paintEvent(self, olay) -> None:
        p = QPainter(self); p.setRenderHint(QPainter.RenderHint.Antialiasing)
        merkez = QPointF(self.width() / 2, self.height() / 2)
        r = self.YARICAP
        etkin = self.isEnabled()
        if self.isChecked():
            p.setPen(Qt.PenStyle.NoPen)
            for i in range(4, 0, -1):                                   # yumuşak altın hale
                c = QColor(ALTIN); c.setAlpha(18 * (5 - i)); p.setBrush(c)
                p.drawEllipse(merkez, r + i * 1.2, r + i * 1.2)
            p.setBrush(QColor(ALTIN)); p.setPen(QPen(QColor("#E6CB73"), 1.0))
            p.drawEllipse(merkez, r, r)
            p.fillPath(self._rakam_yolu(merkez), GECE_MAVISI)
        else:
            renk = QColor(GUMUS_MAVI)
            if not etkin:
                renk.setAlpha(90)
            elif self._ustunde:
                renk = QColor("#C9D6E6")
            p.setPen(QPen(renk, 1.4)); p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawEllipse(merkez, r, r)
            p.fillPath(self._rakam_yolu(merkez), renk)
        p.end()


# ------------------------------------------------------------------ yüzen mesaj kapsülü

class MesajKapsulu(QWidget):
    """Oval yazma kapsülü. İçine konan bileşenleri (süre, mesaj, sayaç, Gönder) çerçeveler ve canlandırır."""

    YUKSEKLIK = 72
    BOS_KENAR, ODAK_KENAR = 7, 2              # odakta kenar boşluğu daralır: kapsül hafifçe "yaklaşır"

    def __init__(self, odak_alani: QWidget) -> None:
        super().__init__()
        self.setObjectName("kapsul")
        self.setFixedHeight(self.YUKSEKLIK)
        self.setMaximumWidth(780)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.seviye = 0.0                       # 0 = sönük, 1 = odakta
        self.nabiz = 0.0                        # gönderimde 1 -> 0 sönen altın halka
        self.acik_tema = False
        self.tek_mod = False                    # tek görünümlük ileti kipi: kalıcı ince altın vurgu
        self.yerlesim = QHBoxLayout(self); self.yerlesim.setSpacing(10)
        self._kenarlari_ayarla()
        self.animasyon = QVariantAnimation(self)
        self.animasyon.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.animasyon.valueChanged.connect(self._seviye_uygula)
        self.nabiz_animasyonu = QVariantAnimation(self)
        self.nabiz_animasyonu.setStartValue(1.0); self.nabiz_animasyonu.setEndValue(0.0)
        self.nabiz_animasyonu.setDuration(650)
        self.nabiz_animasyonu.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.nabiz_animasyonu.valueChanged.connect(self._nabiz_uygula)
        self._odak_alani = odak_alani
        odak_alani.installEventFilter(self)

    def _kenarlari_ayarla(self) -> None:
        k = round(self.BOS_KENAR - (self.BOS_KENAR - self.ODAK_KENAR) * self.seviye)
        self.yerlesim.setContentsMargins(k + 10, k + 7, k + 8, k + 7)

    def _git(self, hedef: float, sure: int) -> None:
        self.animasyon.stop()
        self.animasyon.setStartValue(self.seviye); self.animasyon.setEndValue(hedef)
        self.animasyon.setDuration(sure)
        self.animasyon.start()

    def _seviye_uygula(self, v) -> None:
        self.seviye = float(v)
        self._kenarlari_ayarla()
        self.update()

    def _nabiz_uygula(self, v) -> None:
        self.nabiz = float(v)
        self.update()

    def tek_mod_ayarla(self, acik: bool) -> None:
        self.tek_mod = acik
        self.update()

    def gonderildi(self) -> None:
        """Başarılı gönderimde kapsülden dışa doğru yayılıp sönen altın nabız."""
        self.nabiz_animasyonu.stop()
        self.nabiz_animasyonu.start()

    def eventFilter(self, nesne, olay) -> bool:
        if olay.type() == QEvent.Type.FocusIn:
            self._git(1.0, 320)
        elif olay.type() == QEvent.Type.FocusOut:
            self._git(0.0, 240)
        return False

    def mousePressEvent(self, olay) -> None:      # kapsülün boş yerine tıklamak da yazma alanına odaklar
        if self._odak_alani.isEnabled():
            self._odak_alani.setFocus()
        super().mousePressEvent(olay)

    def paintEvent(self, olay) -> None:
        p = QPainter(self); p.setRenderHint(QPainter.RenderHint.Antialiasing)
        k = self.BOS_KENAR - (self.BOS_KENAR - self.ODAK_KENAR) * self.seviye
        r = QRectF(self.rect()).adjusted(k, k, -k, -k)
        yaricap = r.height() / 2
        p.setPen(Qt.PenStyle.NoPen)
        for i in range(4, 0, -1):                                   # altın hale (odak + nabız)
            guc = max(self.seviye * 0.9, self.nabiz)
            if guc <= 0.01:
                break
            c = QColor(ALTIN); c.setAlpha(int(14 * (5 - i) * guc))
            genis = i * 1.6 + 6 * self.nabiz
            p.setBrush(c)
            p.drawRoundedRect(r.adjusted(-genis, -genis, genis, genis), yaricap + genis, yaricap + genis)
        yol = QPainterPath(); yol.addRoundedRect(r, yaricap, yaricap)
        p.fillPath(yol, QColor(255, 255, 255, 235) if self.acik_tema else QColor(5, 14, 29, 205))
        kenar = QColor(ALTIN)
        kenar.setAlphaF(min(1.0, 0.30 + 0.60 * max(self.seviye, self.nabiz, 0.9 if self.tek_mod else 0.0)))
        p.setPen(QPen(kenar, 1.2 + 0.6 * self.seviye)); p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPath(yol)
        if self.tek_mod:                                            # içte ikinci ince altın çizgi
            ic = r.adjusted(3.5, 3.5, -3.5, -3.5)
            c = QColor(ALTIN); c.setAlphaF(0.45)
            p.setPen(QPen(c, 0.9))
            p.drawRoundedRect(ic, ic.height() / 2, ic.height() / 2)
        p.end()


# ------------------------------------------------------------------ paket kartı

class PaketKarti(QFrame):
    """Seçili iletinin şifreli paketi. × ile kapanır; ileti tıklanınca ya da 'Paket' düğmesiyle yeniden açılır."""

    BOS_METIN = "Zaman omurgasında bir iletiye tıklayın: veritabanındaki şifreli paketi burada görünür."

    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("paketKarti")
        self.setFixedWidth(292)
        self.mesaj_id = None
        v = QVBoxLayout(self); v.setContentsMargins(18, 16, 18, 16); v.setSpacing(6)
        ust = QHBoxLayout()
        self.baslik = etiket("PAKET", "ust"); ust.addWidget(self.baslik, 1)
        self.kapat_dugmesi = QPushButton("✕"); self.kapat_dugmesi.setObjectName("paketKapat")
        self.kapat_dugmesi.setCursor(Qt.CursorShape.PointingHandCursor)
        self.kapat_dugmesi.setToolTip("Paket kartını kapat")
        ust.addWidget(self.kapat_dugmesi)
        v.addLayout(ust)
        self.kaynak = etiket("", "paketKaynak", sar=True); v.addWidget(self.kaynak)
        self.alanlar: dict[str, tuple] = {}
        for anahtar, ad in (("iv", "IV  ·  16 B"), ("ct", "ŞİFRELİ METİN  ·  AES-256-CBC"),
                            ("mac", "HMAC-SHA256  ·  32 B"), ("imza", "RSA-PSS İMZA  ·  256 B")):
            b = etiket(ad, "paketAlan"); d = etiket("", "paketHex")
            d.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            v.addWidget(b); v.addWidget(d)
            self.alanlar[anahtar] = (b, d)
        v.addSpacing(4)
        self.dogrulama = etiket("", "paketOk", sar=True); v.addWidget(self.dogrulama)
        self.bos = etiket(self.BOS_METIN, "bosMetin", sar=True); v.addWidget(self.bos)
        v.addStretch(1)
        v.addWidget(etiket("Veritabanında düz metin sütunu yok", "notMetni"))
        self.temizle()

    def temizle(self) -> None:
        self.mesaj_id = None
        self.baslik.setText("PAKET")
        self.kaynak.clear(); self.kaynak.hide()
        for b, d in self.alanlar.values():
            d.clear(); b.hide(); d.hide()
        self.dogrulama.clear(); self.dogrulama.hide()
        self.bos.show()

    def goster(self, m) -> None:
        self.mesaj_id = m.id
        self.baslik.setText(f"PAKET  #{m.id}")
        self.kaynak.setText(f"messages tablosu · gönderen {m.sender_username}")
        self.kaynak.show(); self.bos.hide()
        silindi = "NULL · kriptografik olarak imha edildi"
        degerler = {
            "iv": _satirla(m.iv_hex) if m.iv_hex else silindi,
            "ct": (_satirla(m.ciphertext_hex[:96]) + ("…" if len(m.ciphertext_hex) > 96 else ""))
            if m.ciphertext_hex else silindi,
            "mac": _satirla(m.mac_hex) if m.mac_hex else silindi,
            "imza": _satirla(m.signature_hex[:64]) + ("…" if len(m.signature_hex) > 64 else ""),
        }
        for anahtar, (b, d) in self.alanlar.items():
            d.setText(degerler[anahtar]); b.show(); d.show()
        metinler = {
            DURUM_OK: ("ok", "✓ RSA-PSS imzası doğrulandı\n✓ HMAC sabit sürede eşleşti\n"
                             "✓ AES-256-CBC çözüldü · PKCS#7 geçerli"),
            DURUM_BUTUNLUK_HATASI: ("hata", "✗ Doğrulama başarısız · düz metin üretilmedi"),
            DURUM_MUHURLU: ("tek", "① Tek görünümlük · açılana kadar çözülmez\n"
                                   "Bayrak HMAC ve RSA-PSS imzasının kapsamında"),
            DURUM_TEK_GONDERILDI: ("tek", "① Tek görünümlük · gönderen de açamaz\n"
                                          "Bayrak HMAC ve RSA-PSS imzasının kapsamında"),
            DURUM_IMHA: ("tek", "⊘ Açıldı ve imha edildi\niv, ciphertext ve mac alanları silindi"),
        }
        durum, metin = metinler.get(m.status, ("hata", "✗ Doğrulama başarısız · düz metin üretilmedi"))
        self.dogrulama.setText(metin)
        durum_ver(self.dogrulama, "durum", durum)
        self.dogrulama.show()
