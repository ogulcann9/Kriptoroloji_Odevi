"""Bu cihazdaki arayüz tercihi: otomatik oturum kilidi süresi (kullanıcı başına).

Dosyada yalnızca bu küçük sayı tutulur; parola, anahtar, ileti veya oturum bilgisi hiçbir zaman yazılmaz.
Tema seçimi zaten hesapla birlikte veritabanında saklanır. Dosya kullanıcı profilinde (%APPDATA%\\Muhur)
durur: proje klasörüne, Git'e ve teslim ZIP'ine girmez. Elle bozulan dosya uygulamayı çökertmez; geçersiz
değerler yok sayılır ve varsayılana dönülür. `yol=None` bellekte çalışır (testler dosyaya yazmaz).
"""
import json
import os
from pathlib import Path

from .remembered_accounts import varsayilan_yol

KILIT_SECENEKLERI = (5, 15, 0)                  # dakika; 0 = kapalı
VARSAYILAN_KILIT = 15


def tercih_yolu() -> Path:
    return varsayilan_yol().with_name("tercihler.json")


class Preferences:
    def __init__(self, yol: Path | None | str = "varsayilan") -> None:
        self.path = tercih_yolu() if yol == "varsayilan" else (Path(yol) if yol else None)
        self._bellek: dict = {}

    def _oku(self) -> dict:
        if self.path is None:
            return self._bellek
        try:
            veri = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
        kullanicilar = veri.get("kullanicilar") if isinstance(veri, dict) else None
        return kullanicilar if isinstance(kullanicilar, dict) else {}

    def _kayit(self, kullanici: str) -> dict:
        k = self._oku().get(kullanici)
        return k if isinstance(k, dict) else {}

    def lock_minutes(self, kullanici: str) -> int:
        deger = self._kayit(kullanici).get("kilit_dk")
        return deger if deger in KILIT_SECENEKLERI and not isinstance(deger, bool) else VARSAYILAN_KILIT

    def set_lock_minutes(self, kullanici: str, dakika: int) -> None:
        if dakika not in KILIT_SECENEKLERI:
            raise ValueError("Geçersiz oturum kilidi süresi.")
        self._yaz(kullanici, kilit_dk=dakika)

    def _yaz(self, kullanici: str, **degisen) -> None:
        tumu = dict(self._oku())
        kayit = {"kilit_dk": self.lock_minutes(kullanici)}
        kayit.update(degisen)
        tumu[kullanici] = kayit
        if self.path is None:
            self._bellek = tumu
            return
        self.path.parent.mkdir(parents=True, exist_ok=True)
        gecici = self.path.with_suffix(".tmp")
        gecici.write_text(json.dumps({"kullanicilar": tumu}, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(gecici, self.path)     # yarım yazılmış dosya kalmasın
