"""Kayıt ekranı (revize 4: giriş ekranıyla aynı dar, dikey kart dili).

Yerleşim: sol üstte bukalemun logosu; ekranın ortasında giriş kartıyla aynı genişlikte tek kart. Kartın
üstünde yazılan ada göre canlı güncellenen altın çerçeveli avatar önizlemesi, altında tek sütun dört alan
(ince tek satır ipuçları ve altın odak efektiyle), tek satırlık anahtar şeridi ve sağ altta "Kayıt ol" düğmesi.
Kartın hemen altında "Zaten hesabınız var mı? Giriş yapın" bağlantısı.

Kural göstergeleri (✓/✗) yazarken güncellenir; bu yalnızca kolaylıktır, kurallar denetleyici ve serviste
yeniden denetlenir. Kayıt ~3-4 sn sürer (iki RSA-2048 anahtar çifti + PBKDF2); arka planda çalışır ve anahtar
şeridi servisin bildirdiği gerçek adımlarla ilerleyen altın bir çubuğa dönüşür.
"""
from PyQt6.QtCore import QPointF, QRectF, Qt, pyqtSignal
from PyQt6.QtGui import QColor, QFont, QLinearGradient, QPainter, QPen
from PyQt6.QtWidgets import QFrame, QHBoxLayout, QPushButton, QVBoxLayout, QWidget

from app.common.crypto_params import PBKDF2_ITERATIONS, SALT_SIZE
from app.controllers.auth_controller import GORUNEN_AD_MAX, KULLANICI_ADI_KURALI, PAROLA_MAX, PAROLA_MIN

from .animations import AkanZemin, ParlamaEfekti
from .branding import marka_bileseni
from .form_effects import OdakKutusu
from .key_status import AnahtarDurumSeridi
from .theme import ALTIN, GUMUS, YAZI_TIPLERI, avatar_renkleri, bas_harfler
from .widgets import MesajEtiketi, alan, durum_ver, etiket

KART_GENISLIGI = 470                       # giriş kartıyla birebir aynı
KURAL_GIRIS_ADI = "3–20 karakter · a–z, 0–9 ve _ (Türkçe karakter yok)"
KAYIT_DUGMESI = "Kayıt ol  →"

_TUR = f"{PBKDF2_ITERATIONS:,}".replace(",", ".")
KAYIT_DURUMLARI = {
    "bekliyor": (ALTIN, 2.6, "RSA-2048 & AES-256 anahtarları cihazda üretilir"),
    "uretiliyor": ("#E6CB73", 0.7, "Anahtarlar üretiliyor…"),
    "hata": ("#E57373", 2.2, "Kayıt tamamlanamadı · anahtar kaydedilmedi"),
}
KAYIT_AYRINTI = "\n".join((
    "1  İki RSA-2048 çifti (sarmalama + imza) · e = 65537",
    "   Miller-Rabin asallık testi · 40 tur",
    "2  Kanal anahtarları RSA-OAEP (SHA-256) ile sarmalanır",
    "3  Mesajlar RSA-PSS (SHA-256, 32 B tuz) ile imzalanır",
    f"4  Parola + {SALT_SIZE} B tuz → PBKDF2-HMAC-SHA256 · {_TUR} tur",
    "5  Gizli anahtarlar AES-256-CBC + HMAC ile şifrelenir",
))


def _kural(etiket_, durum: str | None, metin: str) -> None:
    isaret = {"ok": "✓ ", "hata": "✗ "}.get(durum, "")
    etiket_.setText(isaret + metin)
    durum_ver(etiket_, "durum", durum or "")


def kisa_adim(metin: str) -> str:
    """Servisin ilerleme metnini dar şeride sığacak biçimde kısaltır (tam metin ipucunda kalır)."""
    kisa = metin.split(" (")[0].split(",")[0].strip()
    if kisa.endswith(("…", ".")):
        return kisa
    return kisa + "…"


