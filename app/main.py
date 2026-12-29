"""Uygulamanın giriş noktası ve kompozisyon kökü: ayarlar → log → veritabanı → kripto motoru → servisler →
denetleyiciler → pencere. Çalıştırma: py -m app.main  (veya baslat.bat)

Başlangıçta oluşabilecek sorunlar (.env yok, PostgreSQL kapalı, şema kurulmamış) anlaşılır bir pencereyle
bildirilir; teknik ayrıntı ekrana değil log dosyasına yazılır.
"""
import sys

from PyQt6.QtGui import QFont
from PyQt6.QtWidgets import QApplication, QMessageBox

from app.common.config import ConfigError, load_settings
from app.common.logging_setup import setup_logging
from app.common.preferences import Preferences
from app.common.remembered_accounts import RememberedAccounts
from app.controllers.auth_controller import AuthController
from app.controllers.background import ThreadRunner
from app.controllers.chat_controller import ChatController
from app.crypto_engine.engine import CryptoEngine
from app.services.factory import create_services
from app.storage.database import Database
from app.storage.schema import migrate_schema, schema_exists
from app.ui.branding import logo_ikonu
from app.ui.main_window import MainWindow, PENCERE_BASLIGI
from app.ui.theme import YAZI_TIPLERI

DB_HATASI = ("Veritabanına bağlanılamadı.\n\nPostgreSQL hizmetinin çalıştığını ve .env dosyasındaki "
             "DB_HOST / DB_PORT / DB_USER / DB_PASSWORD ayarlarını kontrol edin.")
SEMA_HATASI = ("Veritabanı tabloları bulunamadı.\n\nÖnce kurulum betiğini çalıştırın:\n"
               "    py init_db.py")


def _hata_penceresi(metin: str) -> int:
    QMessageBox.critical(None, PENCERE_BASLIGI, metin)
    return 1


def _gorev_cubugu_kimligi() -> None:
    """Windows görev çubuğunda python.exe yerine Mühür'ün kendi ikonunun görünmesi için uygulama kimliği."""
    if sys.platform == "win32":
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("Muhur.KriptolojiMesajlasma")


def main() -> int:
    _gorev_cubugu_kimligi()
    uygulama = QApplication(sys.argv)
    uygulama.setFont(QFont(YAZI_TIPLERI()["metin"], 10))
    uygulama.setWindowIcon(logo_ikonu())
    try:
        ayarlar = load_settings()
    except ConfigError as hata:
        return _hata_penceresi(str(hata))

    log = setup_logging(ayarlar.log_dir)
    db = Database(ayarlar)
    try:
        with db.transaction() as baglanti:
            hazir = schema_exists(baglanti)
            if hazir:
                migrate_schema(baglanti)    # eski kurulumlar (süreli mesaj sütunu) yerinde yükseltilir
    except Exception as hata:   # noqa: BLE001 — sürücü hatasının ayrıntısı loga, kullanıcıya sade mesaj
        log.error("veritabani baglantisi kurulamadi tur=%s", type(hata).__name__)
        return _hata_penceresi(DB_HATASI)
    if not hazir:
        return _hata_penceresi(SEMA_HATASI)

    servisler = create_services(db, CryptoEngine(), log)
    calistirici = ThreadRunner()
    auth = AuthController(servisler.accounts, RememberedAccounts(), calistirici, log)
    tercihler = Preferences()
    pencere = MainWindow(auth, lambda oturum: ChatController(servisler.messaging, servisler.accounts, oturum,
                                                              calistirici, log, tercihler))
    pencere.show()
    log.info("uygulama baslatildi")
    sonuc = uygulama.exec()
    calistirici.wait_all()
    db.close()
    return sonuc


if __name__ == "__main__":
    sys.exit(main())
