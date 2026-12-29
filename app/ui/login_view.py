"""Giriş ekranı (G3 "bu cihazda hatırlanan hesaplar", revize 2: çark + parola paneli).

Yerleşim (revize 3): sol üstte bukalemun logosu; ekranın tam ortasında tek giriş kartı. Kartın en üstünde
hatırlanan hesapların yatay avatar şeridi (mini çark), altında parola alanı ve anahtar durumu şeridi.
Zemin Oxford mavisinden gece lacivertine yavaşça akar (AkanZemin).

Gizlilik: ekran veritabanındaki kullanıcıları listelemez. Şeritte yalnızca bu bilgisayarda 'Beni hatırla'
diyerek giriş yapmış hesaplar görünür ve × ile kaldırılabilir. Hesap seçilse bile parola her girişte istenir.
Hatırlanan hesap yoksa şerit gizlenir; giriş adı ve parola yazılır.
Anahtar durumu şeridi girişin kripto adımlarını gösterir ama kendisi hiçbir kripto işlemi yapmaz.

Giriş kilidi (revize 7): parola kutusunun altında kalan hak sayacı (3 / 3). Yanlış parolada kutu yatay titrer,
sayaç akıcı biçimde düşer; 3. hatada parola alanı gizlenir, yerine canlı 10:00 geri sayımı gelir. Seçili hesap
değişince o hesabın durumu denetleyiciden sorulur. Kilidin kendisi serviste ve veritabanında uygulanır.
"""
from PyQt6.QtCore import QEasingCurve, QPoint, QPropertyAnimation, Qt, QTimer, pyqtSignal
from PyQt6.QtWidgets import (
    QCheckBox, QFrame, QHBoxLayout, QProgressBar, QPushButton, QScrollArea, QVBoxLayout, QWidget,
)

from .account_wheel import HesapCarki
from .animations import AkanZemin, ParlamaEfekti, belirme_animasyonu
from .attempt_meter import HakSayaci
from .branding import marka_bileseni
from .form_effects import CapsLockUyarisi, OdakKutusu
from .key_status import AnahtarDurumSeridi
from .widgets import MesajEtiketi, alan, etiket

KART_GENISLIGI = 470
CARK_NOTU = "Kaydırın ya da sürükleyin · × hesabı bu cihazdan unutur"