class AvatarOnizleme(QWidget):
    """Yazılan görünen ad / giriş adının baş harflerini gösteren, altın çerçeveli yuvarlak avatar."""

    CAP = 50

    def __init__(self) -> None:
        super().__init__()
        self.setFixedSize(self.CAP + 12, self.CAP + 12)
        self.harfler = "?"
        self._anahtar = ""

    def guncelle(self, kullanici_adi: str, gorunen_ad: str) -> None:
        kaynak = gorunen_ad.strip() or kullanici_adi.strip()
        self.harfler = bas_harfler(kaynak) if kaynak else "?"
        self._anahtar = kullanici_adi.strip() or kaynak
        self.update()

    def paintEvent(self, olay) -> None:
        p = QPainter(self); p.setRenderHint(QPainter.RenderHint.Antialiasing)
        m = QPointF(self.width() / 2, self.height() / 2); r = self.CAP / 2
        bos = self.harfler == "?"
        p.setPen(Qt.PenStyle.NoPen)
        for katman in range(3, 0, -1):                       # yumuşak altın hale
            c = QColor(ALTIN); c.setAlphaF(0.05 * (4 - katman) / 3 * (0.4 if bos else 1))
            p.setBrush(c); p.drawEllipse(m, r + katman * 2.2, r + katman * 2.2)
        if bos:
            p.setBrush(QColor("#0a1a33"))
            p.setPen(QPen(QColor(GUMUS), 1.4, Qt.PenStyle.DashLine))
        else:
            r1, r2 = avatar_renkleri(self._anahtar)
            g = QLinearGradient(m.x() - r, m.y() - r, m.x() + r, m.y() + r)
            g.setColorAt(0, QColor(r1)); g.setColorAt(1, QColor(r2))
            p.setBrush(g)
        p.drawEllipse(m, r, r)
        p.setPen(QPen(QColor(ALTIN), 2.0)); p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawEllipse(m, r + 4, r + 4)
        f = QFont(YAZI_TIPLERI()["baslik"]); f.setPixelSize(18); f.setWeight(QFont.Weight.ExtraBold)
        p.setFont(f); p.setPen(QColor("#94A3B8" if bos else "#ffffff"))
        p.drawText(QRectF(m.x() - r, m.y() - r, 2 * r, 2 * r), Qt.AlignmentFlag.AlignCenter, self.harfler)
        p.end()


