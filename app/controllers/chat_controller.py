"""Sohbet denetleyicisi: bir oturum boyunca kanal listesi, mesaj okuma/gönderme ve hesap ayarları
(okunmamış sayacı, tek görünümlük ileti, tema, parola değiştirme, oturum kilidi tercihi, anahtar parmak izleri).

Şifreleme, imza ve doğrulama servislerde yapılır; arayüz yalnızca hazır görünüm nesnelerini
(ChannelView / MessageView) gösterir. Üyesi olunmayan kanalda servis zaten anahtar açmayı denemez ve yalnızca
şifreli alanları döndürür. Parola değiştirme iki PBKDF2 türetimi içerdiği için (~4 sn) arka planda çalışır.
"""
import logging

from PyQt6.QtCore import QObject, pyqtSignal

from app.common.preferences import Preferences
from app.services.account_service import TEMA_ACIK, TEMA_KOYU, AccountService, Session
from app.services.errors import ServiceError
from app.services.messaging_service import (  # noqa: F401 — arayüz durum sabitlerini buradan alır
    DURUM_BUTUNLUK_HATASI, DURUM_IMHA, DURUM_MUHURLU, DURUM_OK, DURUM_SIFRELI, DURUM_TEK_GONDERILDI, MESAJ_MAX,
    MessagingService,
)

GONDERME_HATASI = "Mesaj gönderilemedi. Ayrıntı log dosyasına yazıldı."
BEKLENMEYEN_HATA = "Beklenmeyen bir hata oluştu. Ayrıntı log dosyasına yazıldı."


class ChatController(QObject):
    yukleniyor = pyqtSignal(bool)
    parola_degisti = pyqtSignal()
    parola_hatali = pyqtSignal(str)

    def __init__(self, mesajlasma: MessagingService, hesaplar: AccountService, oturum: Session, calistirici,
                 log: logging.Logger, tercihler: Preferences | None = None) -> None:
        super().__init__()
        # Tercih deposu verilmezse bellekte tutulur (testler kullanıcı profiline dosya yazmaz).
        self._tercihler = tercihler if tercihler is not None else Preferences(None)
        self._mesajlasma = mesajlasma
        self._hesaplar = hesaplar
        self.session = oturum
        self._calistirici = calistirici
        self._log = log
        self._mesgul = False

    @property
    def user(self):
        return self.session.user

    # --- Kanallar ve mesajlar ---

    def channels(self):
        """Önce kullanıcının üyesi olduğu kanallar, sonra yalnızca şifreli görebildiği kanallar."""
        kanallar = self._mesajlasma.list_all_channels(self.session)
        return sorted(kanallar, key=lambda k: (not k.is_member, k.code))

    def member_channels(self):
        """Sol sohbet listesi: yalnızca kullanıcının üyesi olduğu kanallar."""
        return [k for k in self.channels() if k.is_member]

    def isolated_channels(self):
        """İzolasyon Denetimi: üyesi olunmayan (3. taraf) kanallar; yalnızca şifreli görülür."""
        return [k for k in self.channels() if not k.is_member]

    def messages(self, kanal_id: int):
        return self._mesajlasma.read_channel(self.session, kanal_id)

    def unread_counts(self) -> dict[int, int]:
        return self._mesajlasma.unread_counts(self.session)

    def revision(self, kanal_id: int):
        return self._mesajlasma.channel_revision(kanal_id)

    def send(self, kanal_id: int, metin: str, tek_gorunum: bool = False) -> str | None:
        """Başarılıysa None, değilse kullanıcıya gösterilecek hata metni döner."""
        try:
            self._mesajlasma.send_message(self.session, kanal_id, metin, tek_gorunum=tek_gorunum)
        except ServiceError as hata:
            return str(hata)
        except Exception as hata:   # noqa: BLE001
            self._log.error("mesaj gonderilemedi tur=%s", type(hata).__name__)
            return GONDERME_HATASI
        return None

    def open_view_once(self, mesaj_id: int):
        """Tek görünümlük iletiyi açar (ve depoda imha eder). Dönen: (görünüm, None) ya da (None, hata metni)."""
        try:
            return self._mesajlasma.open_view_once(self.session, mesaj_id), None
        except ServiceError as hata:
            return None, str(hata)
        except Exception as hata:   # noqa: BLE001
            self._log.error("tek gorunumluk ileti acilamadi tur=%s", type(hata).__name__)
            return None, BEKLENMEYEN_HATA

    # --- Tema ---

    @property
    def theme(self) -> str:
        return self.session.user.theme

    def toggle_theme(self) -> str | None:
        return self.set_theme(TEMA_KOYU if self.theme == TEMA_ACIK else TEMA_ACIK)

    def set_theme(self, tema: str) -> str | None:
        try:
            self._hesaplar.set_theme(self.session, tema)
        except ServiceError as hata:
            return str(hata)
        return None

    # --- Cihaz tercihleri ve anahtar parmak izleri ---

    @property
    def lock_minutes(self) -> int:
        return self._tercihler.lock_minutes(self.user.username)

    def set_lock_minutes(self, dakika: int) -> None:
        self._tercihler.set_lock_minutes(self.user.username, dakika)

    def key_fingerprints(self) -> dict[str, str]:
        return self._hesaplar.key_fingerprints(self.session)

    # --- Parola değiştirme ---

    def change_password(self, mevcut: str, yeni: str, yeni_tekrar: str) -> None:
        if self._mesgul:
            return
        self._mesgul = True
        self.yukleniyor.emit(True)

        def bitti(_sonuc):
            self._mesgul = False
            self.yukleniyor.emit(False)
            self.parola_degisti.emit()

        def hatali(hata):
            self._mesgul = False
            self.yukleniyor.emit(False)
            if isinstance(hata, ServiceError):
                self.parola_hatali.emit(str(hata))
            else:
                self._log.error("parola degistirilemedi tur=%s", type(hata).__name__)
                self.parola_hatali.emit(BEKLENMEYEN_HATA)

        self._calistirici.run(
            lambda bildir: self._hesaplar.change_password(self.session, mevcut, yeni, yeni_tekrar), bitti, hatali)

    def close(self) -> None:
        """Kullanıcı değiştirilince oturumdaki gizli anahtar ve kanal anahtarı referansları bırakılır."""
        self.session.close()
