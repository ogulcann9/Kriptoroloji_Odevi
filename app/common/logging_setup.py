"""Log yapılandırması ve düz metin koruma filtresi (PlaintextGuardFilter).

Kural: log satırına yalnızca kanal kodu, gönderen, mesaj kimliği ve şifreli metnin kısa parmak izi yazılır.
Bu filtre ikinci savunma hattıdır: bir geliştirici yanlışlıkla `text=...` veya `password=...` loglarsa
değer, dosyaya yazılmadan önce [GIZLI] ile değiştirilir. Filtre tüm işleyicilere (handler) bağlanır.
"""
import logging
import re
from logging.handlers import RotatingFileHandler
from pathlib import Path

MASKE = "[GIZLI]"

# Değeri gizlenecek alan adları (Türkçe ve İngilizce). Eşleşme büyük/küçük harfe duyarsızdır.
_GIZLI_ALANLAR = (
    "text", "plaintext", "plain", "message", "mesaj", "icerik", "content", "body",
    "password", "passwd", "parola", "sifre", "şifre", "pin",
    "key", "anahtar", "secret", "gizli", "token", "private_key", "enc_key", "mac_key",
)
_ALAN = "|".join(re.escape(a) for a in sorted(_GIZLI_ALANLAR, key=len, reverse=True))

# 1) JSON / sözlük biçimi:  "password": "değer"   veya  'text': 'değer'
_SOZLUK_KALIBI = re.compile(rf"""(["']?\b(?:{_ALAN})\b["']?\s*:\s*)(["'])(.*?)\2""", re.IGNORECASE)
# 2) anahtar=değer / anahtar: değer biçimi. Tırnaklı değer bütün olarak; tırnaksız değer bir sonraki
#    "alan=" ifadesine ya da satır sonuna kadar gizlenir (boşluklu mesaj metinleri de yakalansın).
_ATAMA_KALIBI = re.compile(
    rf"""(\b(?:{_ALAN})\b\s*[=:]\s*)(?:(["'])(.*?)\2|(.+?))(?=\s+[\w.-]+\s*=|$)""",
    re.IGNORECASE | re.DOTALL,
)


def mask_secrets(metin: str) -> str:
    metin = _SOZLUK_KALIBI.sub(lambda m: f"{m.group(1)}{m.group(2)}{MASKE}{m.group(2)}", metin)
    return _ATAMA_KALIBI.sub(lambda m: f"{m.group(1)}{MASKE}", metin)


class PlaintextGuardFilter(logging.Filter):
    """Log kaydının biçimlenmiş mesajındaki ve istisna metnindeki gizli değerleri maskeler."""

    def filter(self, kayit: logging.LogRecord) -> bool:
        kayit.msg = mask_secrets(kayit.getMessage())
        kayit.args = ()
        if kayit.exc_info:
            # İstisna metni de parola veya mesaj taşıyabilir: önce metne çevrilip maskelenir.
            kayit.exc_text = mask_secrets(logging.Formatter().formatException(kayit.exc_info))
            kayit.exc_info = None
        if kayit.exc_text:
            kayit.exc_text = mask_secrets(kayit.exc_text)
        return True


BICIM = "%(asctime)s | %(levelname)-7s | %(name)s | %(message)s"


def setup_logging(log_klasoru: Path, ad: str = "kriptoloji", seviye: int = logging.INFO) -> logging.Logger:
    """`logs/app.log` dosyasına UTF-8 olarak yazan, filtreli logger döndürür (5 x 1 MB döngülü)."""
    log_klasoru = Path(log_klasoru)
    log_klasoru.mkdir(parents=True, exist_ok=True)
    logger = logging.getLogger(ad)
    logger.setLevel(seviye)
    logger.propagate = False
    if not any(isinstance(h, RotatingFileHandler) for h in logger.handlers):
        dosya = RotatingFileHandler(log_klasoru / "app.log", maxBytes=1_000_000, backupCount=5, encoding="utf-8")
        dosya.setFormatter(logging.Formatter(BICIM))
        dosya.addFilter(PlaintextGuardFilter())
        logger.addHandler(dosya)
    return logger
