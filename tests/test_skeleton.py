"""Faz 1 iskelet testleri: katmanlar içe aktarılabiliyor ve ana pencere oluşturulabiliyor."""
import importlib

import pytest

KATMANLAR = [
    "app", "app.crypto_engine", "app.storage", "app.services",
    "app.controllers", "app.ui", "app.common",
]


@pytest.mark.parametrize("modul", KATMANLAR)
def test_katman_ice_aktarilabiliyor(modul):
    assert importlib.import_module(modul) is not None


def test_ana_pencere_aciliyor(qapp, denetleyiciler):
    from app.ui.main_window import MainWindow, PENCERE_BASLIGI

    pencere = MainWindow(*denetleyiciler)
    pencere.show()
    qapp.processEvents()
    assert pencere.isVisible()
    assert pencere.windowTitle() == PENCERE_BASLIGI
    pencere.close()
