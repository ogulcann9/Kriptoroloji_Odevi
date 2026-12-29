"""Ana ekranın üzerine açılan paneller: Ayarlar ve İzolasyon Denetimi (yalnızca görünüm; şifreleme yapmaz).

Her panel ana ekranı yarı saydam koyu bir perdeyle örter ve ortada bir cam kart gösterir; Esc, ✕ veya perdeye
tıklamak kapatır. Ayarlar paneli seçimleri sinyal olarak bildirir (kaydetme denetleyicide). İzolasyon paneli
kullanıcının üyesi olmadığı kanalları listeler; kayıtlar yalnızca IV / şifreli metin / MAC hex olarak görünür.
"""
from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QColor, QPainter
from PyQt6.QtWidgets import QFrame, QHBoxLayout, QPushButton, QScrollArea, QVBoxLayout, QWidget

from .animations import ParlamaEfekti, belirme_animasyonu
from .widgets import durum_ver, etiket, temizle

ALT_KILITLI = "Bu kanalların üyesi değilsiniz · kanal anahtarınız yok · kayıtlar yalnızca şifreli görünür"
KILIT_SECENEKLERI = ((5, "5 dk"), (15, "15 dk"), (0, "Kapalı"))


def _kisalt(h: str, n: int) -> str:
    return h if len(h) <= n else h[:n] + "…"


def _saat(zaman) -> str:
    try:
        return zaman.astimezone().strftime("%d.%m %H:%M")
    except (AttributeError, ValueError):
        return ""


def gruplu_iz(iz: str) -> str:
    """'3f9a1c...' -> '3f9a 1c0b ...' (okunur parmak izi)."""
    return " ".join(iz[i:i + 4] for i in range(0, len(iz), 4))


def _segment(metin: str) -> QPushButton:
    d = QPushButton(metin); d.setObjectName("segment")
    d.setCursor(Qt.CursorShape.PointingHandCursor)
    return d


class KatmanPanel(QWidget):
    """Perde + ortada cam kart. Alt sınıflar `kart_yerlesimi` içine içerik koyar."""

    kapandi = pyqtSignal()

    def __init__(self, ust: QWidget, genislik: int, baslik_ust: str, baslik: str) -> None:
        super().__init__(ust)
        self.hide()
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        dis = QVBoxLayout(self); dis.setContentsMargins(40, 40, 40, 40)
        dis.addStretch(1)
        orta = QHBoxLayout(); orta.addStretch(1)
        self.kart = QFrame(); self.kart.setObjectName("katmanKarti"); self.kart.setFixedWidth(genislik)
        orta.addWidget(self.kart); orta.addStretch(1)
        dis.addLayout(orta)
        dis.addStretch(1)
        self.kart_yerlesimi = QVBoxLayout(self.kart)
        self.kart_yerlesimi.setContentsMargins(30, 24, 30, 24); self.kart_yerlesimi.setSpacing(12)
        b = QHBoxLayout(); bv = QVBoxLayout(); bv.setSpacing(6)
        bv.addWidget(etiket(baslik_ust, "ust")); bv.addWidget(etiket(baslik, "baslik"))
        b.addLayout(bv, 1)
        self.kapat_dugmesi = QPushButton("✕"); self.kapat_dugmesi.setObjectName("paketKapat")
        self.kapat_dugmesi.setCursor(Qt.CursorShape.PointingHandCursor); self.kapat_dugmesi.setToolTip("Kapat")
        self.kapat_dugmesi.clicked.connect(self.kapat)
        b.addWidget(self.kapat_dugmesi, 0, Qt.AlignmentFlag.AlignTop)
        self.kart_yerlesimi.addLayout(b)

    def ac(self) -> None:
        self.setGeometry(self.parentWidget().rect())
        self.show(); self.raise_(); self.setFocus()
        belirme_animasyonu(self.kart, 260, 0.0)

    def kapat(self) -> None:
        if self.isVisible():
            self.hide()
            self.kapandi.emit()

    def paintEvent(self, olay) -> None:
        p = QPainter(self)
        p.fillRect(self.rect(), QColor(2, 8, 18, 150))
        p.end()

    def mousePressEvent(self, olay) -> None:      # kartın dışına (perdeye) tıklamak kapatır
        if not self.kart.geometry().contains(olay.position().toPoint()):
            self.kapat()
        super().mousePressEvent(olay)

    def keyPressEvent(self, olay) -> None:
        if olay.key() == Qt.Key.Key_Escape:
            self.kapat()
        else:
            super().keyPressEvent(olay)


