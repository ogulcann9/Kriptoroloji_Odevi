"""Stil sayfası, proje klasörünün yolunda Türkçe harf ya da boşluk olsa da ayrıştırılabilmeli.

Teslim klasörünün adı "Mühür_Kaynak_Kod". QSS içindeki onay.svg yolu tırnaksız url(...) ile yazılırsa Qt yoldaki
"ü" harfinde ayrıştırmayı bırakır ("Could not parse stylesheet") ve ana pencerenin bütün teması düşer.
"""
import pytest
from PyQt6.QtCore import qInstallMessageHandler
from PyQt6.QtWidgets import QWidget

from app.ui import theme


@pytest.mark.parametrize("sahte_yol", [
    "C:/ogideneme/Ogulcan_Koylu_Kriptoloji_Teslim/Mühür_Kaynak_Kod/app/ui/assets/onay.svg",
    "C:/Users/Öğrenci Şahin/Masaüstü/İndirilenler ç/app/ui/assets/onay.svg",
])
@pytest.mark.parametrize("tema", ["koyu", "acik"])
def test_stil_sayfasi_turkce_ve_bosluklu_yolda_ayristirilir(qapp, sahte_yol, tema):
    uyarilar: list[str] = []
    onceki = qInstallMessageHandler(lambda tur, baglam, mesaj: uyarilar.append(mesaj))
    try:
        qss = theme.stil(tema).replace(theme._ONAY_ISARETI, sahte_yol)
        assert sahte_yol in qss
        pencere = QWidget()
        pencere.setStyleSheet(qss)
        pencere.show()
        qapp.processEvents()
        pencere.close()
    finally:
        qInstallMessageHandler(onceki)
    assert not [m for m in uyarilar if "parse" in m.lower()], uyarilar
