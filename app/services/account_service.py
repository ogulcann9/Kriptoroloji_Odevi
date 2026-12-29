"""Hesap servisi: kayıt (anahtar üretimi + kanal ve kanal anahtarı dağıtımı) ve giriş.

Kayıt akışı (rehber 2.2):
  1. Girdiler denetlenir (kullanıcı adı ASCII kuralı, görünen ad, parola uzunluğu).
  2. İki ayrı RSA-2048 anahtar çifti üretilir: sarmalama (OAEP) ve imza (PSS) – anahtar ayrımı.
  3. Paroladan kimlik bilgileri türetilir; gizli anahtarlar bağlam etiketiyle şifrelenir.
  4. TEK veritabanı işleminde: kullanıcı satırı yazılır, mevcut her kullanıcıyla yeni kanal açılır,
     64 baytlık rastgele kanal anahtarı YALNIZCA iki üyenin açık anahtarıyla ayrı ayrı sarmalanır.
     Herhangi bir adım başarısız olursa hepsi geri alınır.
"""
import dataclasses
import logging
import math
import re
import unicodedata
from dataclasses import dataclass, field
from datetime import datetime, timezone

from app.crypto_engine.errors import IntegrityError
from app.crypto_engine.interfaces import ICryptoEngine, PrivateKey
from app.storage.database import Database
from app.storage.repositories import (
    ChannelKeyRepository, ChannelRepository, LoginGuardRepository, NewUser, UserRecord, UserRepository,
)

from .errors import AccountLockedError, AuthenticationError, KeyIntegrityError, ValidationError
from .keystore import KeyStore

KULLANICI_ADI_KURALI = re.compile(r"^[a-z0-9_]{3,20}$")   # ASCII: Türkçe I/ı büyük-küçük harf tuzağını önler
PAROLA_MIN, PAROLA_MAX = 8, 128
GORUNEN_AD_MAX = 50
KANAL_ANAHTARI_BOYU = 64        # ilk 32 bayt AES-256 anahtarı, son 32 bayt HMAC-SHA256 anahtarı
TUZ_BOYU = 16

# Giriş kilidi: art arda KILIT_ESIGI hatalı denemede hesap KILIT_SURESI saniye kilitlenir. Kilitliyken parola
# hiç denenmez; böylece çevrim içi parola tahmini (brute force) dakikada en fazla birkaç denemeyle sınırlanır.
KILIT_ESIGI = 3
KILIT_SURESI = 10 * 60
HATA_PENCERESI = 10 * 60   # son hatadan bu kadar sn sonra sayaç kendiliğinden sıfırlanır (kayan pencere)

KILIT_MESAJI = ("Çok fazla hatalı deneme yapıldı. Güvenlik için bu hesapla giriş {dakika} dakika boyunca "
               "engellendi.")


@dataclass(frozen=True)
class LoginStatus:
    """Giriş ekranındaki sayaç için: kalan hak ve (kilitliyse) kilidin bitmesine kalan saniye."""
    remaining: int
    maximum: int = KILIT_ESIGI
    lock_seconds: int = 0

    @property
    def locked(self) -> bool:
        return self.lock_seconds > 0


TEMA_ACIK, TEMA_KOYU = "acik", "koyu"
TEMALAR = (TEMA_ACIK, TEMA_KOYU)

# Kayıt adımları: arayüz uzun süren kaydı (~3-4 sn) gerçek ilerlemeyle gösterebilsin diye bildirilir.
ADIM_SARMALAMA_ANAHTARI = "rsa_sarmalama"
ADIM_IMZA_ANAHTARI = "rsa_imza"
ADIM_PAROLA = "pbkdf2"
ADIM_KANALLAR = "kanallar"
ADIM_TAMAM = "tamam"


def channel_code(kullanici_adi_1: str, kullanici_adi_2: str) -> str:
    """Kanal kodu, iki kullanıcı adının alfabetik sırayla birleşimidir (ör. kullanici_a-kullanici_b)."""
    return "-".join(sorted((kullanici_adi_1, kullanici_adi_2)))


