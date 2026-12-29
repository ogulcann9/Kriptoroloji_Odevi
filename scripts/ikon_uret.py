"""app/ui/assets/logo.svg dosyasından çok çözünürlüklü Windows ikonu (app_icon.ico) üretir.

Çalıştırma:  .venv\\Scripts\\python.exe scripts\\ikon_uret.py
ICO dosyası elle birleştirilir (ek paket gerekmez): 6 baytlık başlık, her boyut için 16 baytlık dizin girdisi
ve ardından her boyutun PNG verisi (Windows Vista'dan beri ICO içinde PNG desteklenir). Görüntüler SVG'den
her boyutta ayrı ayrı çizilir; büyütülmüş bulanık bir küçük resim kullanılmaz.
"""
import struct
import sys
from pathlib import Path

from PyQt6.QtCore import QBuffer, QByteArray, QIODevice, QRectF, Qt
from PyQt6.QtGui import QGuiApplication, QImage, QPainter
from PyQt6.QtSvg import QSvgRenderer

KOK = Path(__file__).resolve().parent.parent
SVG = KOK / "app" / "ui" / "assets" / "logo.svg"
ICO = KOK / "app" / "ui" / "assets" / "app_icon.ico"
BOYUTLAR = (16, 24, 32, 48, 64, 128, 256)


def png_verisi(cizici: QSvgRenderer, boyut: int) -> bytes:
    resim = QImage(boyut, boyut, QImage.Format.Format_ARGB32)
    resim.fill(Qt.GlobalColor.transparent)
    p = QPainter(resim)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    cizici.render(p, QRectF(0, 0, boyut, boyut))
    p.end()
    veri = QByteArray(); tampon = QBuffer(veri); tampon.open(QIODevice.OpenModeFlag.WriteOnly)
    resim.save(tampon, "PNG")
    return bytes(veri)


def ico_olustur(svg: Path = SVG, hedef: Path = ICO, boyutlar=BOYUTLAR) -> Path:
    cizici = QSvgRenderer(str(svg))
    if not cizici.isValid():
        raise ValueError(f"SVG okunamadı: {svg}")
    pngler = [png_verisi(cizici, b) for b in boyutlar]
    baslik = struct.pack("<HHH", 0, 1, len(boyutlar))          # ayrılmış, tür (1 = ikon), görüntü sayısı
    dizin, konum = b"", 6 + 16 * len(boyutlar)
    for b, png in zip(boyutlar, pngler):
        kenar = 0 if b >= 256 else b                            # 256 piksel ICO'da 0 ile gösterilir
        dizin += struct.pack("<BBBBHHII", kenar, kenar, 0, 0, 1, 32, len(png), konum)
        konum += len(png)
    hedef.write_bytes(baslik + dizin + b"".join(pngler))
    return hedef


if __name__ == "__main__":
    uygulama = QGuiApplication.instance() or QGuiApplication(sys.argv)
    print(ico_olustur())
