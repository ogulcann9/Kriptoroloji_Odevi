"""Tek tıkla kurulum: ilk_kurulum.py (.env üretimi), init_db.py (veritabanlarını kendisi kurar) ve baslat.bat."""
import os
from pathlib import Path

import psycopg
import pytest

PROJE = Path(__file__).resolve().parent.parent

ORNEK = """# yorum satiri
DB_HOST=localhost
DB_PORT=5432
DB_NAME=kriptoloji_db
DB_TEST_NAME=kriptoloji_test
DB_USER=postgres
DB_PASSWORD=<postgres_parolaniz>

DEMO_PASSWORD_A=<kullanici_a_parolasi>
DEMO_PASSWORD_B=<kullanici_b_parolasi>
DEMO_PASSWORD_C=<kullanici_c_parolasi>
"""


def test_env_icerigi_parolayi_ve_demo_parolalarini_yazar():
    import ilk_kurulum
    icerik = ilk_kurulum.env_icerigi(ORNEK, "p@ss w%rd!^&")
    satirlar = icerik.splitlines()
    assert "DB_PASSWORD=p@ss w%rd!^&" in satirlar
    assert "DEMO_PASSWORD_A=kullanici_a1234" in satirlar
    assert "DEMO_PASSWORD_B=kullanici_b1234" in satirlar
    assert "DEMO_PASSWORD_C=kullanici_c1234" in satirlar
    assert "DB_NAME=kriptoloji_db" in satirlar and "# yorum satiri" in satirlar
    assert "<" not in icerik


def test_uretilen_env_ayar_okuyucusuyla_okunur(tmp_path):
    import ilk_kurulum
    from app.common.config import load_settings
    yol = tmp_path / ".env"
    yol.write_text(ilk_kurulum.env_icerigi(ORNEK, "gizli#deger"), encoding="utf-8")
    ayar = load_settings(yol)
    assert ayar.db_password == "gizli#deger"
    assert ayar.demo_passwords == {"a": "kullanici_a1234", "b": "kullanici_b1234", "c": "kullanici_c1234"}


def test_parola_dene_dogru_ve_yanlis(ayarlar):
    import ilk_kurulum
    assert ilk_kurulum.parola_dene(ayarlar.db_host, ayarlar.db_port, ayarlar.db_user, ayarlar.db_password) == "tamam"
    assert ilk_kurulum.parola_dene(ayarlar.db_host, ayarlar.db_port, ayarlar.db_user, "kesinlikle-yanlis-9x") == "yanlis"


def test_parola_dene_kapali_sunucu():
    import ilk_kurulum
    # Kullanılmayan bir port: PostgreSQL kapalıymış gibi davranır
    assert ilk_kurulum.parola_dene("127.0.0.1", 1, "postgres", "x") == "baglanti"


def _ornek_klasor(tmp_path):
    (tmp_path / ".env.example").write_text(ORNEK, encoding="utf-8")
    return tmp_path


def test_kurulum_uc_yanlis_denemede_env_olusturmaz(tmp_path, ayarlar, capsys):
    import ilk_kurulum
    kok = _ornek_klasor(tmp_path)
    girdiler = iter(["yanlis1", "yanlis2", "yanlis3", ayarlar.db_password])
    kod = ilk_kurulum.kur(kok, oku=lambda _: next(girdiler))
    assert kod == 1
    assert not (kok / ".env").exists()
    assert "3" in capsys.readouterr().out


def test_kurulum_ikinci_denemede_dogru_parola_env_yazar(tmp_path, ayarlar):
    import ilk_kurulum
    kok = _ornek_klasor(tmp_path)
    girdiler = iter(["yanlis1", ayarlar.db_password])
    assert ilk_kurulum.kur(kok, oku=lambda _: next(girdiler)) == 0
    from app.common.config import load_settings
    assert load_settings(kok / ".env").db_password == ayarlar.db_password


def test_kurulum_env_varsa_dokunmaz(tmp_path):
    import ilk_kurulum
    kok = _ornek_klasor(tmp_path)
    (kok / ".env").write_text("DOKUNMA=1\n", encoding="utf-8")
    assert ilk_kurulum.kur(kok, oku=lambda _: pytest.fail("parola sorulmamalı")) == 0
    assert (kok / ".env").read_text(encoding="utf-8") == "DOKUNMA=1\n"


