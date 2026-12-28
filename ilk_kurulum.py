"""İlk kurulum: `.env` dosyası yoksa PostgreSQL parolasını sorup dosyayı oluşturur.

baslat.bat tarafından çağrılır. Parola getpass ile gizli okunur (ekrana yazılmaz), "postgres" veritabanına
bağlanarak denenir; en fazla 3 deneme hakkı vardır. Doğruysa `.env.example` kopyalanır, DB_PASSWORD satırına
parola, DEMO_PASSWORD_* satırlarına demo hesapların bilinen parolaları (kullanici_a1234 gibi) yazılır.
`.env` zaten varsa hiçbir şeye dokunmaz.

Çıkış kodları: 0 tamam, 1 parola 3 kez yanlış, 2 PostgreSQL'e ulaşılamadı, 3 .env.example eksik.
"""
import getpass
import sys
from pathlib import Path

import psycopg

from app.storage.database import parola_reddedildi_mi

DENEME_HAKKI = 3
DEMO_PAROLALARI = {"A": "kullanici_a1234", "B": "kullanici_b1234", "C": "kullanici_c1234"}


def env_icerigi(ornek: str, parola: str) -> str:
    """`.env.example` metnindeki parola yer tutucularını gerçek değerlerle değiştirir; diğer satırlar aynen kalır."""
    satirlar = []
    for satir in ornek.splitlines():
        anahtar = satir.split("=", 1)[0].strip()
        if anahtar == "DB_PASSWORD":
            satir = f"DB_PASSWORD={parola}"
        elif anahtar.startswith("DEMO_PASSWORD_") and anahtar[-1] in DEMO_PAROLALARI:
            satir = f"{anahtar}={DEMO_PAROLALARI[anahtar[-1]]}"
        satirlar.append(satir)
    return "\n".join(satirlar) + "\n"


def parola_dene(host: str, port: int, kullanici: str, parola: str) -> str:
    """'tamam', 'yanlis' (parola reddedildi) ya da 'baglanti' (PostgreSQL'e ulaşılamadı) döner."""
    try:
        with psycopg.connect(host=host, port=port, user=kullanici, password=parola, dbname="postgres",
                             connect_timeout=5):
            return "tamam"
    except psycopg.OperationalError as hata:
        if parola_reddedildi_mi(hata):
            return "yanlis"
        return "baglanti"


def _ornek_degerleri(ornek: str) -> dict:
    degerler = {}
    for satir in ornek.splitlines():
        satir = satir.strip()
        if satir and not satir.startswith("#") and "=" in satir:
            anahtar, deger = (p.strip() for p in satir.split("=", 1))
            degerler[anahtar] = deger
    return degerler


def _parola_oku(istem: str) -> str:
    # Gerçek konsolda gizli okuma; çıktı yönlendirilmiş (otomatik deneme) durumda satırı düz oku.
    if sys.stdin is not None and sys.stdin.isatty():
        return getpass.getpass(istem)
    print(istem, end="", flush=True)
    return (sys.stdin.readline() if sys.stdin else "").rstrip("\r\n")


def kur(kok: Path, oku=_parola_oku) -> int:
    kok = Path(kok)
    env, ornek_yolu = kok / ".env", kok / ".env.example"
    if env.exists():
        return 0
    if not ornek_yolu.exists():
        print("[HATA] .env.example dosyası bulunamadı. Proje klasörünün eksiksiz açıldığından emin olun.")
        return 3
    ornek = ornek_yolu.read_text(encoding="utf-8-sig")
    d = _ornek_degerleri(ornek)
    host, kullanici = d.get("DB_HOST", "localhost"), d.get("DB_USER", "postgres")
    port = int(d.get("DB_PORT", "5432"))

    print("İlk kurulum: uygulama yerel PostgreSQL veritabanını kullanır.")
    print("PostgreSQL kurulurken 'postgres' kullanıcısı için belirlediğiniz parola gerekiyor (yazarken görünmez).")
    for deneme in range(1, DENEME_HAKKI + 1):
        parola = oku("PostgreSQL (postgres) kullanici parolanizi girin: ")
        sonuc = parola_dene(host, port, kullanici, parola)
        if sonuc == "tamam":
            env.write_text(env_icerigi(ornek, parola), encoding="utf-8")
            print("[+] Parola doğrulandı, .env dosyası oluşturuldu.")
            return 0
        if sonuc == "baglanti":
            print(f"[HATA] PostgreSQL'e bağlanılamadı ({host}:{port}). PostgreSQL 17 kurulu ve servisi çalışıyor mu?")
            print("       Windows'ta 'Hizmetler' (services.msc) içinde postgresql-x64-17 servisini başlatıp")
            print("       baslat.bat'ı yeniden çalıştırın.")
            return 2
        kalan = DENEME_HAKKI - deneme
        print(f"[!] Parola yanlış. Kalan deneme hakkı: {kalan}" if kalan else "[!] Parola yanlış.")
    print(f"[HATA] Parola {DENEME_HAKKI} kez yanlış girildi. baslat.bat'ı yeniden çalıştırıp tekrar deneyin.")
    return 1


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    return kur(Path(__file__).resolve().parent)


if __name__ == "__main__":
    sys.exit(main())
