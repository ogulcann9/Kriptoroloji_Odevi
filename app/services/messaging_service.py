"""Mesajlaşma servisi: kanal listesi, mesaj gönderme ve okuma.

Gönderirken (rehber 2.3):
  1. Kanal anahtarını aç (gönderenin RSA gizli anahtarıyla RSA-OAEP)
  2. enc_key = ilk 32 bayt, mac_key = son 32 bayt
  3-6. Rastgele IV + AES-256-CBC + HMAC-SHA256(ek_veri || IV || şifreli)   (motor.seal)
  7. İmza = RSA-PSS(gönderenin imza anahtarı, ek_veri || IV || şifreli)
  8. Depoya yalnızca iv, ciphertext, mac, signature yazılır

Okurken (sıra değiştirilemez):
  1. Okuyan kanal üyesi mi? Değilse yalnızca şifreli alanlar gösterilir, anahtar açma denemesi bile yapılmaz.
  2. RSA-PSS imzası doğrulanır.
  3-5. HMAC sabit süreli karşılaştırmayla doğrulanır, ancak sonra AES-CBC çözülür ve dolgu kaldırılır.
  Herhangi bir adım başarısız olursa "bütünlük hatası" gösterilir ve düz metin üretilmez.

Tek görünümlük ileti (view-once, kriptografik imha):
  * Bayrak ek veriye bağlanır (`<kanal>|<gönderen>|once`): HMAC ve RSA-PSS imzası bayrağı da kapsar; veritabanında
    bayrak kaldırılır ya da eklenirse doğrulama başarısız olur.
  * Kanal okunurken tek görünümlük ileti çözülmez; alıcıya "mühürlü", gönderene "gönderildi" olarak görünür.
  * Alıcı açtığında aynı doğrulama sırası uygulanır; başarılıysa satırın iv/ciphertext/mac alanları kalıcı olarak
    boşaltılır (koşullu UPDATE yalnızca bir kez kazanılır) ve düz metin yalnızca bu tek yanıtta, bellekte döner.
"""
import logging
import unicodedata
from dataclasses import dataclass
from datetime import datetime

from app.crypto_engine.errors import IntegrityError
from app.crypto_engine.interfaces import ICryptoEngine, SealedBox
from app.storage.database import Database
from app.storage.repositories import (
    ChannelKeyRepository, ChannelRecord, ChannelRepository, MessageRecord, MessageRepository, ReadMarkerRepository,
    UserRepository,
)

from .account_service import Session, wrap_label
from .errors import AccessDeniedError, ValidationError, ViewOnceError

MESAJ_MAX = 2000

DURUM_OK = "ok"                         # doğrulandı ve çözüldü
DURUM_SIFRELI = "sifreli"               # okuyan kanal üyesi değil: yalnızca şifreli alanlar
DURUM_BUTUNLUK_HATASI = "butunluk_hatasi"
DURUM_MUHURLU = "muhurlu"               # alıcıya gelen, henüz açılmamış tek görünümlük ileti (çözülmedi)
DURUM_TEK_GONDERILDI = "tek_gonderildi" # gönderenin kendi tek görünümlük iletisi (gönderen de açamaz)
DURUM_IMHA = "imha"                     # açılıp kriptografik olarak imha edilmiş ileti


@dataclass(frozen=True)
class ChannelView:
    id: int
    code: str
    is_member: bool
    other_username: str | None          # üye ise karşı taraf; değilse None
    other_display_name: str | None
    member_display_names: tuple[str, str]


@dataclass(frozen=True)
class MessageView:
    id: int
    sender_username: str
    sender_display_name: str
    created_at: datetime
    status: str
    text: str | None                    # yalnızca status == DURUM_OK iken dolu
    iv_hex: str
    ciphertext_hex: str
    mac_hex: str
    is_own: bool
    signature_hex: str = ""             # RSA-PSS imzası (paket kartında gösterilir; şifreli alan gibi açıktır)
    view_once: bool = False             # tek görünümlük ileti mi
    destroyed: bool = False             # açılıp imha edildi mi (şifreli alanlar boş)