def test_kurulum_sunucu_kapaliysa_parola_sormaya_devam_etmez(tmp_path, monkeypatch, capsys):
    import ilk_kurulum
    kok = _ornek_klasor(tmp_path)
    monkeypatch.setattr(ilk_kurulum, "parola_dene", lambda *a: "baglanti")
    sayac = []
    kod = ilk_kurulum.kur(kok, oku=lambda _: sayac.append(1) or "x")
    assert kod == 2 and len(sayac) == 1
    assert "PostgreSQL" in capsys.readouterr().out
    assert not (kok / ".env").exists()


def _veritabani_var_mi(ayarlar, ad):
    with psycopg.connect(host=ayarlar.db_host, port=ayarlar.db_port, user=ayarlar.db_user,
                         password=ayarlar.db_password, dbname="postgres", autocommit=True) as b:
        return b.execute("SELECT 1 FROM pg_database WHERE datname = %s", (ad,)).fetchone() is not None


def _veritabani_sil(ayarlar, ad):
    with psycopg.connect(host=ayarlar.db_host, port=ayarlar.db_port, user=ayarlar.db_user,
                         password=ayarlar.db_password, dbname="postgres", autocommit=True) as b:
        b.execute(f'DROP DATABASE IF EXISTS "{ad}" WITH (FORCE)')


def test_init_db_uygulama_ve_test_veritabanini_kendisi_kurar_ve_tekrar_calisir(ayarlar, monkeypatch, capsys):
    import init_db
    ad, test_ad = "muhur_gecici_kurulum_db", "muhur_gecici_kurulum_test"
    monkeypatch.setenv("DB_NAME", ad)
    monkeypatch.setenv("DB_TEST_NAME", test_ad)
    try:
        assert init_db.main(["--demo-yok"]) == 0
        assert _veritabani_var_mi(ayarlar, ad) and _veritabani_var_mi(ayarlar, test_ad)
        assert init_db.main(["--demo-yok"]) == 0      # ikinci çalıştırma hata vermez
        assert "zaten" in capsys.readouterr().out
    finally:
        _veritabani_sil(ayarlar, ad)
        _veritabani_sil(ayarlar, test_ad)


def test_init_db_yanlis_parolada_env_silme_onerir(monkeypatch, capsys):
    import init_db
    monkeypatch.setenv("DB_PASSWORD", "kesinlikle-yanlis-9x")
    assert init_db.main(["--demo-yok"]) != 0
    cikti = capsys.readouterr().out
    assert ".env dosyasını silip" in cikti and "baslat.bat" in cikti


def test_init_db_sunucu_kapaliysa_anlasilir_mesaj(monkeypatch, capsys):
    import init_db
    monkeypatch.setenv("DB_PORT", "1")
    assert init_db.main(["--demo-yok"]) != 0
    assert "PostgreSQL" in capsys.readouterr().out


def test_baslat_bat_tek_giris_noktasi():
    bat = (PROJE / "baslat.bat").read_text(encoding="utf-8")
    for parca in ("python -c", "py -3", "(3, 11)", "-m venv .venv", "pip install -r requirements.txt",
                  'rmdir /s /q ".venv"', "ilk_kurulum.py", "init_db.py", "pause",
                  'start "" ".venv\\Scripts\\pythonw.exe" -m app.main'):
        assert parca in bat, parca
    assert "pip install -q" not in bat and "set /p" not in bat.lower()
    # Sıra: Python kontrolü -> venv -> .env -> veritabanı -> uygulama
    komutlar = "\n".join(s for s in bat.splitlines() if not s.lstrip().lower().startswith("rem "))
    sira = [komutlar.index(p) for p in ("py -3", "-m venv .venv", "ilk_kurulum.py", "init_db.py", "pythonw.exe")]
    assert sira == sorted(sira)


def test_baslat_bat_uzun_klasor_yolunda_kurulumdan_once_uyarir():
    # PyQt6 paketindeki en uzun dosya, .venv altında ~144 karakterlik göreli yola sahip; Windows'ta uzun yol
    # desteği kapalıyken tam yol 259 karakteri aşarsa pip kurulumu yarıda kırılır. Kurulum gerekiyorsa
    # baslat.bat önce yolu ölçmeli ve anlaşılır bir mesajla durmalı.
    bat = (PROJE / "baslat.bat").read_text(encoding="utf-8")
    assert "len(os.getcwd())" in bat and "259" in bat and ":yol_uzun" in bat
    komutlar = "\n".join(s for s in bat.splitlines() if not s.lstrip().lower().startswith("rem "))
    assert komutlar.index("len(os.getcwd())") < komutlar.index("-m venv .venv") < komutlar.index("pip install")