class AyarlarPaneli(KatmanPanel):
    parola_istendi = pyqtSignal()
    tema_secildi = pyqtSignal(str)
    kilit_secildi = pyqtSignal(int)

    def __init__(self, ust: QWidget) -> None:
        super().__init__(ust, 600, "AYARLAR", "Oturum ve cihaz")
        self.parola_dugmesi = QPushButton("Parola değiştir  →"); self.parola_dugmesi.setObjectName("altinKucuk")
        self.parola_dugmesi.setCursor(Qt.CursorShape.PointingHandCursor)
        ParlamaEfekti(self.parola_dugmesi)
        self.parola_dugmesi.clicked.connect(self.parola_istendi)
        satir = QHBoxLayout(); satir.addWidget(self.parola_dugmesi); satir.addStretch(1)
        self._bolum("Parola", "Gizli anahtarlar yeni paroladan türetilen anahtarla yeniden şifrelenir.", satir)

        self.tema_dugmeleri = {"koyu": _segment("Koyu"), "acik": _segment("Açık")}
        for tema, d in self.tema_dugmeleri.items():
            d.clicked.connect(lambda _=False, t=tema: self.tema_secildi.emit(t))
        self._bolum("Tema", "Görünüm tercihi hesabınızla birlikte saklanır.", self._segmentler(self.tema_dugmeleri))

        self.kilit_dugmeleri = {dk: _segment(ad) for dk, ad in KILIT_SECENEKLERI}
        for dk, d in self.kilit_dugmeleri.items():
            d.clicked.connect(lambda _=False, x=dk: self.kilit_secildi.emit(x))
        self._bolum("Otomatik oturum kilidi",
                    "Hareketsizlikte oturum kapanır, anahtarlar bellekten bırakılır, giriş ekranına dönülür.",
                    self._segmentler(self.kilit_dugmeleri))


        izler = QVBoxLayout(); izler.setSpacing(3)
        self.iz_etiketleri = {}
        for anahtar, ad in (("sarmalama", "Sarmalama anahtarı (RSA-2048 · OAEP)"),
                            ("imza", "İmza anahtarı (RSA-2048 · PSS)")):
            s = QHBoxLayout(); s.addWidget(etiket(ad, "ayarSatiri")); s.addStretch(1)
            deger = etiket("", "parmakIzi"); s.addWidget(deger); izler.addLayout(s)
            self.iz_etiketleri[anahtar] = deger
        self._bolum("Cihaz & anahtar parmak izi",
                    "SHA-256 parmak izinin ilk 16 hanesi · gizli anahtarlar yalnızca bellekte açık", izler)

    def _segmentler(self, dugmeler: dict) -> QHBoxLayout:
        h = QHBoxLayout(); h.setSpacing(6)
        for d in dugmeler.values():
            h.addWidget(d)
        h.addStretch(1)
        return h

    def _bolum(self, baslik: str, aciklama: str, govde) -> None:
        f = QFrame(); f.setObjectName("ayarBolumu")
        v = QVBoxLayout(f); v.setContentsMargins(16, 12, 16, 12); v.setSpacing(6)
        v.addWidget(etiket(baslik, "ayarBaslik"))
        v.addWidget(etiket(aciklama, "notMetni", sar=True))
        v.addLayout(govde)
        self.kart_yerlesimi.addWidget(f)

    def yukle(self, tema: str, kilit_dk: int, izler: dict[str, str]) -> None:
        self.secimleri_goster(tema, kilit_dk)
        for anahtar, e in self.iz_etiketleri.items():
            e.setText(gruplu_iz(izler.get(anahtar, "")))

    def secimleri_goster(self, tema: str, kilit_dk: int) -> None:
        for grup, secili in ((self.tema_dugmeleri, tema), (self.kilit_dugmeleri, kilit_dk)):
            for anahtar, d in grup.items():
                durum_ver(d, "secili", anahtar == secili)