def associated_data(kanal_kodu: str, gonderen: str, tek_gorunum: bool = False) -> bytes:
    """Ek veri: mesajı kanala ve gönderene (tek görünümlükse bu bayrağa da) bağlar; başka kanala/gönderen adına
    taşınırsa ya da tek görünümlük bayrağı değiştirilirse HMAC ve imza doğrulaması bozulur."""
    ek = f"{kanal_kodu}|{gonderen}"
    if tek_gorunum:
        ek += "|once"
    return ek.encode("utf-8")


class MessagingService:
    def __init__(self, db: Database, motor: ICryptoEngine, log: logging.Logger) -> None:
        self._motor = motor
        self._log = log
        self._kullanicilar = UserRepository(db)
        self._kanallar = ChannelRepository(db)
        self._anahtarlar = ChannelKeyRepository(db)
        self._mesajlar = MessageRepository(db)
        self._okuma = ReadMarkerRepository(db)

    # --- Kanallar ---

    def _gorunum(self, kanal: ChannelRecord, oturum: Session, adlar: dict) -> ChannelView:
        uye = kanal.has_member(oturum.user.id)
        diger = adlar.get(kanal.other_member(oturum.user.id)) if uye else None
        return ChannelView(
            id=kanal.id, code=kanal.code, is_member=uye,
            other_username=diger[0] if diger else None, other_display_name=diger[1] if diger else None,
            member_display_names=(adlar[kanal.user_low_id][1], adlar[kanal.user_high_id][1]),
        )

    def _adlar(self) -> dict:
        return {u.id: (u.username, u.display_name) for u in self._kullanicilar.list_all()}

    def list_channels(self, oturum: Session) -> list[ChannelView]:
        """Kullanıcının üyesi olduğu kanallar."""
        adlar = self._adlar()
        return [self._gorunum(k, oturum, adlar) for k in self._kanallar.list_for_user(oturum.user.id)]

    def list_all_channels(self, oturum: Session) -> list[ChannelView]:
        """Tüm kanallar; üye olunmayanlar arayüzde "şifreli görünüm" olarak listelenir."""
        adlar = self._adlar()
        return [self._gorunum(k, oturum, adlar) for k in self._kanallar.list_all()]

    def _kanal(self, kanal_id: int) -> ChannelRecord:
        kanal = self._kanallar.get(kanal_id)
        if kanal is None:
            raise ValidationError("Kanal bulunamadı.")
        return kanal

    def _kanal_anahtari(self, oturum: Session, kanal: ChannelRecord) -> tuple[bytes, bytes]:
        """Kanal anahtarını oturum sahibinin RSA gizli anahtarıyla açar (yalnızca üyeler için çağrılır)."""
        if kanal.id not in oturum.channel_keys:
            sarmal = self._anahtarlar.get(kanal.id, oturum.user.id)
            if sarmal is None:
                raise AccessDeniedError("Bu kanalın anahtarına erişiminiz yok.")
            anahtar = self._motor.unwrap_key(oturum.wrap_private_key, sarmal, wrap_label(kanal.code))
            oturum.channel_keys[kanal.id] = (anahtar[:32], anahtar[32:])
        return oturum.channel_keys[kanal.id]

    # --- Gönderme ---

    @staticmethod
    def validate_text(metin: str) -> str:
        metin = unicodedata.normalize("NFC", metin or "")
        if not metin.strip():
            raise ValidationError("Boş mesaj gönderilemez.")
        if len(metin) > MESAJ_MAX:
            raise ValidationError(f"Mesaj en fazla {MESAJ_MAX} karakter olabilir.")
        return metin

    def send_message(self, oturum: Session, kanal_id: int, metin: str, tek_gorunum: bool = False) -> MessageView:
        metin = self.validate_text(metin)
        tek_gorunum = bool(tek_gorunum)
        kanal = self._kanal(kanal_id)
        if not kanal.has_member(oturum.user.id):
            raise AccessDeniedError("Üyesi olmadığınız bir kanala mesaj gönderemezsiniz.")

        enc_key, mac_key = self._kanal_anahtari(oturum, kanal)
        ek_veri = associated_data(kanal.code, oturum.user.username, tek_gorunum)
        kutu = self._motor.seal(enc_key, mac_key, metin.encode("utf-8"), ek_veri)
        imza = self._motor.sign(oturum.sign_private_key,
                                self._motor.authenticated_payload(ek_veri, kutu.iv, kutu.ciphertext))
        kayit = self._mesajlar.add(kanal.id, oturum.user.id, kutu.iv, kutu.ciphertext, kutu.mac, imza, tek_gorunum)

        # Logda yalnızca kanal, gönderen, mesaj kimliği ve şifreli metnin parmak izi bulunur.
        self._log.info("mesaj gönderildi kanal=%s gonderen=%s id=%s iz=%s tek_gorunum=%s",
                       kanal.code, oturum.user.username, kayit.id, self._motor.fingerprint(kutu.ciphertext),
                       tek_gorunum)
        if tek_gorunum:      # gönderen de düz metni bir daha göremez
            return self._gorunume_cevir(kayit, oturum, DURUM_TEK_GONDERILDI, None, oturum.user.display_name)
        return self._gorunume_cevir(kayit, oturum, DURUM_OK, metin, oturum.user.display_name)

    # --- Okuma ---

    def read_channel(self, oturum: Session, kanal_id: int) -> list[MessageView]:
        kanal = self._kanal(kanal_id)
        kayitlar = self._mesajlar.list_for_channel(kanal.id)
        adlar = self._adlar()

        # 1) Üye değilse: yalnızca şifreli alanlar. Kanal anahtarına hiç dokunulmaz.
        if not kanal.has_member(oturum.user.id):
            self._log.info("sifreli gorunum kanal=%s okuyan=%s mesaj_sayisi=%s",
                           kanal.code, oturum.user.username, len(kayitlar))
            return [self._gorunume_cevir(k, oturum, DURUM_IMHA if k.destroyed_at else DURUM_SIFRELI, None,
                                         adlar.get(k.sender_id, ("", "?"))[1]) for k in kayitlar]

        enc_key, mac_key = self._kanal_anahtari(oturum, kanal)
        imza_anahtarlari: dict[int, object] = {}
        gorunumler = []
        for k in kayitlar:
            gorunen = adlar.get(k.sender_id, ("", "?"))[1]
            if k.destroyed_at is not None:
                gorunumler.append(self._gorunume_cevir(k, oturum, DURUM_IMHA, None, gorunen))
                continue
            if k.view_once:      # açılana kadar çözülmez; açmak open_view_once ile, bir kez
                durum = DURUM_TEK_GONDERILDI if k.sender_id == oturum.user.id else DURUM_MUHURLU
                gorunumler.append(self._gorunume_cevir(k, oturum, durum, None, gorunen))
                continue
            metin = self._dogrula_ve_coz(k, kanal, enc_key, mac_key, imza_anahtarlari)
            durum = DURUM_OK if metin is not None else DURUM_BUTUNLUK_HATASI
            gorunumler.append(self._gorunume_cevir(k, oturum, durum, metin, gorunen))
        if kayitlar:   # okunmamış sayacı yalnızca üyenin kendi okumasıyla sıfırlanır
            self._okuma.mark_read(oturum.user.id, kanal.id, kayitlar[-1].id)
        return gorunumler

    # --- Tek görünümlük ileti: bir kez aç, aç ve imha et ---

    def open_view_once(self, oturum: Session, mesaj_id: int) -> MessageView:
        """Tek görünümlük iletiyi doğrular, çözer ve şifreli verisini kalıcı olarak imha eder.
        Doğrulama başarısızsa bütünlük hatası görünümü döner ve kayıt imha edilmez."""
        k = self._mesajlar.get(mesaj_id)
        if k is None:
            raise ValidationError("İleti bulunamadı.")
        kanal = self._kanal(k.channel_id)
        if not kanal.has_member(oturum.user.id):
            raise AccessDeniedError("Üyesi olmadığınız bir kanalın iletisini açamazsınız.")
        if not k.view_once:
            raise ValidationError("Bu ileti tek görünümlük değil.")
        if k.sender_id == oturum.user.id:
            raise ViewOnceError("Tek görünümlük iletiyi yalnızca alıcı açabilir.")
        if k.destroyed_at is not None:
            raise ViewOnceError("Bu ileti daha önce açıldı ve imha edildi.")
        gorunen = self._adlar().get(k.sender_id, ("", "?"))[1]
        enc_key, mac_key = self._kanal_anahtari(oturum, kanal)
        metin = self._dogrula_ve_coz(k, kanal, enc_key, mac_key, {})
        if metin is None:
            return self._gorunume_cevir(k, oturum, DURUM_BUTUNLUK_HATASI, None, gorunen)
        if not self._mesajlar.destroy(k.id):     # aynı anda başka bir açılış imhayı kazandı: metin verilmez
            raise ViewOnceError("Bu ileti daha önce açıldı ve imha edildi.")
        self._okuma.mark_read(oturum.user.id, kanal.id, k.id)
        self._log.info("tek gorunumluk ileti acildi ve imha edildi kanal=%s okuyan=%s id=%s",
                       kanal.code, oturum.user.username, k.id)
        return self._gorunume_cevir(k, oturum, DURUM_OK, metin, gorunen)

    # --- Okunmamış sayacı ---

    def unread_counts(self, oturum: Session) -> dict[int, int]:
        """Üyesi olunan her kanal için okunmamış mesaj sayısı."""
        return {k.id: self._okuma.unread_count(oturum.user.id, k.id)
                for k in self._kanallar.list_for_user(oturum.user.id)}

    def channel_revision(self, kanal_id: int) -> tuple[int, int]:
        return self._mesajlar.revision(kanal_id)

    def _dogrula_ve_coz(self, k: MessageRecord, kanal: ChannelRecord, enc_key: bytes, mac_key: bytes,
                        imza_anahtarlari: dict) -> str | None:
        ek_veri = associated_data(kanal.code, k.sender_username, k.view_once)
        yuk = self._motor.authenticated_payload(ek_veri, k.iv, k.ciphertext)

        # Gönderen kanalın üyesi değilse (ör. sender_id değiştirilmişse) mesaj geçersizdir.
        if not kanal.has_member(k.sender_id):
            return self._butunluk_hatasi(k, kanal, "gonderen kanal uyesi degil")

        # 2) İmza doğrulama
        if k.sender_id not in imza_anahtarlari:
            gonderen = self._kullanicilar.get_by_id(k.sender_id)
            imza_anahtarlari[k.sender_id] = self._motor.deserialize_public_key(gonderen.sign_public_key)
        if not self._motor.verify_signature(imza_anahtarlari[k.sender_id], yuk, k.signature):
            return self._butunluk_hatasi(k, kanal, "imza gecersiz")

        # 3-5) HMAC doğrulama -> AES-CBC çözme -> dolgu kaldırma (motor.open bu sırayı uygular)
        try:
            duz = self._motor.open(enc_key, mac_key, SealedBox(k.iv, k.ciphertext, k.mac), ek_veri)
            return duz.decode("utf-8")
        except (IntegrityError, UnicodeDecodeError):
            return self._butunluk_hatasi(k, kanal, "hmac/cozme basarisiz")

    def _butunluk_hatasi(self, k: MessageRecord, kanal: ChannelRecord, neden: str) -> None:
        self._log.warning("butunluk hatasi kanal=%s id=%s neden=%s", kanal.code, k.id, neden)
        return None

    @staticmethod
    def _gorunume_cevir(k: MessageRecord, oturum: Session, durum: str, metin: str | None,
                        gorunen_ad: str) -> MessageView:
        return MessageView(
            id=k.id, sender_username=k.sender_username, sender_display_name=gorunen_ad,
            created_at=k.created_at, status=durum, text=metin if durum == DURUM_OK else None,
            iv_hex=k.iv.hex() if k.iv else "", ciphertext_hex=k.ciphertext.hex() if k.ciphertext else "",
            mac_hex=k.mac.hex() if k.mac else "", is_own=k.sender_id == oturum.user.id,
            signature_hex=k.signature.hex(), view_once=k.view_once, destroyed=k.destroyed_at is not None,
        )
