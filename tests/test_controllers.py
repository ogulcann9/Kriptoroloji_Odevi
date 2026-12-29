"""Denetleyici testleri: giriş/kayıt akışı, hatırlanan hesaplar, arka plan iş parçacığı ve sohbet."""
import time

import pytest

from app.controllers.chat_controller import DURUM_OK, DURUM_SIFRELI

PAROLA = "GucluParola1"


class Kayit:
    """Sinyalleri toplar."""
    def __init__(self, *sinyaller):
        self.olaylar = []
        for ad, s in sinyaller:
            s.connect(lambda *a, _ad=ad: self.olaylar.append((_ad, a)))

    def adlar(self):
        return [o[0] for o in self.olaylar]


def _auth_kayit(auth):
    return Kayit(("yukleniyor", auth.yukleniyor), ("giris_ok", auth.giris_basarili), ("giris_hata", auth.giris_hatali),
                 ("ilerleme", auth.kayit_ilerleme), ("kayit_ok", auth.kayit_basarili), ("kayit_hata", auth.kayit_hatali))


def test_kayit_ilerleme_ve_basari(qapp, denetleyiciler):
    auth, _ = denetleyiciler
    k = _auth_kayit(auth)
    auth.register("kullanici_a", "Kullanıcı A", PAROLA, PAROLA)
    yuzdeler = [a[1] for ad, a in k.olaylar if ad == "ilerleme"]
    assert yuzdeler == sorted(yuzdeler) and yuzdeler[-1] == 100
    assert ("kayit_ok", ("kullanici_a", "Kullanıcı A")) in k.olaylar
    assert k.adlar()[0] == "yukleniyor" and ("yukleniyor", (False,)) in k.olaylar


def test_kayit_parolalar_eslesmezse_servise_gidilmez(qapp, denetleyiciler, servisler):
    auth, _ = denetleyiciler
    k = _auth_kayit(auth)
    auth.register("kullanici_a", "Kullanıcı A", PAROLA, PAROLA + "x")
    assert k.adlar() == ["kayit_hata"]
    assert "eşleşmiyor" in k.olaylar[0][1][0]


def test_kayit_kural_hatasi_anlasilir_mesaj(qapp, denetleyiciler):
    auth, _ = denetleyiciler
    k = _auth_kayit(auth)
    auth.register("Ayşe", "Ayşe", PAROLA, PAROLA)
    assert k.adlar() == ["kayit_hata"] and "Kullanıcı adı" in k.olaylar[0][1][0]


def test_giris_hatirla_secilirse_kart_olusur(qapp, denetleyiciler, hatirlanan):
    auth, _ = denetleyiciler
    auth.register("kullanici_a", "Kullanıcı A", PAROLA, PAROLA)
    auth.register("kullanici_b", "Kullanıcı B", PAROLA, PAROLA)
    k = _auth_kayit(auth)
    auth.login("kullanici_a", PAROLA, remember=True)
    assert "giris_ok" in k.adlar()
    auth.login("kullanici_b", PAROLA, remember=False)
    # Yalnızca 'hatırla' diyen A görünür; B kayıtlı olsa bile kartı yok.
    assert [h.username for h in auth.remembered()] == ["kullanici_a"]


def test_yeni_kayit_olan_kimseyi_gormez(qapp, denetleyiciler):
    auth, _ = denetleyiciler
    auth.register("kullanici_a", "Kullanıcı A", PAROLA, PAROLA)
    auth.register("kullanici_b", "Kullanıcı B", PAROLA, PAROLA)
    assert auth.remembered() == []


def test_yanlis_parola_tek_tip_mesaj_ve_kart_olusmaz(qapp, denetleyiciler):
    auth, _ = denetleyiciler
    auth.register("kullanici_a", "Kullanıcı A", PAROLA, PAROLA)
    k = _auth_kayit(auth)
    auth.login("kullanici_a", "YanlisParola9", remember=True)
    auth.login("olmayan_kisi", PAROLA, remember=True)
    hatalar = [a[0] for ad, a in k.olaylar if ad == "giris_hata"]
    assert len(hatalar) == 2 and hatalar[0] == hatalar[1]
    assert auth.remembered() == []


def test_unut(qapp, denetleyiciler):
    auth, _ = denetleyiciler
    auth.register("kullanici_a", "Kullanıcı A", PAROLA, PAROLA)
    auth.login("kullanici_a", PAROLA, remember=True)
    auth.forget("kullanici_a")
    assert auth.remembered() == []


def test_beklenmeyen_hata_ic_ayrinti_sizdirmaz(qapp, denetleyiciler, servisler, monkeypatch):
    auth, _ = denetleyiciler
    monkeypatch.setattr(servisler.accounts, "login", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("gizli-ic-ayrinti")))
    k = _auth_kayit(auth)
    auth.login("kullanici_a", PAROLA, remember=False)
    mesaj = [a[0] for ad, a in k.olaylar if ad == "giris_hata"][0]
    assert "gizli-ic-ayrinti" not in mesaj


def test_gercek_arka_plan_is_parcacigi(qapp):
    """ThreadRunner işi ana iş parçacığı dışında çalıştırır, sonucu ana iş parçacığına geri getirir."""
    import threading
    from app.controllers.background import ThreadRunner

    calisan = ThreadRunner()
    sonuc, ilerleme = {}, []
    ana = threading.get_ident()

    def is_(bildir):
        bildir("adim")
        return threading.get_ident()

    calisan.run(is_, lambda r: sonuc.update(r=r, geri=threading.get_ident()), lambda e: sonuc.update(e=e), ilerleme.append)
    bitis = time.monotonic() + 5
    while "r" not in sonuc and "e" not in sonuc and time.monotonic() < bitis:
        qapp.processEvents(); time.sleep(0.01)
    assert sonuc["r"] != ana            # iş arka planda çalıştı (arayüz donmaz)
    assert sonuc["geri"] == ana         # sonuç ana iş parçacığında işlendi
    assert ilerleme == ["adim"]


