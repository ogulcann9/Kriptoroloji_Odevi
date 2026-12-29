"""'Bu cihazda hatırlanan hesaplar' (giriş ekranındaki kartlar).

Gizlilik kararı: giriş ekranı veritabanındaki kullanıcıları ASLA listelemez (kullanıcı adı numaralandırma /
username enumeration koruması). Kart yalnızca bu bilgisayarda 'Beni bu cihazda hatırla' kutusunu işaretleyerek
başarıyla giriş yapmış kişiler için oluşur. Dosyada yalnızca giriş adı ve görünen ad tutulur; parola, anahtar
veya oturum bilgisi hiçbir zaman yazılmaz. Dosya kullanıcı profilinde (%APPDATA%) durur: proje klasörüne,
Git'e ve teslim ZIP'ine girmez.
"""
import json
import os
import re
from dataclasses import dataclass
from pathlib import Path

MAKS_HESAP = 6
_AD_KURALI = re.compile(r"^[a-z0-9_]{3,20}$")      # servis katmanındaki kullanıcı adı kuralıyla aynı
_GORUNEN_AD_MAX = 50


def varsayilan_yol() -> Path:
    kok = os.environ.get("APPDATA") or str(Path.home() / ".config")
    return Path(kok) / "Muhur" / "hatirlanan_hesaplar.json"


@dataclass(frozen=True)
class RememberedAccount:
    username: str
    display_name: str


class RememberedAccounts:
    def __init__(self, yol: Path | None = None) -> None:
        self.path = Path(yol) if yol else varsayilan_yol()

    def all(self) -> list[RememberedAccount]:
        """Bozuk veya elle değiştirilmiş dosya uygulamayı çökertmez: geçersiz kayıtlar sessizce elenir."""
        try:
            veri = json.loads(self.path.read_text(encoding="utf-8"))
            kayitlar = veri.get("hesaplar", []) if isinstance(veri, dict) else []
        except (OSError, ValueError):
            return []
        sonuc, gorulen = [], set()
        for k in kayitlar:
            if not isinstance(k, dict):
                continue
            ad, gorunen = k.get("username"), k.get("display_name")
            if (isinstance(ad, str) and _AD_KURALI.fullmatch(ad) and ad not in gorulen
                    and isinstance(gorunen, str) and 1 <= len(gorunen) <= _GORUNEN_AD_MAX):
                sonuc.append(RememberedAccount(ad, gorunen))
                gorulen.add(ad)
        return sonuc[:MAKS_HESAP]

    def remember(self, username: str, display_name: str) -> None:
        """En son giren başa alınır; aynı hesap iki kez tutulmaz."""
        hesaplar = [h for h in self.all() if h.username != username]
        self._yaz([RememberedAccount(username, display_name)] + hesaplar)

    def forget(self, username: str) -> None:
        self._yaz([h for h in self.all() if h.username != username])

    def _yaz(self, hesaplar: list[RememberedAccount]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        veri = {"hesaplar": [{"username": h.username, "display_name": h.display_name}
                             for h in hesaplar[:MAKS_HESAP]]}
        gecici = self.path.with_suffix(".tmp")
        gecici.write_text(json.dumps(veri, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(gecici, self.path)     # yarım yazılmış dosya kalmasın
