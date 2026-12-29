"""Uygulama ayarları: `.env` dosyasından okunur, hiçbir gizli değer koda gömülmez.

Ek paket (python-dotenv) gerektirmemek için basit bir `.env` ayrıştırıcısı kullanılır. İşletim sistemi ortam
değişkenleri `.env` değerlerinin önüne geçer. Parolalar nesnenin metin gösteriminde (repr) asla görünmez.
"""
import os
from dataclasses import dataclass, field
from pathlib import Path

PROJE_KOKU = Path(__file__).resolve().parent.parent.parent
VARSAYILAN_ENV = PROJE_KOKU / ".env"
LOG_KLASORU = PROJE_KOKU / "logs"

_ZORUNLU = ("DB_HOST", "DB_PORT", "DB_NAME", "DB_TEST_NAME", "DB_USER", "DB_PASSWORD")


class ConfigError(Exception):
    """Ayar dosyası eksik veya hatalı."""


@dataclass(frozen=True)
class Settings:
    db_host: str
    db_port: int
    db_name: str
    db_test_name: str
    db_user: str
    db_password: str = field(repr=False)
    demo_passwords: dict = field(default_factory=dict, repr=False)
    log_dir: Path = LOG_KLASORU


def parse_env_file(yol: Path) -> dict[str, str]:
    """`ANAHTAR=değer` satırlarını okur; boş satır ve `#` yorumları atlanır, tırnaklar kaldırılır."""
    degerler = {}
    for satir in Path(yol).read_text(encoding="utf-8-sig").splitlines():
        satir = satir.strip()
        if not satir or satir.startswith("#") or "=" not in satir:
            continue
        anahtar, deger = (p.strip() for p in satir.split("=", 1))
        if len(deger) >= 2 and deger[0] == deger[-1] and deger[0] in "\"'":
            deger = deger[1:-1]
        degerler[anahtar] = deger
    return degerler


def _dolu_mu(deger: str | None) -> bool:
    # .env.example'daki "<...>" yer tutucuları doldurulmamış sayılır
    return bool(deger) and not (deger.startswith("<") and deger.endswith(">"))


def load_settings(yol: Path | None = None) -> Settings:
    yol = Path(yol) if yol else VARSAYILAN_ENV
    if not yol.exists():
        raise ConfigError(f"Ayar dosyası bulunamadı: {yol}. '.env.example' dosyasını '.env' adıyla kopyalayıp doldurun.")
    degerler = parse_env_file(yol)
    degerler.update({k: v for k, v in os.environ.items() if k in _ZORUNLU or k.startswith("DEMO_PASSWORD_")})

    eksik = [k for k in _ZORUNLU if not _dolu_mu(degerler.get(k))]
    if eksik:
        raise ConfigError(f".env dosyasında eksik veya doldurulmamış ayar: {', '.join(eksik)}")
    try:
        port = int(degerler["DB_PORT"])
    except ValueError:
        raise ConfigError("DB_PORT bir sayı olmalıdır.") from None

    demo = {k.removeprefix("DEMO_PASSWORD_").lower(): v for k, v in degerler.items()
            if k.startswith("DEMO_PASSWORD_") and _dolu_mu(v)}
    return Settings(
        db_host=degerler["DB_HOST"], db_port=port, db_name=degerler["DB_NAME"],
        db_test_name=degerler["DB_TEST_NAME"], db_user=degerler["DB_USER"],
        db_password=degerler["DB_PASSWORD"], demo_passwords=demo,
    )
