"""Ana ekran (revize: hibrit — Y1 zaman omurgası + Y2 cam çerçeve + altta yüzen mesaj kapsülü).

Yerleşim (kenarlara yapışık şerit/çubuk yok; giriş ekranındaki Oxford mavisi akan zemin tam ekran görünür):
- Üst: solda bukalemun logosu; sağda İzolasyon Denetimi, Ayarlar ve etkin kullanıcı rozeti (⇄ değiştir/çıkış).
- Sol: SOHBETLER — yalnızca kullanıcının üyesi olduğu kanallar (tıklama, tekerlek). Altta OTURUM özeti.
- Orta: yarı saydam cam çerçeve içinde dikey altın zaman omurgası; kendi iletileriniz sağda, karşı tarafınkiler
  solda. Çerçevenin altında ortalanmış, yüzen yazma kapsülü (süre | mesaj | sayaç | Gönder).
- Sağ: tıklanan iletinin şifreli paketi (IV, şifreli metin, HMAC-SHA256, RSA-PSS imza); ✕ ile kapanır.
- Üyesi olunmayan kanallar ana listede yer almaz; yalnızca İzolasyon Denetimi panelinde şifreli (hex) görünür.
- Ayarlar paneli: parola değiştirme, tema, otomatik oturum kilidi, anahtar parmak izi.
- Tek görünümlük ileti: kapsüldeki ① düğmesi. Alıcıda altın çerçeveli mühürlü kart; tıklanınca bellekte çözülür
  (servis o anda şifreli veriyi depoda imha eder). "Okundu · İmha et" ya da sohbetten ayrılmak düz metni
  bellekten ve ekrandan kaldırır; kart "İleti imha edildi" durumuna geçer.
Bütünlük doğrulaması başarısız olan kayıt düz metin üretmeden kırmızı uyarıyla gösterilir. Ekran 5 sn'de bir
yoklanır. Bu ekran şifreleme yapmaz; her şey sohbet denetleyicisinden gelen hazır görünüm nesneleridir.
"""
from PyQt6.QtCore import QEvent, Qt, QTimer, pyqtSignal
from PyQt6.QtWidgets import (
    QApplication, QFrame, QHBoxLayout, QLabel, QLineEdit, QPushButton, QScrollArea, QVBoxLayout,
    QWidget,
)

from app.controllers.chat_controller import (
    DURUM_BUTUNLUK_HATASI, DURUM_IMHA, DURUM_MUHURLU, DURUM_OK, DURUM_TEK_GONDERILDI, MESAJ_MAX,
)

from .animations import AkanZemin, ParlamaEfekti, belirme_animasyonu
from .branding import marka_bileseni
from .overlays import AyarlarPaneli, IzolasyonPaneli, gruplu_iz
from .password_dialog import PasswordDialog
from .theme import avatar_stili, bas_harfler
from .timeline import Balon, MesajKapsulu, OmurgaSatiri, PaketKarti, TekGorunumDugmesi, ZamanOmurgasi
from .widgets import MesajEtiketi, avatar, durum_ver, etiket, temizle

ALT_UYE = "Kanal {kod}  ·  AES-256-CBC + HMAC-SHA256  ·  RSA-PSS imzalı"
YOKLAMA_ARALIGI_MS = 5000
ROZET_STILI = ("background-color: #C2475A; color: #ffffff; border: 2px solid #050E1D; border-radius: 10px;"
               "font-size: 10px; font-weight: 800; min-width: 16px; min-height: 16px; max-height: 16px;"
               "padding: 0 2px;")
BUTUNLUK_METNI = "⚠  Bütünlük hatası — kayıt değiştirilmiş veya imza/MAC doğrulanamadı; mesaj gösterilmiyor."
GOSTERILEN_DURUMLAR = (DURUM_OK, DURUM_BUTUNLUK_HATASI, DURUM_MUHURLU, DURUM_TEK_GONDERILDI, DURUM_IMHA)
GIRDI_OLAYLARI = (QEvent.Type.MouseButtonPress, QEvent.Type.MouseMove, QEvent.Type.KeyPress, QEvent.Type.Wheel)


class SohbetListesi(QWidget):
    """Sol sohbet listesi: tekerlekle bir önceki / sonraki sohbete geçilir."""

    def __init__(self, gecis) -> None:
        super().__init__()
        self._gecis = gecis
        self._birikim = 0
        self.yerlesim = QVBoxLayout(self); self.yerlesim.setContentsMargins(0, 0, 0, 0); self.yerlesim.setSpacing(6)

    def kaydir(self, yon: int) -> None:
        self._gecis(yon)

    def wheelEvent(self, olay) -> None:
        self._birikim += olay.angleDelta().y()
        while abs(self._birikim) >= 120:
            self.kaydir(-1 if self._birikim > 0 else 1)
            self._birikim -= 120 if self._birikim > 0 else -120
        olay.accept()


