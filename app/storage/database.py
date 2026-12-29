"""PostgreSQL bağlantı yönetimi (psycopg 3).

Tüm yazma işlemleri `transaction()` bağlam yöneticisi içinde yapılır: blok hatasız biterse onaylanır
(commit), herhangi bir hata olursa tamamı geri alınır (rollback). Kayıt sırasında kullanıcı + anahtarlar +
kanallar bu sayede ya hep birlikte yazılır ya hiç yazılmaz.
"""
from contextlib import contextmanager
from typing import Iterator

import psycopg
from psycopg import sql

from app.common.config import Settings


def _baglanti_bilgisi(ayarlar: Settings, veritabani: str) -> dict:
    return {
        "host": ayarlar.db_host, "port": ayarlar.db_port, "user": ayarlar.db_user,
        "password": ayarlar.db_password, "dbname": veritabani, "client_encoding": "UTF8",
        "connect_timeout": 5, "application_name": "kriptoloji_uygulamasi",
    }


def parola_reddedildi_mi(hata: Exception) -> bool:
    """Bağlantı hatası, sunucunun parolayı reddetmesinden mi geliyor?

    libpq bağlantı aşamasındaki hatalarda SQLSTATE vermez ve sunucu mesajı yerel dile çevrilmiş olabilir
    (Türkçe kurulumda "şifre doğrulaması başarısız"). Bu yüzden ayrım şöyle yapılır: sunucu FATAL düzeyinde
    yanıt verdiyse ulaşılmış ama giriş reddedilmiştir; "Connection refused" ya da zaman aşımı gibi durumlarda
    sunucuya hiç ulaşılamamıştır.
    """
    if getattr(hata, "sqlstate", None) == "28P01":
        return True
    metin = str(hata)
    return "FATAL" in metin or "password authentication failed" in metin


def create_database_if_missing(ayarlar: Settings, veritabani: str) -> bool:
    """Veritabanı yoksa UTF8 kodlamasıyla oluşturur. Oluşturduysa True döner."""
    with psycopg.connect(**_baglanti_bilgisi(ayarlar, "postgres"), autocommit=True) as baglanti:
        var = baglanti.execute("SELECT 1 FROM pg_database WHERE datname = %s", (veritabani,)).fetchone()
        if var:
            return False
        # Türkçe Windows'ta yerel ayar hatalarını önlemek için şablon ve kodlama açıkça verilir.
        baglanti.execute(sql.SQL("CREATE DATABASE {} ENCODING 'UTF8' TEMPLATE template0")
                         .format(sql.Identifier(veritabani)))
        return True


class Database:
    """Tek bir uzun ömürlü bağlantı. Masaüstü uygulaması tek kullanıcılı olduğundan havuz gerekmez."""

    def __init__(self, ayarlar: Settings, database: str | None = None) -> None:
        self._bilgi = _baglanti_bilgisi(ayarlar, database or ayarlar.db_name)
        self._baglanti: psycopg.Connection | None = None

    def _baglan(self) -> psycopg.Connection:
        if self._baglanti is None or self._baglanti.closed:
            # autocommit + açık transaction() blokları: örtük (unutulmuş) işlem açık kalmaz; iç içe
            # transaction() çağrıları SAVEPOINT olur, dıştaki blok geri alınırsa hepsi geri alınır.
            self._baglanti = psycopg.connect(**self._bilgi, autocommit=True)
        return self._baglanti

    @contextmanager
    def transaction(self) -> Iterator[psycopg.Connection]:
        baglanti = self._baglan()
        with baglanti.transaction():
            yield baglanti

    def close(self) -> None:
        if self._baglanti is not None and not self._baglanti.closed:
            self._baglanti.close()
