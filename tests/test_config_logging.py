"""Ayar okuma ve düz metin sızdırmayan log filtresi (PlaintextGuardFilter) testleri."""
import logging

import pytest

from app.common.config import Settings, parse_env_file
from app.common.logging_setup import MASKE, PlaintextGuardFilter, setup_logging


# --- .env okuma ---

def test_env_dosyasi_ayristirma(tmp_path):
    dosya = tmp_path / ".env"
    dosya.write_text(
        "# yorum satırı\n\nDB_HOST=localhost\nDB_PORT = 5432\nDB_PASSWORD=\"tırnaklı değer\"\nBOS=\n",
        encoding="utf-8",
    )
    degerler = parse_env_file(dosya)
    assert degerler == {"DB_HOST": "localhost", "DB_PORT": "5432", "DB_PASSWORD": "tırnaklı değer", "BOS": ""}


def test_ayarlar_parolayi_ekrana_yazdirmaz():
    s = Settings(db_host="h", db_port=5432, db_name="d", db_test_name="t", db_user="u",
                 db_password="cok-gizli", demo_passwords={"a": "demo-gizli"})
    metin = repr(s) + str(s)
    assert "cok-gizli" not in metin and "demo-gizli" not in metin


def test_eksik_zorunlu_ayar_acik_hata_verir(tmp_path):
    from app.common.config import ConfigError, load_settings
    (tmp_path / ".env").write_text("DB_HOST=localhost\n", encoding="utf-8")
    with pytest.raises(ConfigError) as hata:
        load_settings(tmp_path / ".env")
    assert "DB_PASSWORD" in str(hata.value)


# --- PlaintextGuardFilter ---

@pytest.fixture()
def yakalanan_log():
    """Filtre takılı bir işleyiciye düşen satırları toplar."""
    satirlar = []

    class Toplayici(logging.Handler):
        def emit(self, kayit):
            satirlar.append(self.format(kayit))

    isleyici = Toplayici()
    isleyici.addFilter(PlaintextGuardFilter())
    logger = logging.getLogger("test.guard")
    logger.handlers = [isleyici]
    logger.setLevel(logging.DEBUG)
    logger.propagate = False
    yield logger, satirlar
    logger.handlers = []


@pytest.mark.parametrize("satir, gizli", [
    ("mesaj gönderildi text=Merhaba dünya", "Merhaba dünya"),
    ("giriş password=Sifre123 kullanici=ali", "Sifre123"),
    ("parola=GizliParola", "GizliParola"),
    ("plaintext: cok gizli icerik", "cok gizli icerik"),
    ("mesaj=selam nasılsın", "selam nasılsın"),
    ("anahtar=00ffaa11", "00ffaa11"),
    ("key='deadbeef'", "deadbeef"),
    ('{"password": "json-parola"}', "json-parola"),
])
def test_gizli_alanlar_maskelenir(yakalanan_log, satir, gizli):
    logger, satirlar = yakalanan_log
    logger.info(satir)
    assert gizli not in satirlar[-1]
    assert MASKE in satirlar[-1]


def test_yuzde_bicimli_argumanlar_da_maskelenir(yakalanan_log):
    logger, satirlar = yakalanan_log
    logger.info("kanal=%s text=%s", "a-b", "Gizli mesaj içeriği")
    assert "Gizli mesaj içeriği" not in satirlar[-1]
    assert "kanal=a-b" in satirlar[-1]          # gizli olmayan alanlar okunabilir kalır


def test_zararsiz_satir_degismez(yakalanan_log):
    logger, satirlar = yakalanan_log
    logger.info("mesaj kaydedildi kanal=a-b gonderen=kullanici_a id=7 iz=3f2a9c1d0b7e4a55")
    assert satirlar[-1] == "mesaj kaydedildi kanal=a-b gonderen=kullanici_a id=7 iz=3f2a9c1d0b7e4a55"


def test_istisna_metni_de_maskelenir(yakalanan_log):
    logger, satirlar = yakalanan_log
    try:
        raise ValueError("password=istisnadaki-parola")
    except ValueError:
        logger.exception("hata oluştu")
    assert "istisnadaki-parola" not in satirlar[-1]


def test_log_dosyasi_utf8_ve_filtreli(tmp_path):
    logger = setup_logging(tmp_path, ad="test.dosya")
    logger.info("Türkçe karakter: ğüşıöç text=gizli-metin")
    for h in logger.handlers:
        h.flush()
    icerik = (tmp_path / "app.log").read_text(encoding="utf-8")
    assert "ğüşıöç" in icerik and "gizli-metin" not in icerik
    for h in list(logger.handlers):
        h.close()
        logger.removeHandler(h)
