"""Giriş ve kayıt denetleyicisi: arayüz ile hesap servisi arasındaki köprü.

Arayüz yalnızca bu sınıfın metotlarını çağırır ve sinyallerini dinler; şifreleme yapmaz, servise doğrudan
erişmez. Arayüzdeki canlı kural uyarıları kullanıcıya kolaylık içindir: kurallar burada ve serviste yeniden
denetlenir. Uzun işlemler çalıştırıcıya (QThread) verilir, böylece pencere donmaz.
"""
import logging

from PyQt6.QtCore import QObject, pyqtSignal

from app.common.remembered_accounts import RememberedAccounts
from app.services import account_service as hesap
from app.services.errors import ServiceError

# Arayüzdeki canlı kural göstergeleri aynı kuralları kullansın diye servisten yeniden dışa verilir.
KULLANICI_ADI_KURALI = hesap.KULLANICI_ADI_KURALI
PAROLA_MIN, PAROLA_MAX, GORUNEN_AD_MAX = hesap.PAROLA_MIN, hesap.PAROLA_MAX, hesap.GORUNEN_AD_MAX

BEKLENMEYEN_HATA = "Beklenmeyen bir hata oluştu. Ayrıntı log dosyasına yazıldı; veritabanının çalıştığını kontrol edin."

# Kayıt adımı -> (kullanıcıya gösterilen metin, yüzde). Yüzdeler adımların yaklaşık süresine göre seçildi.
KAYIT_ADIMLARI = {
    hesap.ADIM_SARMALAMA_ANAHTARI: ("RSA-2048 sarmalama anahtarı üretiliyor (Miller-Rabin, 40 tur)…", 5),
    hesap.ADIM_IMZA_ANAHTARI: ("RSA-2048 imza anahtarı üretiliyor…", 35),
    hesap.ADIM_PAROLA: ("Parola PBKDF2-HMAC-SHA256 ile türetiliyor…", 65),
    hesap.ADIM_KANALLAR: ("Kanallar açılıyor, kanal anahtarları RSA-OAEP ile sarmalanıyor…", 85),
    hesap.ADIM_TAMAM: ("Hesap hazır.", 100),
}


class AuthController(QObject):
    yukleniyor = pyqtSignal(bool)
    giris_basarili = pyqtSignal(object)          # Session
    giris_hatali = pyqtSignal(str)
    kayit_ilerleme = pyqtSignal(str, int)
    kayit_basarili = pyqtSignal(str, str)        # giriş adı, görünen ad
    kayit_hatali = pyqtSignal(str)
    giris_durumu = pyqtSignal(object)            # LoginStatus: kalan hak / kilit süresi (giriş ekranı sayacı)

    def __init__(self, hesaplar: hesap.AccountService, hatirlanan: RememberedAccounts, calistirici,
                 log: logging.Logger) -> None:
        super().__init__()
        self._hesaplar = hesaplar
        self._hatirlanan = hatirlanan
        self._calistirici = calistirici
        self._log = log
        self._mesgul = False

    # --- Hatırlanan hesaplar ---

    def remembered(self):
        return self._hatirlanan.all()

    def forget(self, kullanici_adi: str) -> None:
        self._hatirlanan.forget(kullanici_adi)

    # --- Giriş ---

    def login_status(self, kullanici_adi: str) -> hesap.LoginStatus:
        """Hızlı veritabanı sorgusu (PBKDF2 yok). Hata olursa sayaç tam görünür; kilit yine serviste uygulanır."""
        try:
            return self._hesaplar.login_status(kullanici_adi)
        except Exception as hata:   # noqa: BLE001
            self._log.error("giris durumu okunamadi tur=%s", type(hata).__name__)
            return hesap.LoginStatus(remaining=hesap.KILIT_ESIGI)

    def login(self, kullanici_adi: str, parola: str, remember: bool) -> None:
        if self._mesgul:
            return
        kullanici_adi = (kullanici_adi or "").strip()
        self._basla()

        def basarili(oturum):
            if remember:
                self._hatirlanan.remember(oturum.user.username, oturum.user.display_name)
            self._bitir()
            self.giris_basarili.emit(oturum)

        def hatali(hata):
            self._bitir()
            self.giris_hatali.emit(self._mesaj(hata))
            self.giris_durumu.emit(self.login_status(kullanici_adi))

        self._calistirici.run(lambda bildir: self._hesaplar.login(kullanici_adi, parola), basarili, hatali)

    # --- Kayıt ---

    def register(self, kullanici_adi: str, gorunen_ad: str, parola: str, parola_tekrar: str) -> None:
        if self._mesgul:
            return
        kullanici_adi = (kullanici_adi or "").strip()
        try:   # hızlı kurallar iş parçacığı açılmadan denetlenir: hata anında gösterilir
            self._hesaplar.validate_username(kullanici_adi)
            self._hesaplar.validate_display_name(gorunen_ad)
            self._hesaplar.validate_password(parola)
        except ServiceError as hata:
            self.kayit_hatali.emit(str(hata))
            return
        if parola != parola_tekrar:
            self.kayit_hatali.emit("Parolalar eşleşmiyor.")
            return
        self._basla()

        def ilerleme(adim):
            metin, yuzde = KAYIT_ADIMLARI.get(adim, ("İşleniyor…", 0))
            self.kayit_ilerleme.emit(metin, yuzde)

        def basarili(kullanici):
            self._bitir()
            self.kayit_basarili.emit(kullanici.username, kullanici.display_name)

        def hatali(hata):
            self._bitir()
            self.kayit_hatali.emit(self._mesaj(hata))

        self._calistirici.run(
            lambda bildir: self._hesaplar.register(kullanici_adi, gorunen_ad, parola, ilerleme=bildir),
            basarili, hatali, ilerleme)

    # --- Yardımcılar ---

    def _basla(self) -> None:
        self._mesgul = True
        self.yukleniyor.emit(True)

    def _bitir(self) -> None:
        self._mesgul = False
        self.yukleniyor.emit(False)

    def _mesaj(self, hata: Exception) -> str:
        """Servis hataları zaten kullanıcıya uygun metindir. Diğerlerinin iç ayrıntısı ekrana sızdırılmaz;
        loga da yalnızca hata türü yazılır (mesaj gövdesi gizli veri içerebilir)."""
        if isinstance(hata, ServiceError):
            return str(hata)
        self._log.error("beklenmeyen hata tur=%s", type(hata).__name__)
        return BEKLENMEYEN_HATA
