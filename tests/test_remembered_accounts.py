"""'Bu cihazda hatırlanan hesaplar' deposu: yalnızca ad tutulur, bozuk dosya uygulamayı çökertmez."""
import json

from app.common.remembered_accounts import MAKS_HESAP, RememberedAccounts


def test_bos_baslar(hatirlanan):
    assert hatirlanan.all() == []


def test_hatirla_ve_listele_en_son_giren_basta(hatirlanan):
    hatirlanan.remember("kullanici_a", "Kullanıcı A")
    hatirlanan.remember("kullanici_c", "Kullanıcı C")
    hatirlanan.remember("kullanici_a", "Kullanıcı A")          # tekrar giriş: başa taşınır, çoğalmaz
    assert [h.username for h in hatirlanan.all()] == ["kullanici_a", "kullanici_c"]


def test_kalici_ve_turkce_karakter_korunur(tmp_path):
    yol = tmp_path / "alt" / "hatirlanan.json"
    RememberedAccounts(yol).remember("ayse_sahin", "Ayşe Gül Şahin")
    assert RememberedAccounts(yol).all()[0].display_name == "Ayşe Gül Şahin"


def test_unut(hatirlanan):
    hatirlanan.remember("kullanici_a", "Kullanıcı A")
    hatirlanan.remember("kullanici_b", "Kullanıcı B")
    hatirlanan.forget("kullanici_a")
    assert [h.username for h in hatirlanan.all()] == ["kullanici_b"]


def test_dosyada_yalnizca_ad_ve_gorunen_ad_var(hatirlanan):
    hatirlanan.remember("kullanici_a", "Kullanıcı A")
    veri = json.loads(hatirlanan.path.read_text(encoding="utf-8"))
    assert all(set(k) == {"username", "display_name"} for k in veri["hesaplar"])


def test_bozuk_dosya_bos_liste_verir(hatirlanan):
    hatirlanan.path.write_text("{bozuk json", encoding="utf-8")
    assert hatirlanan.all() == []
    hatirlanan.remember("kullanici_a", "Kullanıcı A")           # üzerine temiz yazılır
    assert len(hatirlanan.all()) == 1


def test_gecersiz_kayitlar_elenir(hatirlanan):
    hatirlanan.path.write_text(json.dumps({"hesaplar": [
        {"username": "Gecersiz Ad!", "display_name": "X"},
        {"username": "kullanici_a", "display_name": "Kullanıcı A"},
        {"username": "kullanici_b"},
    ]}), encoding="utf-8")
    assert [h.username for h in hatirlanan.all()] == ["kullanici_a"]


def test_en_fazla_sinirli_sayida_hesap(hatirlanan):
    for i in range(MAKS_HESAP + 3):
        hatirlanan.remember(f"kullanici_{i}", f"K {i}")
    assert len(hatirlanan.all()) == MAKS_HESAP