class RegisterView(AkanZemin):
    kayit_istendi = pyqtSignal(str, str, str, str)

    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("kayitZemini")       # zemini QSS değil AkanZemin çizer
        dis = QVBoxLayout(self); dis.setContentsMargins(40, 18, 40, 14); dis.setSpacing(0)
        ust = QHBoxLayout(); self.marka = marka_bileseni(36); ust.addWidget(self.marka); ust.addStretch(1)
        dis.addLayout(ust)
        orta = QHBoxLayout(); orta.addStretch(1); orta.addWidget(self._merkez_kart()); orta.addStretch(1)
        dis.addStretch(1)
        dis.addLayout(orta)
        dis.addStretch(1)

        for a in (self.giris_adi, self.gorunen_ad, self.parola, self.parola_tekrar):
            a.textChanged.connect(self._kurallari_guncelle)
        for a in (self.giris_adi, self.gorunen_ad):
            a.textChanged.connect(self._onizlemeyi_guncelle)
        self.kayit_dugmesi.clicked.connect(self._gonder)
        self.giris_adi.returnPressed.connect(self.gorunen_ad.setFocus)
        self.gorunen_ad.returnPressed.connect(self.parola.setFocus)
        self.parola.returnPressed.connect(self.parola_tekrar.setFocus)
        self.parola_tekrar.returnPressed.connect(self._gonder)
        self.reset()

    # ------------------------------------------------------------------ yerleşim

    def _merkez_kart(self) -> QWidget:
        panel = QWidget(); panel.setFixedWidth(KART_GENISLIGI)
        v = QVBoxLayout(panel); v.setContentsMargins(0, 0, 0, 0); v.setSpacing(4)
        ust_etiket = etiket("YENİ HESAP", "ust"); ust_etiket.setAlignment(Qt.AlignmentFlag.AlignCenter)
        v.addWidget(ust_etiket)
        baslik = etiket("Hesap oluştur", "baslik"); baslik.setAlignment(Qt.AlignmentFlag.AlignCenter)
        v.addWidget(baslik)
        v.addSpacing(8)

        self._kart = kart = QFrame(); kart.setObjectName("kart"); kart.setMaximumWidth(KART_GENISLIGI)
        k = QVBoxLayout(kart); k.setContentsMargins(22, 14, 22, 16); k.setSpacing(0)

        # Canlı avatar önizlemesi + yazılan ad
        kimlik = QHBoxLayout(); kimlik.setContentsMargins(6, 0, 6, 0); kimlik.setSpacing(12)
        self.onizleme = AvatarOnizleme(); kimlik.addWidget(self.onizleme)
        kv = QVBoxLayout(); kv.setSpacing(1)
        kv.addStretch(1)
        self.onizleme_ad = etiket("", "avatarAd"); kv.addWidget(self.onizleme_ad)
        self.onizleme_kullanici = etiket("", "monoKucuk"); kv.addWidget(self.onizleme_kullanici)
        kv.addStretch(1)
        kimlik.addLayout(kv, 1)
        k.addLayout(kimlik)
        k.addSpacing(6)
        ayrac = QFrame(); ayrac.setObjectName("kartAyraci"); ayrac.setFixedHeight(1)
        k.addWidget(ayrac); k.addSpacing(6)

        self.giris_adi = alan("kullanici"); self.giris_adi.setMaxLength(20)
        self.gorunen_ad = alan("ör. Ayşe Gül Şahin"); self.gorunen_ad.setMaxLength(GORUNEN_AD_MAX)
        self.parola = alan(f"En az {PAROLA_MIN} karakter", parola=True); self.parola.setMaxLength(PAROLA_MAX)
        self.parola_tekrar = alan("Parolanızı tekrar yazın", parola=True); self.parola_tekrar.setMaxLength(PAROLA_MAX)
        self.kural_giris_adi = etiket("", "kural")
        self.kural_gorunen_ad = etiket("Türkçe karakter serbest (ç, ğ, ı, ö, ş, ü)", "kural")
        self.kural_parola = etiket("", "kural")
        self.kural_eslesme = etiket("", "kural")
        for baslik_, alan_, kural in (("Giriş adı", self.giris_adi, self.kural_giris_adi),
                                      ("Görünen ad", self.gorunen_ad, self.kural_gorunen_ad),
                                      ("Parola", self.parola, self.kural_parola),
                                      ("Parola tekrar", self.parola_tekrar, self.kural_eslesme)):
            e = etiket(baslik_, "alanEtiket"); e.setContentsMargins(7, 0, 0, 0)
            kural.setContentsMargins(7, 0, 0, 5)
            k.addWidget(e)
            k.addWidget(OdakKutusu(alan_, e, yukseklik=36, bos_kenar=6, odak_kenar=3))   # aynı altın odak efekti
            k.addWidget(kural)

        k.addSpacing(6)
        serit = QHBoxLayout(); serit.setContentsMargins(6, 0, 6, 0)
        self.durum_seridi = AnahtarDurumSeridi(KAYIT_DURUMLARI, KAYIT_AYRINTI, "bekliyor",
                                               "Kayıtta bu cihazda yapılan kripto işlemleri:")
        serit.addWidget(self.durum_seridi)
        k.addLayout(serit)
        # Eski adlar korunur (denetleyici ve testler aynı arayüzü kullanır)
        self.ilerleme = self.durum_seridi.ilerleme
        self.ilerleme_metni = self.durum_seridi.ozet
        self.ilerleme_yuzde = self.durum_seridi.yuzde

        self.hata_etiketi = MesajEtiketi("hataMetni"); self.hata_etiketi.setContentsMargins(7, 6, 7, 0)
        k.addWidget(self.hata_etiketi)
        k.addSpacing(10)
        alt = QHBoxLayout(); alt.setContentsMargins(6, 0, 6, 0); alt.addStretch(1)
        self.kayit_dugmesi = QPushButton(KAYIT_DUGMESI)
        self.kayit_dugmesi.setCursor(Qt.CursorShape.PointingHandCursor)
        ParlamaEfekti(self.kayit_dugmesi)
        alt.addWidget(self.kayit_dugmesi)
        k.addLayout(alt)
        v.addWidget(kart)

        v.addSpacing(10)
        bag = QHBoxLayout(); bag.addStretch(1)
        bag.addWidget(etiket("Zaten hesabınız var mı?", "notMetni"))
        self.girise_don = QPushButton("Giriş yapın"); self.girise_don.setObjectName("baglanti")
        self.girise_don.setCursor(Qt.CursorShape.PointingHandCursor)
        bag.addWidget(self.girise_don); bag.addStretch(1)
        v.addLayout(bag)
        return panel

    # ------------------------------------------------------------------ canlı göstergeler

    def _onizlemeyi_guncelle(self) -> None:
        ad, gorunen = self.giris_adi.text().strip(), self.gorunen_ad.text().strip()
        self.onizleme.guncelle(ad, gorunen)
        self.onizleme_ad.setText(gorunen or "Yeni hesabınız")
        self.onizleme_kullanici.setText(f"@{ad}" if ad else "@kullanici")

    def _kurallari_guncelle(self) -> None:
        ad, p1, p2 = self.giris_adi.text(), self.parola.text(), self.parola_tekrar.text()
        _kural(self.kural_giris_adi, None if not ad else ("ok" if KULLANICI_ADI_KURALI.fullmatch(ad) else "hata"),
               KURAL_GIRIS_ADI)
        _kural(self.kural_parola, None if not p1 else ("ok" if PAROLA_MIN <= len(p1) <= PAROLA_MAX else "hata"),
               f"En az {PAROLA_MIN} karakter")
        if not p2:
            _kural(self.kural_eslesme, None, "Parolayı tekrar yazın")
        else:
            esit = p1 == p2
            _kural(self.kural_eslesme, "ok" if esit else "hata",
                   "Parolalar eşleşiyor" if esit else "Parolalar eşleşmiyor")

    # ------------------------------------------------------------------ kayıt

    def _gonder(self) -> None:
        self.hata_etiketi.clear()
        self.kayit_istendi.emit(self.giris_adi.text(), self.gorunen_ad.text(), self.parola.text(),
                                self.parola_tekrar.text())

    def reset(self) -> None:
        for a in (self.giris_adi, self.gorunen_ad, self.parola, self.parola_tekrar):
            a.clear()
        self.hata_etiketi.clear()
        self.durum_seridi.ilerlemeyi_gizle("bekliyor")
        self._kurallari_guncelle()
        self._onizlemeyi_guncelle()

    def set_busy(self, mesgul: bool) -> None:
        for w in (self.giris_adi, self.gorunen_ad, self.parola, self.parola_tekrar, self.kayit_dugmesi,
                  self.girise_don):
            w.setEnabled(not mesgul)
        self.kayit_dugmesi.setText("Üretiliyor…" if mesgul else KAYIT_DUGMESI)
        if mesgul and not self.ilerleme.isVisibleTo(self):
            self.durum_seridi.ilerleme_goster("uretiliyor", "Anahtarlar üretiliyor…", 0)

    def set_progress(self, metin: str, yuzde: int) -> None:
        self.durum_seridi.ilerleme_goster("uretiliyor", kisa_adim(metin), yuzde, metin)

    def show_error(self, mesaj: str) -> None:
        self.hata_etiketi.setText("✗ " + mesaj)
        self.durum_seridi.ilerlemeyi_gizle("hata")

    def succeeded(self) -> None:
        """Başarıdan sonra parolalar bellekteki alanlarda tutulmaz; şerit %100'de kalır."""
        self.parola.clear(); self.parola_tekrar.clear(); self.hata_etiketi.clear()