class LoginView(AkanZemin):
    giris_istendi = pyqtSignal(str, str, bool)     # giriş adı, parola, hatırla
    unutma_istendi = pyqtSignal(str)
    durum_istendi = pyqtSignal(str)                # kalan hak / kilit durumu sorulacak giriş adı

    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("girisZemini")       # zemini QSS değil AkanZemin çizer
        self.kartlar: dict[str, str] = {}       # kullanıcı adı -> görünen ad (şeritteki hesaplar)
        self._secili: str | None = None         # None = "Başka hesapla" (giriş adı yazılır)
        self._mesgul = False

        dis = QVBoxLayout(self); dis.setContentsMargins(40, 24, 40, 28); dis.setSpacing(0)
        ust = QHBoxLayout(); self.marka = marka_bileseni(36); ust.addWidget(self.marka); ust.addStretch(1)
        dis.addLayout(ust)

        self._icerik = QWidget()                # ekranın tam ortasındaki tek giriş kartı ve çevresi
        orta = QHBoxLayout(self._icerik); orta.setContentsMargins(0, 0, 0, 0)
        orta.addStretch(1); orta.addWidget(self._merkez_kart()); orta.addStretch(1)
        # Kart, kilit sayacı ve hesap şeridiyle pencereden uzun olabilir: sıkıştırılıp üst üste binmesin diye
        # sayfa dikeyde kaydırılır (pencere yeterince büyükse kaydırma çubuğu görünmez, kart ortada kalır).
        self.kaydirma = QScrollArea(); self.kaydirma.setObjectName("girisKaydirma")
        self.kaydirma.setWidgetResizable(True); self.kaydirma.setFrameShape(QFrame.Shape.NoFrame)
        self.kaydirma.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.kaydirma.setStyleSheet("QScrollArea#girisKaydirma, QScrollArea#girisKaydirma > QWidget > QWidget "
                                    "{ background: transparent; }")
        sayfa = QWidget()
        sv = QVBoxLayout(sayfa); sv.setContentsMargins(0, 0, 0, 0); sv.setSpacing(0)
        sv.addStretch(1); sv.addWidget(self._icerik); sv.addStretch(1)
        self.kaydirma.setWidget(sayfa)
        dis.addWidget(self.kaydirma, 1)
        dis.addSpacing(36)                      # marka satırını dengeler: kart görsel olarak tam ortada

        self.cark.secildi.connect(self._secim_degisti)
        self.cark.onaylandi.connect(self._parolaya_gec)
        self.cark.kaldirma_istendi.connect(self.unutma_istendi.emit)
        self.giris_dugmesi.clicked.connect(self._gonder)
        self.parola.returnPressed.connect(self._gonder)
        self.giris_adi.returnPressed.connect(self.parola.setFocus)
        self.parola.textChanged.connect(self._parola_degisti)
        self.giris_adi.editingFinished.connect(self._durumu_iste)
        # Yazarken her tuşta değil, kısa bir duraksamadan sonra o adın durumu sorulur.
        self.durum_gecikmesi = QTimer(self); self.durum_gecikmesi.setSingleShot(True)
        self.durum_gecikmesi.setInterval(350)
        self.durum_gecikmesi.timeout.connect(self._durumu_iste)
        self.giris_adi.textEdited.connect(lambda _: self.durum_gecikmesi.start())
        self.hak_sayaci.kilit_bitti.connect(self._durumu_iste)
        self.titreme = QPropertyAnimation(self.parola_kutusu, b"pos", self)
        self.titreme.setDuration(380); self.titreme.setEasingCurve(QEasingCurve.Type.Linear)
        self.set_accounts([])

    # ------------------------------------------------------------------ yerleşim

    def _merkez_kart(self) -> QWidget:
        panel = QWidget(); panel.setFixedWidth(KART_GENISLIGI)
        v = QVBoxLayout(panel); v.setContentsMargins(0, 0, 0, 0); v.setSpacing(6)
        ust_etiket = etiket("GİRİŞ", "ust"); ust_etiket.setAlignment(Qt.AlignmentFlag.AlignCenter)
        v.addWidget(ust_etiket)
        self.baslik = etiket("Hesabınıza girin", "baslik"); self.baslik.setAlignment(Qt.AlignmentFlag.AlignCenter)
        v.addWidget(self.baslik)
        self.alt_baslik = etiket("", "alt", sar=True); self.alt_baslik.setAlignment(Qt.AlignmentFlag.AlignCenter)
        v.addWidget(self.alt_baslik)
        v.addSpacing(12)

        self._kart = kart = QFrame(); kart.setObjectName("kart"); kart.setMaximumWidth(KART_GENISLIGI)
        k = QVBoxLayout(kart); k.setContentsMargins(22, 16, 22, 20); k.setSpacing(4)

        # Kartın üst bölümü: hatırlanan hesapların yatay şeridi + seçili hesabın adı
        self._serit_bolumu = QWidget()
        sb = QVBoxLayout(self._serit_bolumu); sb.setContentsMargins(0, 0, 0, 6); sb.setSpacing(0)
        self.cark = HesapCarki(); sb.addWidget(self.cark)
        self.secili_kimlik = QWidget()
        kv = QVBoxLayout(self.secili_kimlik); kv.setContentsMargins(0, 0, 0, 0); kv.setSpacing(0)
        self.secili_ad = etiket("", "kimlikBuyuk"); self.secili_ad.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.secili_kullanici = etiket("", "monoKucuk")
        self.secili_kullanici.setAlignment(Qt.AlignmentFlag.AlignCenter)
        kv.addWidget(self.secili_ad); kv.addWidget(self.secili_kullanici)
        sb.addWidget(self.secili_kimlik)
        self.cark_notu = etiket(CARK_NOTU, "notMetni"); self.cark_notu.setAlignment(Qt.AlignmentFlag.AlignCenter)
        sb.addSpacing(4); sb.addWidget(self.cark_notu)
        k.addWidget(self._serit_bolumu)
        self._serit_ayraci = QFrame(); self._serit_ayraci.setObjectName("kartAyraci"); self._serit_ayraci.setFixedHeight(1)
        k.addWidget(self._serit_ayraci); k.addSpacing(8)

        # Giriş adı (yalnızca "Başka hesapla")
        self._ad_bolumu = QWidget()
        ab = QVBoxLayout(self._ad_bolumu); ab.setContentsMargins(0, 0, 0, 0); ab.setSpacing(0)
        ad_etiketi = etiket("Giriş adı", "alanEtiket"); ad_etiketi.setContentsMargins(8, 0, 0, 0)
        self.giris_adi = alan("kullanici"); self.giris_adi.setMaxLength(20)
        self.ad_kutusu = OdakKutusu(self.giris_adi, ad_etiketi)
        ab.addWidget(ad_etiketi); ab.addWidget(self.ad_kutusu)
        k.addWidget(self._ad_bolumu)

        self.parola_etiketi = etiket("Parola", "alanEtiket"); self.parola_etiketi.setContentsMargins(8, 0, 0, 0)
        self.parola = alan("Parolanız", parola=True); self.parola.setMaxLength(128)
        self.parola_kutusu = OdakKutusu(self.parola, self.parola_etiketi)
        k.addWidget(self.parola_etiketi); k.addWidget(self.parola_kutusu)
        caps = QHBoxLayout(); caps.setContentsMargins(8, 0, 8, 0)
        self.caps_uyarisi = CapsLockUyarisi(self.parola); caps.addWidget(self.caps_uyarisi); caps.addStretch(1)
        k.addLayout(caps)
        self.hak_sayaci = HakSayaci(); k.addWidget(self.hak_sayaci)
        serit = QHBoxLayout(); serit.setContentsMargins(8, 2, 8, 0)
        self.anahtar_seridi = AnahtarDurumSeridi(); serit.addWidget(self.anahtar_seridi)
        k.addLayout(serit)

        k.addSpacing(12)
        satir = QHBoxLayout(); satir.setContentsMargins(8, 0, 8, 0); satir.setSpacing(12)
        self.hatirla = QCheckBox("Beni bu cihazda hatırla")
        self.hatirla.setToolTip("Yalnızca adınız şeritte avatar olarak görünür; parola ve anahtarlar asla hatırlanmaz.")
        self.hatirla.setChecked(False)               # gizlilik gereği varsayılan kapalı
        satir.addWidget(self.hatirla); satir.addStretch(1)
        self.giris_dugmesi = QPushButton("Giriş yap  →")
        self.giris_dugmesi.setCursor(Qt.CursorShape.PointingHandCursor)
        ParlamaEfekti(self.giris_dugmesi)
        satir.addWidget(self.giris_dugmesi)
        k.addLayout(satir)
        self.bekleme = QProgressBar(); self.bekleme.setRange(0, 0); self.bekleme.setTextVisible(False)
        self.bekleme.hide(); k.addSpacing(6); k.addWidget(self.bekleme)
        self.hata_etiketi = MesajEtiketi("hataMetni"); k.addWidget(self.hata_etiketi)
        self.bilgi_etiketi = MesajEtiketi("bilgiMetni"); k.addWidget(self.bilgi_etiketi)
        v.addWidget(kart)

        v.addSpacing(10)
        alt = QHBoxLayout(); alt.addStretch(1)
        alt.addWidget(etiket("Hesabınız yok mu?", "notMetni"))
        self.kayit_baglantisi = QPushButton("Kayıt olun"); self.kayit_baglantisi.setObjectName("baglanti")
        self.kayit_baglantisi.setCursor(Qt.CursorShape.PointingHandCursor)
        alt.addWidget(self.kayit_baglantisi); alt.addStretch(1)
        v.addLayout(alt)
        return panel

    # ------------------------------------------------------------------ hatırlanan hesaplar

    def set_accounts(self, hesaplar) -> None:
        self.kartlar = {h.username: h.display_name for h in hesaplar}
        # Hatırlanan hesap yoksa şerit hiç gösterilmez: kart yalın giriş formu olur.
        self._serit_bolumu.setVisible(bool(hesaplar)); self._serit_ayraci.setVisible(bool(hesaplar))
        self.cark.ogeleri_ayarla([(h.username, h.display_name) for h in hesaplar])   # secildi -> panel

    def select_account(self, kullanici_adi: str) -> None:
        self.cark.sec([o[0] for o in self.cark.ogeler].index(kullanici_adi))

    def select_other(self) -> None:
        self.cark.sec(len(self.cark.ogeler) - 1)

    def _secim_degisti(self, kullanici_adi: str | None) -> None:
        """Çarkta seçim değişince sağ paneli o hesaba göre kurar ve parolaya hazırlar."""
        self._secili = kullanici_adi
        self.hata_etiketi.clear()
        self.parola.clear()
        if kullanici_adi:
            gorunen = self.kartlar.get(kullanici_adi, kullanici_adi)
            self.secili_ad.setText(gorunen); self.secili_kullanici.setText(f"@{kullanici_adi}")
            self.secili_kimlik.show(); self._ad_bolumu.hide(); self.hatirla.hide()
            self.baslik.setText("Parolanızı girin")
            self.alt_baslik.setText("Hesap bu cihazda hatırlanıyor; parola her girişte yeniden istenir.")
        else:
            self.secili_kimlik.hide(); self._ad_bolumu.show(); self.hatirla.show()
            self.baslik.setText("Hesabınıza girin")
            self.alt_baslik.setText("Giriş adınızı ve parolanızı yazın.")
        belirme_animasyonu(self.secili_kimlik, 320, 0.2)  # ad yumuşak bir geçişle değişir
        self._durumu_iste()
        self._parolaya_gec()

    # ------------------------------------------------------------------ kalan hak ve kilit

    def _gecerli_ad(self) -> str:
        return self._secili if self._secili else self.giris_adi.text().strip()

    def _durumu_iste(self) -> None:
        self.durum_istendi.emit(self._gecerli_ad())

    def set_attempt_status(self, durum) -> None:
        """Denetleyiciden gelen LoginStatus: sayaç güncellenir, kilitliyse parola alanı geri sayıma yer bırakır."""
        onceden_kilitli = self.hak_sayaci.kilitli
        self.hak_sayaci.durum_ayarla(durum.remaining, durum.lock_seconds)
        kilitli = self.hak_sayaci.kilitli
        if kilitli and not onceden_kilitli:
            self.hata_etiketi.setText(f"Çok fazla hatalı deneme yapıldı. Güvenlik için bu hesapla giriş "
                                      f"{max(1, -(-durum.lock_seconds // 60))} dakika boyunca engellendi.")
        elif onceden_kilitli and not kilitli:
            self.hata_etiketi.clear()
        self.parola_kutusu.setVisible(not kilitli)
        self.parola_etiketi.setText("Parola · hesap geçici olarak kilitli" if kilitli else "Parola")
        self.giris_dugmesi.setEnabled(not kilitli and not self._mesgul)
        self.parola.setEnabled(not kilitli and not self._mesgul)
        if kilitli:
            self.parola.clear()
        elif not self._mesgul and self.isVisible():
            self._parolaya_gec()

    def _titret(self) -> None:
        """Yanlış parola: parola kutusu birkaç piksel sağa sola sallanıp yerine döner."""
        if self.titreme.state() == QPropertyAnimation.State.Running:
            self.titreme.stop()
            self.parola_kutusu.move(self._titreme_yeri)
        self._titreme_yeri = QPoint(self.parola_kutusu.pos())
        x, y = self._titreme_yeri.x(), self._titreme_yeri.y()
        self.titreme.setStartValue(QPoint(x, y)); self.titreme.setEndValue(QPoint(x, y))
        for adim, dx in ((0.12, -9), (0.28, 8), (0.44, -6), (0.60, 5), (0.76, -3), (0.90, 1)):
            self.titreme.setKeyValueAt(adim, QPoint(x + dx, y))
        self.titreme.start()

    def _parolaya_gec(self) -> None:
        if self._secili is None and not self.giris_adi.text():
            self.giris_adi.setFocus()
        elif self.parola.isEnabled():
            self.parola.setFocus()

    def showEvent(self, olay) -> None:
        super().showEvent(olay)
        belirme_animasyonu(self._icerik)
        self._parolaya_gec()

    # ------------------------------------------------------------------ giriş

    def _parola_degisti(self, metin: str) -> None:
        if self._mesgul:
            return
        if metin:
            self.anahtar_seridi.durum_ayarla("hazir")
        elif self.anahtar_seridi.durum != "hata":
            self.anahtar_seridi.durum_ayarla("kilitli")

    def _gonder(self) -> None:
        self.hata_etiketi.clear(); self.bilgi_etiketi.clear()
        ad = self._secili if self._secili else self.giris_adi.text().strip()
        if not ad or not self.parola.text():
            self.hata_etiketi.setText("Giriş adı ve parola gereklidir.")
            return
        # Karttan girişte hesap zaten hatırlanıyor; tekrar giriş onu listenin başına taşır.
        hatirla = True if self._secili else self.hatirla.isChecked()
        self.giris_istendi.emit(ad, self.parola.text(), hatirla)

    def set_busy(self, mesgul: bool) -> None:
        self._mesgul = mesgul
        for w in (self.giris_adi, self.hatirla, self.kayit_baglantisi, self.cark):
            w.setEnabled(not mesgul)
        for w in (self.parola, self.giris_dugmesi):            # kilitliyken meşguliyet bitse de kapalı kalır
            w.setEnabled(not mesgul and not self.hak_sayaci.kilitli)
        self.bekleme.setVisible(mesgul)
        self.giris_dugmesi.setText("Doğrulanıyor…" if mesgul else "Giriş yap  →")
        if mesgul:
            self.anahtar_seridi.durum_ayarla("dogrulaniyor")
        else:
            self._parola_degisti(self.parola.text())

    def show_error(self, mesaj: str) -> None:
        self.bilgi_etiketi.clear()
        self.hata_etiketi.setText(mesaj)
        self.parola.clear()
        self.anahtar_seridi.durum_ayarla("hata")     # parola temizlendikten sonra: "kilitli"ye dönmesin
        self._titret()
        self.parola.setFocus()

    def login_succeeded(self) -> None:
        self.parola.clear(); self.hata_etiketi.clear(); self.bilgi_etiketi.clear()
        self.anahtar_seridi.durum_ayarla("kilitli")  # çıkışta ekran yeniden kilitli durumda açılır

    def after_register(self, kullanici_adi: str) -> None:
        self.select_other()
        self.giris_adi.setText(kullanici_adi)
        self.parola.clear(); self.hata_etiketi.clear()
        self.bilgi_etiketi.setText("✓ Hesabınız oluşturuldu. Parolanızla giriş yapabilirsiniz.")
        self.parola.setFocus()