class ChatView(AkanZemin):
    tema_degisti = pyqtSignal(str)
    oturum_kilitlendi = pyqtSignal()

    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("kok")
        self.denetleyici = None
        self.ray_dugmeleri: dict[str, QPushButton] = {}
        self.rozetler: dict[str, QLabel] = {}
        self._kanallar: dict[str, object] = {}
        self._izole: dict[str, object] = {}
        self._uye_sirasi: list[str] = []
        self._acik = None
        self._surum = None
        self._son_id = None
        # Açılmış tek görünümlük iletilerin düz metni yalnızca burada, bellekte durur (depodaki kopya imha edildi).
        self._acilan_tekler: dict[int, object] = {}

        dis = QVBoxLayout(self); dis.setContentsMargins(28, 18, 28, 20); dis.setSpacing(16)
        dis.addLayout(self._ust_satir())
        govde = QHBoxLayout(); govde.setSpacing(22)
        govde.addLayout(self._sol_sutun())
        govde.addWidget(self._sohbet_cercevesi(), 1)
        govde.addLayout(self._sag_sutun())
        dis.addLayout(govde, 1)

        self.parola_penceresi = PasswordDialog(self)
        self.parola_penceresi.degistir_istendi.connect(self._parola_degistir)
        self.ayarlar_paneli = AyarlarPaneli(self)
        self.ayarlar_paneli.parola_istendi.connect(self._parola_penceresini_ac)
        self.ayarlar_paneli.tema_secildi.connect(self._tema_sec)
        self.ayarlar_paneli.kilit_secildi.connect(self._kilit_sec)
        self.izolasyon_paneli = IzolasyonPaneli(self)
        self.izolasyon_paneli.kanal_secildi.connect(self._izole_kanali_goster)

        self._yoklayici = QTimer(self); self._yoklayici.setInterval(YOKLAMA_ARALIGI_MS)
        self._yoklayici.timeout.connect(self.poll)
        self.kilit_zamanlayici = QTimer(self); self.kilit_zamanlayici.setSingleShot(True)
        self.kilit_zamanlayici.timeout.connect(self._kilitle)
        self._bos_durum("Giriş yapılmadı.")

    # ------------------------------------------------------------------ yerleşim

    def _ust_satir(self) -> QHBoxLayout:
        h = QHBoxLayout(); h.setSpacing(10)
        h.addWidget(marka_bileseni(30))
        h.addStretch(1)
        self.izolasyon_dugmesi = QPushButton("◎  İzolasyon Denetimi"); self.izolasyon_dugmesi.setObjectName("ustDugme")
        self.izolasyon_dugmesi.setToolTip("Üyesi olmadığınız (3. taraf) kanalları yalnızca şifreli görün")
        self.ayarlar_dugmesi = QPushButton("⚙  Ayarlar"); self.ayarlar_dugmesi.setObjectName("ustDugme")
        self.ayarlar_dugmesi.setToolTip("Parola, tema, otomatik oturum kilidi ve anahtar parmak izi")
        for d in (self.izolasyon_dugmesi, self.ayarlar_dugmesi):
            d.setCursor(Qt.CursorShape.PointingHandCursor); h.addWidget(d)
        self.izolasyon_dugmesi.clicked.connect(lambda: self._izolasyonu_ac())
        self.ayarlar_dugmesi.clicked.connect(self._ayarlari_ac)
        h.addSpacing(6)
        cip = QFrame(); cip.setObjectName("kimlikCipi")
        ch = QHBoxLayout(cip); ch.setContentsMargins(6, 4, 6, 4); ch.setSpacing(8)
        self.kimlik_avatari = QLabel(); self.kimlik_avatari.setFixedSize(32, 32)
        self.kimlik_avatari.setAlignment(Qt.AlignmentFlag.AlignCenter)
        ch.addWidget(self.kimlik_avatari)
        kv = QVBoxLayout(); kv.setSpacing(0)
        self.kimlik_etiketi = etiket("", "kimlikAd"); kv.addWidget(self.kimlik_etiketi)
        self.kimlik_alt = etiket("", "kimlik"); kv.addWidget(self.kimlik_alt)
        ch.addLayout(kv)
        self.kullanici_degistir = QPushButton("⇄"); self.kullanici_degistir.setObjectName("ikonDugme")
        self.kullanici_degistir.setToolTip("Kullanıcı değiştir · oturumu kapatır ve giriş ekranına döner")
        self.kullanici_degistir.setCursor(Qt.CursorShape.PointingHandCursor)
        ch.addWidget(self.kullanici_degistir)
        h.addWidget(cip)
        return h

    def _sol_sutun(self) -> QVBoxLayout:
        v = QVBoxLayout(); v.setSpacing(10)
        v.addWidget(etiket("SOHBETLER", "ust"))
        self.sohbet_listesi = SohbetListesi(self._sohbet_kaydir)
        self.sohbet_listesi.setFixedWidth(220)
        self._ray_yerlesim = self.sohbet_listesi.yerlesim
        v.addWidget(self.sohbet_listesi)
        v.addWidget(etiket("Tıklayın ya da tekerlekle geçin", "notMetni", sar=True))
        v.addStretch(1)
        self.oturum_karti = QFrame(); self.oturum_karti.setObjectName("oturumKarti")
        self.oturum_karti.setFixedWidth(220)
        ov = QVBoxLayout(self.oturum_karti); ov.setContentsMargins(16, 12, 16, 14); ov.setSpacing(4)
        ov.addWidget(etiket("OTURUM", "ust"))
        ov.addWidget(etiket("● Anahtarlar yalnızca bellekte", "oturumDurum"))
        self.oturum_kullanici = etiket("", "oturumSatiri"); ov.addWidget(self.oturum_kullanici)
        self.oturum_kilit = etiket("", "oturumSatiri"); ov.addWidget(self.oturum_kilit)
        self.oturum_iz = etiket("", "parmakIzi"); ov.addWidget(self.oturum_iz)
        self.oturum_iz.setToolTip("İmza anahtarınızın (RSA-2048) SHA-256 parmak izi")
        v.addWidget(self.oturum_karti)
        return v

    def _sohbet_cercevesi(self) -> QFrame:
        self.sohbet_cercevesi = QFrame(); self.sohbet_cercevesi.setObjectName("sohbetCercevesi")
        v = QVBoxLayout(self.sohbet_cercevesi); v.setContentsMargins(22, 16, 22, 14); v.setSpacing(8)
        bas = QHBoxLayout(); bas.setSpacing(12)
        self.baslik_avatari = QLabel(); self.baslik_avatari.setFixedSize(42, 42)
        self.baslik_avatari.setAlignment(Qt.AlignmentFlag.AlignCenter)
        bas.addWidget(self.baslik_avatari)
        bv = QVBoxLayout(); bv.setSpacing(1)
        self.baslik = etiket("", "baslikAd"); bv.addWidget(self.baslik)
        self.alt_baslik = etiket("", "baslikAlt"); bv.addWidget(self.alt_baslik)
        bas.addLayout(bv, 1)
        v.addLayout(bas)
        ayrac = QFrame(); ayrac.setObjectName("kartAyraci"); ayrac.setFixedHeight(1); v.addWidget(ayrac)

        self._kaydirma = QScrollArea(); self._kaydirma.setObjectName("omurgaKaydirma")
        self._kaydirma.setWidgetResizable(True)
        self._kaydirma.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.mesaj_alani = ZamanOmurgasi()
        self._mesajlar = self.mesaj_alani.yerlesim
        self._kaydirma.setWidget(self.mesaj_alani)
        self._alta_kaydir = False
        self._kaydirma.verticalScrollBar().rangeChanged.connect(self._aralik_degisti)
        v.addWidget(self._kaydirma, 1)

        self.gonderme_hatasi = etiket("", "hataMetni"); self.gonderme_hatasi.hide()
        self.gonderme_hatasi.setAlignment(Qt.AlignmentFlag.AlignCenter); v.addWidget(self.gonderme_hatasi)
        self.durum_etiketi = MesajEtiketi("bilgiMetni"); self.durum_etiketi.setAlignment(Qt.AlignmentFlag.AlignCenter)
        v.addWidget(self.durum_etiketi)
        v.addLayout(self._kapsul_satiri())
        self.sohbet_cercevesi.installEventFilter(self)
        return self.sohbet_cercevesi

    def _kapsul_satiri(self) -> QHBoxLayout:
        self.mesaj_kutusu = QLineEdit(); self.mesaj_kutusu.setObjectName("kapsulGirdi")
        self.mesaj_kutusu.setMaxLength(MESAJ_MAX)
        self.kapsul = MesajKapsulu(self.mesaj_kutusu)
        self.tek_dugmesi = TekGorunumDugmesi()
        self.tek_dugmesi.setToolTip("Tek görünümlük ileti: alıcı bir kez açar, açtığı anda şifreli veri "
                                    "veritabanından silinir. Bayrak HMAC ve RSA-PSS imzasının kapsamındadır.")
        durum_ver(self.tek_dugmesi, "aktif", False)
        self.tek_dugmesi.toggled.connect(self._tek_mod)
        self.sayac = etiket(f"0 / {MESAJ_MAX}", "kapsulSayac")
        self.gonder_dugmesi = QPushButton("Gönder  ➤"); self.gonder_dugmesi.setObjectName("gonderDugme")
        self.gonder_dugmesi.setCursor(Qt.CursorShape.PointingHandCursor)
        ParlamaEfekti(self.gonder_dugmesi)
        for w in (self.tek_dugmesi, self.mesaj_kutusu, self.sayac, self.gonder_dugmesi):
            self.kapsul.yerlesim.addWidget(w, 1 if w is self.mesaj_kutusu else 0)
        self.mesaj_kutusu.textChanged.connect(lambda t: self.sayac.setText(f"{len(t)} / {MESAJ_MAX}"))
        self.gonder_dugmesi.clicked.connect(self._gonder)
        self.mesaj_kutusu.returnPressed.connect(self._gonder)
        h = QHBoxLayout(); h.addStretch(1); h.addWidget(self.kapsul, 1000); h.addStretch(1)
        return h

    def _sag_sutun(self) -> QVBoxLayout:
        v = QVBoxLayout(); v.setSpacing(10)
        self.paket_ac_dugmesi = QPushButton("◧  Paket kartı"); self.paket_ac_dugmesi.setObjectName("ustDugme")
        self.paket_ac_dugmesi.setCursor(Qt.CursorShape.PointingHandCursor)
        self.paket_ac_dugmesi.setToolTip("Seçili iletinin şifreli paketini göster")
        self.paket_ac_dugmesi.hide()
        self.paket_ac_dugmesi.clicked.connect(self._paketi_ac)
        v.addWidget(self.paket_ac_dugmesi, 0, Qt.AlignmentFlag.AlignRight)
        self.paket_karti = PaketKarti()
        self.paket_karti.kapat_dugmesi.clicked.connect(self._paketi_kapat)
        v.addWidget(self.paket_karti)
        v.addStretch(1)
        return v

    def resizeEvent(self, olay) -> None:
        super().resizeEvent(olay)
        for panel in (getattr(self, "ayarlar_paneli", None), getattr(self, "izolasyon_paneli", None)):
            if panel is not None and panel.isVisible():
                panel.setGeometry(self.rect())

    def _aralik_degisti(self, _en_az: int, en_cok: int) -> None:
        if self._alta_kaydir:
            self._kaydirma.verticalScrollBar().setValue(en_cok)

    # ------------------------------------------------------------------ oturum

    def set_controller(self, denetleyici) -> None:
        self.denetleyici = denetleyici
        k = denetleyici.user
        self.kimlik_etiketi.setText(k.display_name)
        self.kimlik_alt.setText(f"@{k.username}")
        self.kimlik_avatari.setText(bas_harfler(k.display_name))
        self.kimlik_avatari.setStyleSheet(avatar_stili(k.username, 16) + "font-size: 12px;")
        self.oturum_kullanici.setText(f"{k.username} · oturum açık")
        self.oturum_iz.setText("RSA-2048  " + gruplu_iz(denetleyici.key_fingerprints()["imza"]))
        self._tema_uygula(denetleyici.theme)
        self.denetleyici.yukleniyor.connect(self.parola_penceresi.set_busy)
        self.denetleyici.parola_hatali.connect(self.parola_penceresi.show_error)
        self.denetleyici.parola_degisti.connect(self._parola_degisti)
        self.refresh_channels()
        # Hiçbir kanal kendiliğinden açılmaz: açmak okundu sayılır, rozetler kullanıcı görmeden sıfırlanmasın.
        if self._uye_sirasi:
            self._bos_durum("Soldan bir sohbet seçin. Rozetteki sayı okunmamış mesajları gösterir. Üyesi "
                            "olmadığınız kanalları İzolasyon Denetimi'nde yalnızca şifreli görebilirsiniz.")
        else:
            self._bos_durum("Henüz sohbet edebileceğiniz başka kullanıcı yok. Yeni bir kullanıcı kayıt "
                            "olduğunda sizinle otomatik olarak şifreli bir kanal açılır.")
        self._yoklayici.start()
        QApplication.instance().installEventFilter(self)
        self.kilidi_kur()

    def clear(self) -> None:
        """Kullanıcı değiştirilirken: oturum kapatılır, önceki kullanıcıya ait her metin ekrandan silinir."""
        self._yoklayici.stop()
        self.kilit_zamanlayici.stop()
        QApplication.instance().removeEventFilter(self)
        self.parola_penceresi.reject()
        self.ayarlar_paneli.kapat(); self.izolasyon_paneli.kapat()
        if self.denetleyici is not None:
            for sinyal in (self.denetleyici.yukleniyor, self.denetleyici.parola_hatali, self.denetleyici.parola_degisti):
                sinyal.disconnect()
            self.denetleyici.close()
        self.denetleyici = None
        temizle(self._ray_yerlesim)
        self.ray_dugmeleri.clear(); self.rozetler.clear(); self._kanallar.clear(); self._izole.clear()
        self._uye_sirasi.clear(); self._acik = None; self._surum = None; self._son_id = None
        self._acilan_tekler.clear()                   # açılmış tek görünümlük metinler bellekten bırakılır
        self.tek_dugmesi.setChecked(False)
        self.izolasyon_paneli.kanallari_yukle([])
        self.kimlik_etiketi.clear(); self.kimlik_alt.clear(); self.kimlik_avatari.clear()
        self.oturum_kullanici.clear(); self.oturum_kilit.clear(); self.oturum_iz.clear()
        self.mesaj_kutusu.clear()
        self._tema_uygula("koyu")
        self._bos_durum("Giriş yapılmadı.")

    def oturum_karti_metni(self) -> str:
        return "\n".join(e.text() for e in self.oturum_karti.findChildren(QLabel))

    # ------------------------------------------------------------------ otomatik oturum kilidi

    def kilidi_kur(self) -> None:
        dakika = self.denetleyici.lock_minutes if self.denetleyici is not None else 0
        self.oturum_kilit.setText(f"Otomatik kilit · {dakika} dk" if dakika else "Otomatik kilit · Kapalı")
        if dakika:
            self.kilit_zamanlayici.setInterval(dakika * 60_000)
            self.kilit_zamanlayici.start()
        else:
            self.kilit_zamanlayici.stop()

    def eventFilter(self, nesne, olay) -> bool:
        if nesne is self.sohbet_cercevesi and olay.type() == QEvent.Type.Resize:
            # Kapsül çerçeve kenarlarına yapışmaz: her iki yanda en az 60 px boşlukla ortada yüzer.
            self.kapsul.setMaximumWidth(max(320, min(820, olay.size().width() - 80)))
            return False
        # Uygulamadaki her fare/klavye hareketi hareketsizlik sayacını baştan başlatır.
        if olay.type() in GIRDI_OLAYLARI and self.kilit_zamanlayici.isActive():
            self.kilit_zamanlayici.start()
        return False

    def _kilitle(self) -> None:
        if self.denetleyici is not None:
            self.oturum_kilitlendi.emit()

    # ------------------------------------------------------------------ sohbet listesi

    def refresh_channels(self) -> None:
        temizle(self._ray_yerlesim)
        self.ray_dugmeleri.clear(); self.rozetler.clear(); self._kanallar.clear(); self._izole.clear()
        self._uye_sirasi = []
        for kanal in self.denetleyici.channels():
            if kanal.is_member:
                self._ray_yerlesim.addWidget(self._sohbet_ogesi(kanal))
                self._kanallar[kanal.code] = kanal
                self._uye_sirasi.append(kanal.code)
            else:
                self._izole[kanal.code] = kanal
        self.izolasyon_dugmesi.setText(f"◎  İzolasyon Denetimi  ·  {len(self._izole)}")
        self.refresh_badges()

    @property
    def izolasyon_sayisi(self) -> int:
        return len(self._izole)

    def refresh_badges(self) -> None:
        sayilar = self.denetleyici.unread_counts()
        for kod, rozet in self.rozetler.items():
            n = sayilar.get(self._kanallar[kod].id, 0)
            rozet.setText(str(n) if n < 100 else "99+")
            rozet.setVisible(n > 0)

    def _sohbet_ogesi(self, kanal) -> QPushButton:
        d = QPushButton(); d.setObjectName("sohbetOgesi")
        d.setProperty("uye", True)
        d.setCursor(Qt.CursorShape.PointingHandCursor)
        d.setToolTip(f"{kanal.other_display_name} · kanal {kanal.code}")
        h = QHBoxLayout(d); h.setContentsMargins(8, 6, 10, 6); h.setSpacing(10)
        av = avatar(kanal.other_username, kanal.other_display_name, 38)
        h.addWidget(av)
        v = QVBoxLayout(); v.setSpacing(0)
        ad = etiket(kanal.other_display_name, "sohbetAd"); v.addWidget(ad)
        alt = etiket(f"@{kanal.other_username}", "sohbetAlt"); v.addWidget(alt)
        h.addLayout(v, 1)
        rozet = QLabel(""); rozet.setObjectName("rozetSayi"); rozet.setStyleSheet(ROZET_STILI)
        rozet.setAlignment(Qt.AlignmentFlag.AlignCenter); rozet.hide(); rozet.setToolTip("Okunmamış mesaj")
        h.addWidget(rozet)
        for w in (av, ad, alt, rozet):
            w.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        d.setFixedHeight(58)
        d.clicked.connect(lambda _=False, kod=kanal.code: self.open_channel_by_code(kod))
        self.ray_dugmeleri[kanal.code] = d
        self.rozetler[kanal.code] = rozet
        return d

    def _sohbet_kaydir(self, yon: int) -> None:
        if not self._uye_sirasi:
            return
        if self._acik is None or self._acik.code not in self._uye_sirasi:
            hedef = 0 if yon > 0 else len(self._uye_sirasi) - 1
        else:
            hedef = max(0, min(len(self._uye_sirasi) - 1, self._uye_sirasi.index(self._acik.code) + yon))
        if self._acik is None or self._uye_sirasi[hedef] != self._acik.code:
            self.open_channel_by_code(self._uye_sirasi[hedef])

    # ------------------------------------------------------------------ kanal görüntüleme

    def open_channel_by_code(self, kod: str) -> None:
        if kod in self._izole:                       # 3. taraf kanalı: yalnızca İzolasyon Denetimi panelinde
            self._izolasyonu_ac(kod)
            return
        kanal = self._kanallar[kod]
        self._acilan_tekler.clear()                   # sohbetten ayrılmak açılmış tek görünümlük iletiyi imha eder
        self._acik = kanal
        self._son_id = None
        for k, d in self.ray_dugmeleri.items():
            durum_ver(d, "secili", k == kod)
        self.gonderme_hatasi.hide(); self.durum_etiketi.clear()
        self.baslik.setText(kanal.other_display_name)
        self.alt_baslik.setText(ALT_UYE.format(kod=kanal.code))
        self.baslik_avatari.setText(bas_harfler(kanal.other_display_name))
        self.baslik_avatari.setStyleSheet(avatar_stili(kanal.other_username, 21) + "font-size: 15px;"
                                          "border: 2px solid #D4AF37;")
        self.baslik_avatari.show()
        for w in (self.mesaj_kutusu, self.gonder_dugmesi, self.tek_dugmesi):
            w.setEnabled(True)
        self.mesaj_kutusu.setPlaceholderText("Şifreli ileti yazın… (gönderilmeden önce AES-256 ile şifrelenir)")
        self.paket_karti.temizle()
        self.mesaj_alani.secili_id = None
        self._mesajlari_yukle()
        self.mesaj_kutusu.setFocus()

    def _mesajlari_yukle(self) -> None:
        kanal = self._acik
        mesajlar = self.denetleyici.messages(kanal.id)
        onceki_son = self._son_id
        temizle(self._mesajlar)
        if not mesajlar:
            bos = etiket("Henüz mesaj yok. İlk mesaj AES-256-CBC ile şifrelenir, HMAC-SHA256 ve RSA-PSS "
                         "imzasıyla korunur.", "bosMetin", sar=True)
            bos.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self._mesajlar.addWidget(bos)
        for m in mesajlar:
            if m.status not in GOSTERILEN_DURUMLAR:
                continue
            satir = self._satir(m)
            self._mesajlar.addWidget(satir)
            satir.show()
            if onceki_son is not None and m.id > onceki_son:
                belirme_animasyonu(satir, 420, 0.0)          # yeni ileti omurgaya yumuşakça eklenir
        self._mesajlar.addStretch(1)
        self.mesaj_alani.genislikleri_ayarla()
        self._son_id = max((m.id for m in mesajlar), default=0)
        if self.paket_karti.mesaj_id is not None and all(m.id != self.paket_karti.mesaj_id for m in mesajlar):
            self.paket_karti.temizle(); self.mesaj_alani.secili_id = None
        self._secimi_isaretle()
        self._surum = self.denetleyici.revision(kanal.id)
        self.refresh_badges()
        self._alta_kaydir = True
        self._kaydirma.verticalScrollBar().setValue(self._kaydirma.verticalScrollBar().maximum())

    @staticmethod
    def _metin_etiketi(balon: Balon, metin: str) -> QLabel:
        e = etiket(metin, "balonMetin", sar=True)
        e.setTextFormat(Qt.TextFormat.PlainText)                      # mesaj HTML olarak yorumlanmaz
        balon.metin_etiketi = e                                       # genişlik omurga yarısına göre ayarlanır
        return e

    def _satir(self, m) -> OmurgaSatiri:
        acilan = self._acilan_tekler.get(m.id)
        if acilan is not None:
            balon = Balon(m, "acilanTek")
            bv = QVBoxLayout(balon); bv.setContentsMargins(16, 10, 16, 10); bv.setSpacing(5)
            bv.addWidget(etiket("①  TEK GÖRÜNÜMLÜK · YALNIZCA BELLEKTE", "tekUst", sar=True))
            bv.addWidget(self._metin_etiketi(balon, acilan.text))
            bv.addWidget(etiket("Şifreli veri veritabanından silindi; kapatınca bu metin de ekrandan kalkar.", "notMetni",
                                sar=True))
            balon.imha_dugmesi = QPushButton("Okundu · İmha et"); balon.imha_dugmesi.setObjectName("imhaDugme")
            balon.imha_dugmesi.setCursor(Qt.CursorShape.PointingHandCursor)
            balon.imha_dugmesi.clicked.connect(lambda _=False, i=m.id: self._tek_imha(i))
            bv.addWidget(balon.imha_dugmesi, 0, Qt.AlignmentFlag.AlignLeft)
        elif m.status == DURUM_MUHURLU:
            balon = Balon(m, "muhurluKart")
            balon.setToolTip("Tıklayın: ileti bellekte çözülür ve şifreli verisi veritabanından kalıcı olarak silinir")
            bv = QVBoxLayout(balon); bv.setContentsMargins(16, 11, 16, 11); bv.setSpacing(3)
            bv.addWidget(etiket("🔒  Tek Görünümlük Şifreli İleti", "tekBaslik", sar=True))
            alt = etiket("Açmak için tıklayın · yalnızca bir kez görüntülenir", "tekAlt", sar=True)
            balon.metin_etiketi = alt                                 # genişliği balonla birlikte ayarlanır
            bv.addWidget(alt)
        elif m.status == DURUM_TEK_GONDERILDI:
            balon = Balon(m, "tekGonderildi")
            bv = QVBoxLayout(balon); bv.setContentsMargins(14, 9, 14, 9); bv.setSpacing(2)
            bv.addWidget(etiket("①  Tek görünümlük ileti gönderildi", "tekBaslik", sar=True))
            bv.addWidget(etiket("Alıcı açtığında imha edilecek", "tekAlt", sar=True))
        elif m.status == DURUM_IMHA:
            balon = Balon(m, "imhaKarti")
            bv = QVBoxLayout(balon); bv.setContentsMargins(14, 9, 14, 9); bv.setSpacing(2)
            bv.addWidget(etiket("⊘  İleti imha edildi · Şifreli veri silindi", "imhaMetni"))
        else:
            balon = self._normal_balon(m)
        for e in balon.findChildren(QLabel):
            e.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        balon.tiklandi.connect(self._balon_tiklandi)
        return OmurgaSatiri(m, balon, m.is_own)

    def _normal_balon(self, m) -> Balon:
        dogru = m.status == DURUM_OK
        balon = Balon(m, ("balonKendi" if m.is_own else "balonKarsi") if dogru else "butunlukHatasi")
        bv = QVBoxLayout(balon); bv.setContentsMargins(14, 9, 14, 8); bv.setSpacing(3)
        if dogru:
            bv.addWidget(self._metin_etiketi(balon, m.text))
            meta = etiket("✓ PSS  ·  ✓ HMAC", "balonSaat")
            meta.setToolTip("RSA-PSS imzası ve HMAC-SHA256 doğrulandı, AES-256-CBC ile çözüldü")
            bv.addWidget(meta)
        else:
            bv.addWidget(etiket(f"{m.sender_display_name}", "kanitBaslik"))
            hata = etiket(BUTUNLUK_METNI, "butunlukMetni", sar=True)
            balon.metin_etiketi = hata                                # genişliği balonla birlikte ayarlanır
            bv.addWidget(hata)
        return balon

    # ------------------------------------------------------------------ tek görünümlük ileti

    def _tek_mod(self, acik: bool) -> None:
        durum_ver(self.tek_dugmesi, "aktif", acik)
        self.kapsul.tek_mod_ayarla(acik)
        if self._acik is not None:
            self.mesaj_kutusu.setPlaceholderText(
                "Tek görünümlük ileti… (alıcı bir kez açar, sonra şifreli veri silinir)" if acik else
                "Şifreli ileti yazın… (gönderilmeden önce AES-256 ile şifrelenir)")

    def _balon_tiklandi(self, m) -> None:
        if m.status == DURUM_MUHURLU and m.id not in self._acilan_tekler:
            self._tek_ac(m)
            return
        self._paket_goster(m)

    def _tek_ac(self, m) -> None:
        gorunum, hata = self.denetleyici.open_view_once(m.id)
        if hata:
            self.gonderme_hatasi.setText("✗ " + hata); self.gonderme_hatasi.show()
        elif gorunum.status != DURUM_OK:
            self.gonderme_hatasi.setText(BUTUNLUK_METNI); self.gonderme_hatasi.show()
        else:
            self.gonderme_hatasi.hide()
            self._acilan_tekler[m.id] = gorunum
        self._mesajlari_yukle()
        satir = next((s for s in self.mesaj_alani.satirlar() if s.mesaj.id == m.id), None)
        if satir is not None:
            self._paket_goster(satir.mesaj)

    def _tek_imha(self, mesaj_id: int) -> None:
        """Okundu · İmha et: düz metin bellekten ve ekrandan kalkar (depodaki şifreli veri açılışta silinmişti)."""
        self._acilan_tekler.pop(mesaj_id, None)
        self._mesajlari_yukle()
        self.durum_etiketi.setText("⊘ İleti imha edildi; düz metin bellekten silindi.")

    # ------------------------------------------------------------------ paket kartı

    def _paket_goster(self, m) -> None:
        self.paket_karti.goster(m)
        self.mesaj_alani.secili_id = m.id
        self._secimi_isaretle()
        self._paketi_ac()

    def _secimi_isaretle(self) -> None:
        for s in self.mesaj_alani.satirlar():
            durum_ver(s.balon, "secili", s.mesaj.id == self.mesaj_alani.secili_id)
        self.mesaj_alani.update()

    def _paketi_kapat(self) -> None:
        self.paket_karti.hide(); self.paket_ac_dugmesi.show()

    def _paketi_ac(self) -> None:
        if not self.paket_karti.isVisible():
            self.paket_karti.show(); self.paket_ac_dugmesi.hide()
            belirme_animasyonu(self.paket_karti, 260, 0.0)

    # ------------------------------------------------------------------ İzolasyon Denetimi

    def _izolasyonu_ac(self, kod: str | None = None) -> None:
        if self.denetleyici is None:
            return
        kanallar = list(self._izole.values())
        self.izolasyon_paneli.kanallari_yukle(kanallar)
        self.izolasyon_paneli.ac()
        hedef = kod or (kanallar[0].code if kanallar else None)
        if hedef is not None:
            self._izole_kanali_goster(hedef)

    def _izole_kanali_goster(self, kod: str) -> None:
        kanal = self._izole[kod]
        # Servis üye olmayan okuyucu için anahtar açmayı denemez; yalnızca şifreli alanları döndürür.
        self.izolasyon_paneli.kayitlari_goster(kanal, self.denetleyici.messages(kanal.id))

    # ------------------------------------------------------------------ gönderme

    def _gonder(self) -> None:
        if self._acik is None or self.denetleyici is None:
            return
        metin = self.mesaj_kutusu.text()
        if not metin.strip():
            return
        hata = self.denetleyici.send(self._acik.id, metin, tek_gorunum=self.tek_dugmesi.isChecked())
        if hata:
            self.gonderme_hatasi.setText("✗ " + hata); self.gonderme_hatasi.show()
            return
        self.gonderme_hatasi.hide()
        self.mesaj_kutusu.clear()
        self.tek_dugmesi.setChecked(False)            # her gönderimden sonra normal moda dönülür
        self.kapsul.gonderildi()
        self._mesajlari_yukle()
        kendi = [s for s in self.mesaj_alani.satirlar() if s.kendi]
        if kendi:                                    # gönderilen iletinin şifreli paketi hemen kartta
            self._paket_goster(kendi[-1].mesaj)

    def _bos_durum(self, metin: str) -> None:
        temizle(self._mesajlar)
        self.baslik.clear(); self.alt_baslik.clear(); self.baslik_avatari.hide()
        bos = etiket(metin, "bosMetin", sar=True); bos.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._mesajlar.addStretch(1); self._mesajlar.addWidget(bos); self._mesajlar.addStretch(1)
        self.paket_karti.temizle(); self.mesaj_alani.secili_id = None
        for w in (self.mesaj_kutusu, self.gonder_dugmesi, self.tek_dugmesi):
            w.setEnabled(False)
        self.mesaj_kutusu.setPlaceholderText("Soldan bir sohbet seçin")

    # ------------------------------------------------------------------ yoklama

    def poll(self) -> None:
        """Periyodik yoklama: rozetleri tazeler; açık kanalda yeni mesaj varsa ya da süreli bir mesajın
        süresi dolduysa kanalı yeniden okur (yalnızca değişiklik olduğunda: gereksiz doğrulama yapılmaz)."""
        if self.denetleyici is None:
            return
        try:
            self.refresh_badges()
            if self._acik is not None and self.denetleyici.revision(self._acik.id) != self._surum:
                self._mesajlari_yukle()
        except Exception:   # noqa: BLE001 — geçici veritabanı sorunu yoklamayı/arayüzü çökertmesin
            pass

    # ------------------------------------------------------------------ ayarlar

    def _ayarlari_ac(self) -> None:
        if self.denetleyici is None:
            return
        d = self.denetleyici
        self.ayarlar_paneli.yukle(d.theme, d.lock_minutes, d.key_fingerprints())
        self.ayarlar_paneli.ac()

    def _secimleri_tazele(self) -> None:
        d = self.denetleyici
        self.ayarlar_paneli.secimleri_goster(d.theme, d.lock_minutes)

    def _tema_uygula(self, tema: str) -> None:
        acik = tema == "acik"
        self.zemin_paleti(acik)
        self.mesaj_alani.acik_tema = acik; self.kapsul.acik_tema = acik
        self.mesaj_alani.update(); self.kapsul.update()

    def _tema_sec(self, tema: str) -> None:
        if self.denetleyici is None or self.denetleyici.set_theme(tema) is not None:
            return
        self._tema_uygula(tema)
        self.tema_degisti.emit(tema)
        self._secimleri_tazele()

    def _kilit_sec(self, dakika: int) -> None:
        if self.denetleyici is None:
            return
        self.denetleyici.set_lock_minutes(dakika)
        self.kilidi_kur()
        self._secimleri_tazele()

    # ------------------------------------------------------------------ parola

    def _parola_penceresini_ac(self) -> None:
        if self.denetleyici is not None:
            self.parola_penceresi.open()
            self.parola_penceresi.mevcut.setFocus()

    def _parola_degistir(self, mevcut: str, yeni: str, tekrar: str) -> None:
        if self.denetleyici is not None:
            self.denetleyici.change_password(mevcut, yeni, tekrar)

    def _parola_degisti(self) -> None:
        self.parola_penceresi.accept()
        self.durum_etiketi.setText("✓ Parolanız değiştirildi; gizli anahtarlarınız yeni parolayla yeniden şifrelendi.")