class IzolasyonPaneli(KatmanPanel):
    """Üyesi olunmayan (3. taraf) kanallar. Anahtar açılmaz; yalnızca şifreli kayıtlar gösterilir."""

    kanal_secildi = pyqtSignal(str)

    def __init__(self, ust: QWidget) -> None:
        super().__init__(ust, 780, "İZOLASYON DENETİMİ · 3. TARAF", "Üyesi olmadığınız kanallar")
        self.aciklama = etiket(ALT_KILITLI, "kilitliAciklama", sar=True)
        self.kart_yerlesimi.addWidget(self.aciklama)
        self.cipler = QHBoxLayout(); self.cipler.setSpacing(6)
        self.kart_yerlesimi.addLayout(self.cipler)
        self.kanal_dugmeleri: dict[str, QPushButton] = {}
        self.secili_kod = None
        kaydirma = QScrollArea(); kaydirma.setWidgetResizable(True); kaydirma.setObjectName("izolasyonKaydirma")
        kaydirma.setMinimumHeight(360)
        ic = QWidget(); ic.setObjectName("mesajAlani")
        self.kayitlar = QVBoxLayout(ic); self.kayitlar.setContentsMargins(0, 4, 8, 4); self.kayitlar.setSpacing(8)
        kaydirma.setWidget(ic)
        self.kart_yerlesimi.addWidget(kaydirma, 1)
        self.kart_yerlesimi.addWidget(etiket("Kanal anahtarı yalnızca iki üyeye RSA-OAEP ile sarmalanır; "
                                             "bu hesap için açma denemesi bile yapılmaz.", "notMetni", sar=True))

    def ac(self) -> None:
        super().ac()
        self.kart.setMaximumHeight(max(420, self.height() - 80))

    def kanallari_yukle(self, kanallar) -> None:
        temizle(self.cipler)
        self.kanal_dugmeleri.clear(); self.secili_kod = None
        for k in kanallar:
            a, b = k.member_display_names
            d = _segment(f"🔒  {k.code}"); d.setToolTip(f"{a} ↔ {b} · yalnızca şifreli görünüm")
            d.clicked.connect(lambda _=False, kod=k.code: self.kanal_secildi.emit(kod))
            self.cipler.addWidget(d)
            self.kanal_dugmeleri[k.code] = d
        self.cipler.addStretch(1)
        temizle(self.kayitlar)
        self.kayitlar.addWidget(etiket(
            "Bir kanal seçin." if kanallar else "Üyesi olmadığınız bir kanal yok.", "bosMetin", sar=True))
        self.kayitlar.addStretch(1)

    def kayitlari_goster(self, kanal, mesajlar) -> None:
        self.secili_kod = kanal.code
        for kod, d in self.kanal_dugmeleri.items():
            durum_ver(d, "secili", kod == kanal.code)
        temizle(self.kayitlar)
        a, b = kanal.member_display_names
        self.kayitlar.addWidget(etiket(f"{a} ↔ {b}  ·  kanal {kanal.code}  ·  {len(mesajlar)} kayıt", "kanitBaslik"))
        if not mesajlar:
            self.kayitlar.addWidget(etiket("Bu kanalda henüz mesaj yok.", "bosMetin"))
        for i, m in enumerate(mesajlar, 1):
            self.kayitlar.addWidget(self._sifreli_kart(i, m))
        self.kayitlar.addStretch(1)

    def _hex_satiri(self, ad: str, deger: str) -> QHBoxLayout:
        h = QHBoxLayout(); h.setSpacing(10)
        e = etiket(ad, "hexEtiket"); e.setFixedWidth(64); h.addWidget(e)
        d = etiket(deger, "hex"); d.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        h.addWidget(d, 1)
        return h

    def _sifreli_kart(self, sira: int, m) -> QFrame:
        k = QFrame(); k.setObjectName("kanitKutu")
        kv = QVBoxLayout(k); kv.setContentsMargins(14, 8, 14, 8); kv.setSpacing(2)
        ust = QHBoxLayout()
        ust.addWidget(etiket(f"#{sira}  {m.sender_display_name} · {_saat(m.created_at)}", "kanitBaslik"), 1)
        if m.view_once:
            ust.addWidget(etiket("① tek görünümlük", "cozulemez"))
        if m.destroyed:
            ust.addWidget(etiket("⊘ imha edildi", "cozulemez"))
            kv.addLayout(ust)
            kv.addWidget(etiket("Şifreli veri silindi: iv, ciphertext ve mac alanları NULL.", "notMetni"))
            return k
        ust.addWidget(etiket("🔒 çözülemez", "cozulemez"))
        kv.addLayout(ust)
        kv.addLayout(self._hex_satiri("IV", m.iv_hex))
        kv.addLayout(self._hex_satiri("ŞİFRELİ", _kisalt(m.ciphertext_hex, 80)))
        kv.addLayout(self._hex_satiri("MAC", m.mac_hex))
        return k
