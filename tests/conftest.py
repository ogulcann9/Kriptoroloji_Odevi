"""Ortak test ayarları ve veritabanı fikstürleri."""
import os

import pytest

# Arayüz testleri ekranda pencere açmadan çalışsın (CI ve otomatik test için).
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


@pytest.fixture(scope="session")
def ayarlar():
    from app.common.config import load_settings
    return load_settings()


@pytest.fixture(scope="session")
def test_veritabani(ayarlar):
    """Testler gerçek uygulama verisine dokunmaz: ayrı `kriptoloji_test` veritabanı kullanılır."""
    from app.storage.database import Database, create_database_if_missing

    create_database_if_missing(ayarlar, ayarlar.db_test_name)
    db = Database(ayarlar, database=ayarlar.db_test_name)
    yield db
    db.close()


@pytest.fixture()
def db(test_veritabani):
    """Her test temiz bir şemayla başlar."""
    from app.storage.schema import create_schema, drop_schema

    with test_veritabani.transaction() as baglanti:
        drop_schema(baglanti)
        create_schema(baglanti)
    return test_veritabani


# --- Servis testleri için hızlandırıcılar ---
# Saf Python'da RSA-2048 anahtar üretimi ~0,4 sn, PBKDF2 (10.000 tekrar) ~1,9 sn sürer. Onlarca testte
# bunları her seferinde tekrarlamamak için: anahtarlar oturum başında bir kez üretilip havuzdan dağıtılır,
# testlerde PBKDF2 tekrar sayısı düşürülür. Algoritmaların kendisi değişmez; yalnızca bağımlılık enjeksiyonu.

TEST_PBKDF2_TEKRAR = 1_000


@pytest.fixture(scope="session")
def rsa_havuzu():
    from app.crypto_engine.rsa import generate_keypair
    return [generate_keypair(2048) for _ in range(10)]   # 5 kullanıcı x 2 anahtar çifti


@pytest.fixture()
def test_motoru(rsa_havuzu):
    """Her test için havuzdaki farklı anahtarları sırayla veren motor (bir test içinde anahtarlar benzersiz)."""
    from app.crypto_engine.engine import CryptoEngine, RsaOaepWrapper

    class HavuzluRsa(RsaOaepWrapper):
        def __init__(self):
            super().__init__()
            self._sira = iter(rsa_havuzu)

        def generate_keypair(self):
            return next(self._sira)

    return CryptoEngine(key_wrapper=HavuzluRsa())


@pytest.fixture()
def log_kaydi():
    """Servislerin yazdığı log satırlarını PlaintextGuardFilter'dan geçmiş hâliyle toplar."""
    import logging
    from app.common.logging_setup import BICIM, PlaintextGuardFilter

    satirlar = []

    class Toplayici(logging.Handler):
        def emit(self, kayit):
            satirlar.append(self.format(kayit))

    isleyici = Toplayici()
    isleyici.setFormatter(logging.Formatter(BICIM))
    isleyici.addFilter(PlaintextGuardFilter())
    logger = logging.getLogger("kriptoloji.test")
    logger.handlers = [isleyici]
    logger.setLevel(logging.DEBUG)
    logger.propagate = False
    yield logger, satirlar
    logger.handlers = []


@pytest.fixture()
def servisler(db, test_motoru, log_kaydi):
    from app.services.factory import create_services
    return create_services(db, test_motoru, log_kaydi[0], kdf_iterations=TEST_PBKDF2_TEKRAR)


# --- Arayüz testleri ---

@pytest.fixture(scope="session")
def qapp():
    from PyQt6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


@pytest.fixture()
def hatirlanan(tmp_path):
    from app.common.remembered_accounts import RememberedAccounts
    return RememberedAccounts(tmp_path / "hatirlanan_hesaplar.json")


@pytest.fixture()
def denetleyiciler(servisler, hatirlanan, log_kaydi):
    """Arayüz testleri için: arka plan işleri anında (aynı iş parçacığında) çalışır, sonuç deterministiktir."""
    from app.controllers.auth_controller import AuthController
    from app.controllers.background import ImmediateRunner
    from app.controllers.chat_controller import ChatController

    calistirici = ImmediateRunner()
    auth = AuthController(servisler.accounts, hatirlanan, calistirici, log_kaydi[0])
    return auth, (lambda oturum: ChatController(servisler.messaging, servisler.accounts, oturum, calistirici,
                                                log_kaydi[0]))
