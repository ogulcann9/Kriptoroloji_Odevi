"""PBKDF2-HMAC-SHA256 hız ölçümü.

Bu bilgisayarda saniyede kaç tekrar yapılabildiğini ölçer ve giriş süresi hedefine (1-2 sn) uygun tekrar
sayısını önerir. Çalıştırma (proje klasöründe): py scripts/pbkdf2_olcum.py
"""
import statistics
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.common.crypto_params import PBKDF2_ITERATIONS  # noqa: E402
from app.crypto_engine.kdf import pbkdf2_hmac_sha256  # noqa: E402
from app.crypto_engine.rng import random_bytes  # noqa: E402

DENEME_TEKRARI = 5000
OLCUM_SAYISI = 5


def main() -> None:
    # Türkçe Windows konsolu varsayılan olarak cp1254 kullanır; Türkçe karakterler bozulmasın.
    sys.stdout.reconfigure(encoding="utf-8")
    hizlar = []
    for _ in range(OLCUM_SAYISI):
        baslangic = time.perf_counter()
        pbkdf2_hmac_sha256(b"olcum-parolasi", random_bytes(16), DENEME_TEKRARI, 32)
        hizlar.append(DENEME_TEKRARI / (time.perf_counter() - baslangic))

    hiz = statistics.median(hizlar)
    print(f"Python {sys.version.split()[0]}")
    print(f"Ölçülen hız (medyan, {OLCUM_SAYISI} ölçüm): {hiz:,.0f} tekrar/sn")
    for hedef in (1.0, 1.5, 2.0):
        print(f"  {hedef:.1f} sn hedefi için tekrar sayısı: {int(hiz * hedef):,}")
    print(f"Projede seçili değer: {PBKDF2_ITERATIONS:,} tekrar "
          f"(bu bilgisayarda yaklaşık {PBKDF2_ITERATIONS / hiz:.2f} sn)")


if __name__ == "__main__":
    main()
