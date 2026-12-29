"""Servislerin oluşturulması (kompozisyon kökü / composition root).

Bağımlılıklar burada bir kez birbirine bağlanır: veritabanı + kripto motoru + log -> servisler.
Uygulama (main.py), kurulum betiği (init_db.py) ve testler aynı fabrikayı kullanır; testler yalnızca
farklı bir motor veya tekrar sayısı enjekte eder.
"""
import logging
from dataclasses import dataclass

from app.common.crypto_params import PBKDF2_ITERATIONS
from app.crypto_engine.interfaces import ICryptoEngine
from app.storage.database import Database

from .account_service import AccountService
from .keystore import KeyStore
from .messaging_service import MessagingService


@dataclass(frozen=True)
class Services:
    accounts: AccountService
    messaging: MessagingService


def create_services(db: Database, motor: ICryptoEngine, log: logging.Logger,
                    kdf_iterations: int = PBKDF2_ITERATIONS) -> Services:
    depo = KeyStore(motor)
    return Services(
        accounts=AccountService(db, motor, depo, log, kdf_iterations),
        messaging=MessagingService(db, motor, log),
    )