def wrap_label(kod: str) -> bytes:
    """OAEP etiketi: sarmalanmış kanal anahtarı başka bir kanalın kaydına taşınırsa açılmaz."""
    return f"kanal:{kod}".encode("utf-8")


def key_context(kullanici_adi: str, tur: str) -> str:
    return f"user:{kullanici_adi}:{tur}"


@dataclass
class Session:
    """Girişten sonra bellekte tutulan oturum. Gizli anahtarlar hiçbir zaman diske/loga yazılmaz."""
    user: UserRecord
    wrap_private_key: PrivateKey
    sign_private_key: PrivateKey
    channel_keys: dict = field(default_factory=dict, repr=False)

    def __repr__(self) -> str:
        return f"Session(kullanici={self.user.username})"

    def close(self) -> None:
        """Çıkışta anahtarlara olan referanslar bırakılır."""
        self.wrap_private_key = None
        self.sign_private_key = None
        self.channel_keys.clear()


class AccountService:
    def __init__(self, db: Database, motor: ICryptoEngine, anahtar_deposu: KeyStore,
                 log: logging.Logger, kdf_iterations: int) -> None:
        self._db = db
        self._motor = motor
        self._depo = anahtar_deposu
        self._log = log
        self._tekrar = kdf_iterations
        self._kullanicilar = UserRepository(db)
        self._kanallar = ChannelRepository(db)
        self._kanal_anahtarlari = ChannelKeyRepository(db)
        self._kayitsiz_denemeler = LoginGuardRepository(db)
        # Olmayan kullanıcı adıyla girişte de aynı süre harcansın diye kullanılan sahte tuz
        self._sahte_tuz = motor.random_bytes(TUZ_BOYU)

    # --- Girdi denetimi (arayüzde de yapılır ama kural burada kesin olarak tekrar denetlenir) ---

    @staticmethod
    def validate_username(ad: str) -> str:
        if not KULLANICI_ADI_KURALI.fullmatch(ad or ""):
            raise ValidationError("Kullanıcı adı 3-20 karakter olmalı; yalnızca küçük İngilizce harf, rakam ve _ içerebilir.")
        return ad

    @staticmethod
    def validate_display_name(ad: str) -> str:
        ad = unicodedata.normalize("NFC", (ad or "").strip())
        if not 1 <= len(ad) <= GORUNEN_AD_MAX or any(unicodedata.category(c).startswith("C") for c in ad):
            raise ValidationError(f"Görünen ad 1-{GORUNEN_AD_MAX} karakter olmalı ve kontrol karakteri içermemelidir.")
        return ad

    @staticmethod
    def validate_password(parola: str) -> str:
        if not PAROLA_MIN <= len(parola or "") <= PAROLA_MAX:
            raise ValidationError(f"Parola {PAROLA_MIN}-{PAROLA_MAX} karakter olmalıdır.")
        return parola

    # --- Kayıt ---

    def register(self, kullanici_adi: str, gorunen_ad: str, parola: str, ilerleme=None) -> UserRecord:
        """ilerleme: isteğe bağlı geri çağırma; her adım başlarken adım adıyla çağrılır (ADIM_* sabitleri)."""
        bildir = ilerleme or (lambda adim: None)
        kullanici_adi = self.validate_username(kullanici_adi)
        gorunen_ad = self.validate_display_name(gorunen_ad)
        self.validate_password(parola)
        if self._kullanicilar.get_by_username(kullanici_adi):
            raise ValidationError("Bu kullanıcı adı zaten kullanılıyor.")

        # Uzun süren işlemler (anahtar üretimi, PBKDF2) veritabanı işlemi açılmadan önce yapılır.
        bildir(ADIM_SARMALAMA_ANAHTARI)
        wrap_acik, wrap_gizli = self._motor.generate_rsa_keypair()
        bildir(ADIM_IMZA_ANAHTARI)
        sign_acik, sign_gizli = self._motor.generate_rsa_keypair()
        bildir(ADIM_PAROLA)
        tuz = self._motor.random_bytes(TUZ_BOYU)
        kimlik = self._depo.derive_credentials(parola, tuz, self._tekrar)
        yeni = NewUser(
            username=kullanici_adi, display_name=gorunen_ad, password_salt=tuz,
            password_verifier=kimlik.verifier, kdf_iterations=self._tekrar,
            wrap_public_key=self._motor.serialize_public_key(wrap_acik),
            wrap_private_key_enc=self._depo.encrypt_private_key(
                kimlik, self._motor.serialize_private_key(wrap_gizli), key_context(kullanici_adi, "rsa")),
            sign_public_key=self._motor.serialize_public_key(sign_acik),
            sign_private_key_enc=self._depo.encrypt_private_key(
                kimlik, self._motor.serialize_private_key(sign_gizli), key_context(kullanici_adi, "sign")),
        )

        bildir(ADIM_KANALLAR)
        with self._db.transaction():   # kullanıcı + tüm kanallar + tüm kanal anahtarları: ya hep ya hiç
            kullanici = self._kullanicilar.create(yeni)
            self._kayitsiz_denemeler.reset(yeni.username)   # bu ada önceden yapılmış hatalı denemeler unutulur
            for diger in self._kullanicilar.list_all():
                if diger.id != kullanici.id:
                    self._kanal_ac(kullanici, wrap_acik, diger)

        self._log.info("kullanici kaydedildi kullanici=%s id=%s", kullanici.username, kullanici.id)
        bildir(ADIM_TAMAM)
        return kullanici

    def _kanal_ac(self, yeni: UserRecord, yeni_wrap_acik, diger: UserRecord) -> None:
        kod = channel_code(yeni.username, diger.username)
        kanal = self._kanallar.create(yeni.id, diger.id, kod)
        kanal_anahtari = self._motor.random_bytes(KANAL_ANAHTARI_BOYU)
        diger_wrap_acik = self._motor.deserialize_public_key(diger.wrap_public_key)
        # Kanal anahtarı yalnızca bu iki üye için sarmalanır; üçüncü kişiye kayıt hiç açılmaz.
        for uye, acik in ((yeni, yeni_wrap_acik), (diger, diger_wrap_acik)):
            self._kanal_anahtarlari.add(kanal.id, uye.id, self._motor.wrap_key(acik, kanal_anahtari, wrap_label(kod)))
        self._log.info("kanal acildi kanal=%s uyeler=%s,%s", kod, yeni.username, diger.username)

    # --- Giriş ---

    def login(self, kullanici_adi: str, parola: str) -> Session:
        kullanici = self._kullanicilar.get_by_username(kullanici_adi or "")
        if kullanici is None:
            self._kayitsiz_giris(kullanici_adi or "", parola)

        kullanici = self._zaman_asimini_uygula(kullanici)        # eski hatalar pencere dışındaysa sayılmaz
        hatali_deneme = self._kilit_denetimi(kullanici)

        kimlik = self._depo.verify_password(parola or "", kullanici.password_salt,
                                            kullanici.kdf_iterations, kullanici.password_verifier)
        if kimlik is None:
            self._hatali_girisi_kaydet(kullanici, hatali_deneme + 1)
            raise AuthenticationError()
        if kullanici.failed_attempts or kullanici.locked_until is not None:
            self._kullanicilar.reset_failed_logins(kullanici.id)
            kullanici = self._kullanicilar.get_by_id(kullanici.id)

        try:
            wrap_gizli = self._motor.deserialize_private_key(self._depo.decrypt_private_key(
                kimlik, kullanici.wrap_private_key_enc, key_context(kullanici.username, "rsa")))
            sign_gizli = self._motor.deserialize_private_key(self._depo.decrypt_private_key(
                kimlik, kullanici.sign_private_key_enc, key_context(kullanici.username, "sign")))
        except IntegrityError:
            self._log.error("gizli anahtar butunluk hatasi kullanici=%s", kullanici.username)
            raise KeyIntegrityError("Gizli anahtar kaydı bozulmuş veya değiştirilmiş; giriş yapılamıyor.") from None

        self._log.info("giris basarili kullanici=%s", kullanici.username)
        return Session(user=kullanici, wrap_private_key=wrap_gizli, sign_private_key=sign_gizli)

    def _kayitsiz_giris(self, kullanici_adi: str, parola: str) -> None:
        """Kayıtlı olmayan ad: gerçek hesapla aynı sayaç, aynı kilit, aynı mesajlar (numaralandırma koruması)."""
        izlenir = bool(KULLANICI_ADI_KURALI.fullmatch(kullanici_adi))   # böyle bir hesap olabilecek bir ad mı
        if izlenir:
            self._kayitsiz_denemeler.expire(kullanici_adi, HATA_PENCERESI)
        deneme, bitis = self._kayitsiz_denemeler.get(kullanici_adi) if izlenir else (0, None)
        if bitis is not None:
            simdi = datetime.now(timezone.utc)
            if bitis > simdi:
                self._log.warning("kilitli ada giris denemesi (bilinmeyen kullanici)")
                raise AccountLockedError(self._kilit_mesaji(bitis, simdi))
            self._kayitsiz_denemeler.reset(kullanici_adi)
            deneme = 0
        # Zamanlama farkıyla "bu kullanıcı adı yok" bilgisi sızmasın: yine PBKDF2 çalıştırılır.
        self._depo.derive_credentials(parola or "", self._sahte_tuz, self._tekrar)
        if izlenir:
            self._kayitsiz_denemeler.register_failed(kullanici_adi,
                                                     KILIT_SURESI if deneme + 1 >= KILIT_ESIGI else None)
        self._log.warning("basarisiz giris (bilinmeyen kullanici)")
        raise AuthenticationError()

    # --- Giriş kilidi ---

    @staticmethod
    def _kilit_mesaji(bitis: datetime, simdi: datetime) -> str:
        return KILIT_MESAJI.format(dakika=max(1, math.ceil((bitis - simdi).total_seconds() / 60)))

    def login_status(self, kullanici_adi: str) -> LoginStatus:
        """Giriş ekranındaki sayaç: kalan hak ve kilit süresi. Kayıtlı olmayan adlar için de aynı biçimde
        hesaplanır; dönen değer hesabın var olup olmadığını belli etmez."""
        kullanici_adi = (kullanici_adi or "").strip()
        kullanici = self._kullanicilar.get_by_username(kullanici_adi) if kullanici_adi else None
        if kullanici is not None:
            kullanici = self._zaman_asimini_uygula(kullanici)
            deneme, bitis = kullanici.failed_attempts, kullanici.locked_until
        elif KULLANICI_ADI_KURALI.fullmatch(kullanici_adi):
            self._kayitsiz_denemeler.expire(kullanici_adi, HATA_PENCERESI)
            deneme, bitis = self._kayitsiz_denemeler.get(kullanici_adi)
        else:
            deneme, bitis = 0, None
        if bitis is not None:
            kalan_sn = math.ceil((bitis - datetime.now(timezone.utc)).total_seconds())
            if kalan_sn > 0:
                return LoginStatus(remaining=0, lock_seconds=min(kalan_sn, KILIT_SURESI))
            return LoginStatus(remaining=KILIT_ESIGI)              # süre doldu: sonraki denemede sayaç sıfırlanır
        return LoginStatus(remaining=max(0, KILIT_ESIGI - deneme))

    def _zaman_asimini_uygula(self, kullanici: UserRecord) -> UserRecord:
        """Kayan pencere (sliding window): kilit dolduysa ya da son hatadan bu yana HATA_PENCERESI geçtiyse
        sayaç veritabanında sıfırlanır. Aktif kilit hiçbir zaman bu yolla kalkmaz."""
        if self._kullanicilar.expire_failed_logins(kullanici.id, HATA_PENCERESI):
            return self._kullanicilar.get_by_username(kullanici.username) or kullanici
        return kullanici

    def _kilit_denetimi(self, kullanici: UserRecord) -> int:
        """Kilitliyse hata verir (parola denenmeden). Kilit süresi dolmuşsa sayaç sıfırlanır.
        Dönen değer: şimdiye kadarki art arda hatalı deneme sayısı."""
        if kullanici.locked_until is None:
            return kullanici.failed_attempts
        simdi = datetime.now(timezone.utc)
        if kullanici.locked_until > simdi:
            self._log.warning("kilitli hesaba giris denemesi kullanici=%s", kullanici.username)
            raise AccountLockedError(self._kilit_mesaji(kullanici.locked_until, simdi))
        self._kullanicilar.reset_failed_logins(kullanici.id)
        return 0

    def _hatali_girisi_kaydet(self, kullanici: UserRecord, deneme: int) -> None:
        if deneme >= KILIT_ESIGI:
            self._kullanicilar.register_failed_login(kullanici.id, KILIT_SURESI)
            self._log.warning("hesap kilitlendi kullanici=%s deneme=%s sure_sn=%s",
                              kullanici.username, deneme, KILIT_SURESI)
        else:
            self._kullanicilar.register_failed_login(kullanici.id, None)
            self._log.warning("basarisiz giris kullanici=%s deneme=%s", kullanici.username, deneme)

    # --- Parola değiştirme ---

    def change_password(self, oturum: Session, mevcut: str, yeni: str, yeni_tekrar: str) -> None:
        """Yeni tuz + yeni PBKDF2 türetimi; iki RSA gizli anahtarı yeni parolayla yeniden şifrelenir.
        RSA anahtar çiftleri değişmediği için kanal anahtarları ve eski mesajlar etkilenmez."""
        self.validate_password(yeni)
        if yeni != yeni_tekrar:
            raise ValidationError("Yeni parolalar eşleşmiyor.")
        if yeni == mevcut:
            raise ValidationError("Yeni parola mevcut paroladan farklı olmalıdır.")
        kullanici = self._kullanicilar.get_by_id(oturum.user.id)
        if self._depo.verify_password(mevcut or "", kullanici.password_salt, kullanici.kdf_iterations,
                                      kullanici.password_verifier) is None:
            self._log.warning("parola degistirme reddedildi (mevcut parola hatali) kullanici=%s", kullanici.username)
            raise ValidationError("Mevcut parola hatalı.")

        tuz = self._motor.random_bytes(TUZ_BOYU)
        kimlik = self._depo.derive_credentials(yeni, tuz, self._tekrar)
        wrap_sifreli = self._depo.encrypt_private_key(
            kimlik, self._motor.serialize_private_key(oturum.wrap_private_key), key_context(kullanici.username, "rsa"))
        sign_sifreli = self._depo.encrypt_private_key(
            kimlik, self._motor.serialize_private_key(oturum.sign_private_key), key_context(kullanici.username, "sign"))
        self._kullanicilar.update_credentials(kullanici.id, tuz, kimlik.verifier, self._tekrar,
                                              wrap_sifreli, sign_sifreli)
        oturum.user = self._kullanicilar.get_by_id(kullanici.id)
        self._log.info("parola degistirildi kullanici=%s", kullanici.username)

    # --- Tema ---

    def key_fingerprints(self, oturum: Session) -> dict[str, str]:
        """Oturum sahibinin iki RSA-2048 açık anahtarının kısa parmak izi (SHA-256 özetinin ilk 16 hex'i).
        Yalnızca açık anahtarlardan hesaplanır; gizli anahtarlara dokunulmaz."""
        return {"sarmalama": self._motor.fingerprint(oturum.user.wrap_public_key),
                "imza": self._motor.fingerprint(oturum.user.sign_public_key)}

    def set_theme(self, oturum: Session, tema: str) -> None:
        if tema not in TEMALAR:
            raise ValidationError("Geçersiz tema.")
        self._kullanicilar.set_theme(oturum.user.id, tema)
        oturum.user = dataclasses.replace(oturum.user, theme=tema)