# --- Sohbet denetleyicisi ---

@pytest.fixture()
def uc_oturum(denetleyiciler, servisler):
    auth, sohbet_fabrikasi = denetleyiciler
    for h in "abc":
        auth.register(f"kullanici_{h}", f"Kullanıcı {h.upper()}", PAROLA, PAROLA)
    return {h: sohbet_fabrikasi(servisler.accounts.login(f"kullanici_{h}", PAROLA)) for h in "abc"}


def _kanal(sohbet, kod):
    return next(k for k in sohbet.channels() if k.code == kod)


def test_kanal_listesi_uyeler_once(uc_oturum):
    kanallar = uc_oturum["c"].channels()
    assert [k.is_member for k in kanallar] == [True, True, False]


def test_gonder_ve_oku(uc_oturum):
    ab = _kanal(uc_oturum["a"], "kullanici_a-kullanici_b")
    assert uc_oturum["a"].send(ab.id, "Merhaba B") is None
    m = uc_oturum["b"].messages(ab.id)[0]
    assert m.status == DURUM_OK and m.text == "Merhaba B"
    m = uc_oturum["c"].messages(ab.id)[0]
    assert m.status == DURUM_SIFRELI and m.text is None


def test_gonderme_hatasi_mesaj_olarak_doner(uc_oturum):
    ab = _kanal(uc_oturum["c"], "kullanici_a-kullanici_b")
    assert "Üyesi olmadığınız" in uc_oturum["c"].send(ab.id, "araya giriyorum")
    assert "Boş" in uc_oturum["a"].send(ab.id, "   ")


def test_kapatinca_oturum_anahtarlari_silinir(uc_oturum):
    s = uc_oturum["a"]
    s.close()
    assert s.session.wrap_private_key is None and s.session.sign_private_key is None


# --- Faz 8: ek özellikler (denetleyici) ---

def test_okunmamis_sayac_denetleyici(uc_oturum):
    ab = _kanal(uc_oturum["a"], "kullanici_a-kullanici_b")
    assert uc_oturum["a"].send(ab.id, "merhaba") is None
    assert uc_oturum["b"].unread_counts()[ab.id] == 1
    uc_oturum["b"].messages(ab.id)
    assert uc_oturum["b"].unread_counts()[ab.id] == 0


def test_tek_gorunumluk_gonder_ac_ve_ikinci_acis(uc_oturum):
    from app.controllers.chat_controller import DURUM_IMHA, DURUM_MUHURLU, DURUM_TEK_GONDERILDI
    ab = _kanal(uc_oturum["a"], "kullanici_a-kullanici_b")
    assert uc_oturum["a"].send(ab.id, "bir kez", tek_gorunum=True) is None
    assert uc_oturum["a"].messages(ab.id)[0].status == DURUM_TEK_GONDERILDI
    m = uc_oturum["b"].messages(ab.id)[0]
    assert m.status == DURUM_MUHURLU and m.text is None
    gorunum, hata = uc_oturum["b"].open_view_once(m.id)
    assert hata is None and gorunum.status == DURUM_OK and gorunum.text == "bir kez"
    gorunum, hata = uc_oturum["b"].open_view_once(m.id)
    assert gorunum is None and "imha" in hata
    assert uc_oturum["b"].messages(ab.id)[0].status == DURUM_IMHA


def test_kanal_surumu(uc_oturum):
    ab = _kanal(uc_oturum["a"], "kullanici_a-kullanici_b")
    once = uc_oturum["b"].revision(ab.id)
    uc_oturum["a"].send(ab.id, "yeni")
    assert uc_oturum["b"].revision(ab.id) != once


def test_tema_degistirme(uc_oturum):
    s = uc_oturum["a"]
    assert s.theme == "koyu"
    assert s.set_theme("acik") is None and s.theme == "acik"
    assert s.set_theme("mor") is not None


def test_parola_degistirme_sinyalleri(qapp, uc_oturum, servisler):
    s = uc_oturum["a"]
    k = Kayit(("yuk", s.yukleniyor), ("ok", s.parola_degisti), ("hata", s.parola_hatali))
    s.change_password("YanlisParola9", "YeniParola2", "YeniParola2")
    assert k.adlar()[-1] == "hata" and "Mevcut" in k.olaylar[-1][1][0]
    s.change_password(PAROLA, "YeniParola2", "YeniParola2x")
    assert k.adlar()[-1] == "hata"
    s.change_password(PAROLA, "YeniParola2", "YeniParola2")
    assert k.adlar()[-1] == "ok" and ("yuk", (True,)) in k.olaylar and ("yuk", (False,)) in k.olaylar
    assert servisler.accounts.login("kullanici_a", "YeniParola2")


def test_kilit_mesaji_giris_ekranina_iletilir(qapp, denetleyiciler):
    from app.services.account_service import KILIT_ESIGI
    auth, _ = denetleyiciler
    auth.register("kullanici_a", "Kullanıcı A", PAROLA, PAROLA)
    k = _auth_kayit(auth)
    for _ in range(KILIT_ESIGI):
        auth.login("kullanici_a", "YanlisParola9", remember=False)
    auth.login("kullanici_a", PAROLA, remember=False)
    assert "dakika" in k.olaylar[-1][1][0] and k.olaylar[-1][0] == "giris_hata"
