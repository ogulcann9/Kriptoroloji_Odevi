"""Veritabanı kurulum betiği.

Kullanım (proje klasöründe, sanal ortam etkinken):
    py init_db.py            veritabanları yoksa oluşturur, tablolar yoksa kurar (mevcut veriye dokunmaz)
    py init_db.py --reset    TÜM tabloları silip şemayı sıfırdan kurar (onay ister)
    py init_db.py --demo-yok demo kullanıcıları oluşturmadan yalnızca şemayı kurar

Normalde baslat.bat tarafından her açılışta çağrılır; tekrar çalıştırmak güvenlidir. Uygulama veritabanı ve
test veritabanı yoksa "postgres" veritabanına bağlanıp CREATE DATABASE ile kendisi oluşturur (psql gerekmez).
Bağlantı bilgileri ve demo parolaları `.env` dosyasından okunur. Demo kullanıcılar (kullanici_a, kullanici_b,
kullanici_c) normal kayıt akışıyla oluşturulur: her birine iki RSA anahtar çifti üretilir ve aralarında
üç ikili kanal + kanal anahtarları kurulur. Zaten var olan demo kullanıcı yeniden oluşturulmaz.
"""
import argparse
import sys

import psycopg

from app.common.config import ConfigError, load_settings
from app.common.logging_setup import setup_logging
from app.crypto_engine.engine import CryptoEngine
from app.services.factory import create_services
from app.storage.database import Database, create_database_if_missing, parola_reddedildi_mi
from app.storage.repositories import UserRepository
from app.storage.schema import create_schema, drop_schema, migrate_schema, schema_exists

DEMO_KULLANICILAR = [("a", "kullanici_a", "Kullanıcı A"), ("b", "kullanici_b", "Kullanıcı B"),
                     ("c", "kullanici_c", "Kullanıcı C")]


def demo_kullanicilari_olustur(db: Database, ayarlar, log) -> None:
    servisler = create_services(db, CryptoEngine(), log)
    kullanicilar = UserRepository(db)
    for harf, ad, gorunen in DEMO_KULLANICILAR:
        if kullanicilar.get_by_username(ad):
            print(f"[=] Demo kullanıcı zaten var: {ad}")
            continue
        parola = ayarlar.demo_passwords.get(harf)
        if not parola:
            print(f"[!] DEMO_PASSWORD_{harf.upper()} .env içinde yok; {ad} oluşturulmadı.")
            continue
        print(f"[*] {ad} oluşturuluyor (RSA anahtar üretimi + PBKDF2, birkaç saniye sürer)...")
        servisler.accounts.register(ad, gorunen, parola)
        print(f"[+] {ad} oluşturuldu.")


def main(argv: list[str] | None = None) -> int:
    sys.stdout.reconfigure(encoding="utf-8")   # Türkçe Windows konsolunda karakterler bozulmasın
    ayrac = argparse.ArgumentParser(description="Kriptoloji uygulaması veritabanı kurulumu")
    ayrac.add_argument("--reset", action="store_true", help="tüm tabloları silip yeniden kur")
    ayrac.add_argument("--evet", action="store_true", help="--reset için onay sorusunu atla")
    ayrac.add_argument("--demo-yok", action="store_true", help="demo kullanıcıları oluşturma")
    secenekler = ayrac.parse_args(argv)

    try:
        ayarlar = load_settings()
    except ConfigError as hata:
        print(f"[HATA] {hata}")
        return 1
    log = setup_logging(ayarlar.log_dir)

    try:
        for ad in (ayarlar.db_name, ayarlar.db_test_name):
            if create_database_if_missing(ayarlar, ad):
                print(f"[+] '{ad}' veritabanı oluşturuldu.")
            else:
                print(f"[=] '{ad}' veritabanı zaten var.")

        db = Database(ayarlar)
        with db.transaction() as baglanti:
            if secenekler.reset:
                if not secenekler.evet:
                    cevap = input("Tüm kullanıcılar, kanallar ve mesajlar silinecek. Onaylıyor musunuz? (evet/hayır): ")
                    if cevap.strip().lower() != "evet":
                        print("İptal edildi.")
                        return 0
                drop_schema(baglanti)
                print("[-] Mevcut tablolar silindi.")
            if schema_exists(baglanti):
                migrate_schema(baglanti)
                print("[=] Tablolar zaten kurulu (gerekirse yükseltildi).")
            else:
                create_schema(baglanti)
                print("[+] Tablolar oluşturuldu: users, channels, channel_keys, messages, read_markers")
        if not secenekler.demo_yok:
            demo_kullanicilari_olustur(db, ayarlar, log)
        db.close()
    except psycopg.OperationalError as hata:
        if parola_reddedildi_mi(hata):
            print("[HATA] PostgreSQL parolası kabul edilmedi (.env içindeki DB_PASSWORD yanlış).")
            print("       .env dosyasını silip baslat.bat'ı yeniden çalıştırın; parola yeniden sorulur.")
        else:
            print(f"[HATA] PostgreSQL'e bağlanılamadı ({ayarlar.db_host}:{ayarlar.db_port}). PostgreSQL 17 kurulu ve")
            print("       servisi çalışıyor mu? 'Hizmetler' (services.msc) içinde postgresql-x64-17 servisini başlatın.")
        log.error("Veritabanı bağlantısı kurulamadı (host=%s port=%s)", ayarlar.db_host, ayarlar.db_port)
        return 1

    log.info("init_db tamamlandı (veritabanı=%s, reset=%s)", ayarlar.db_name, secenekler.reset)
    print("Kurulum tamamlandı.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
