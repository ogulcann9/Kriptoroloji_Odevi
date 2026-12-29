"""Hesap servisi testleri: kayıt, otomatik kanal/anahtar dağıtımı, tek işlemde geri alma, giriş."""
import pytest

from app.services.errors import AuthenticationError, ValidationError
from app.storage.repositories import ChannelKeyRepository, ChannelRepository, UserRepository

PAROLA = "GucluParola1"


def _kaydet(servisler, *adlar):
    return [servisler.accounts.register(ad, ad.replace("_", " ").title(), PAROLA) for ad in adlar]


def test_kayit_kullanici_olusturur_ve_parola_saklanmaz(servisler, db):
    u = servisler.accounts.register("kullanici_a", "Kullanıcı A", PAROLA)
    assert u.username == "kullanici_a" and u.display_name == "Kullanıcı A"
    assert len(u.password_salt) == 16 and len(u.password_verifier) == 32
    with db.transaction() as c:
        tum = b"".join(bytes(v) if isinstance(v, (bytes, memoryview)) else str(v).encode()
                       for v in c.execute("SELECT * FROM users").fetchone())
    assert PAROLA.encode() not in tum


def test_uc_kullanici_uc_kanal_ve_her_kanalda_iki_anahtar(servisler, db):
    a, b, c = _kaydet(servisler, "kullanici_a", "kullanici_b", "kullanici_c")
    kanallar = ChannelRepository(db).list_all()
    assert sorted(k.code for k in kanallar) == [
        "kullanici_a-kullanici_b", "kullanici_a-kullanici_c", "kullanici_b-kullanici_c"]
    anahtarlar = ChannelKeyRepository(db)
    for k in kanallar:
        uyeler = {k.user_low_id, k.user_high_id}
        for kullanici in (a, b, c):
            kayit = anahtarlar.get(k.id, kullanici.id)
            assert (kayit is not None) == (kullanici.id in uyeler)   # üçüncü kişiye kayıt HİÇ yok


def test_dorduncu_kullanici_mevcut_herkesle_kanal_acar(servisler, db):
    _kaydet(servisler, "kullanici_a", "kullanici_b", "kullanici_c", "kullanici_d")
    assert len(ChannelRepository(db).list_all()) == 6        # C(4, 2) = 6 ikili kanal


def test_kayit_hatasinda_her_sey_geri_alinir(servisler, db, test_motoru):
    _kaydet(servisler, "kullanici_a", "kullanici_b")
    orijinal = test_motoru.wrap_key
    cagri = {"n": 0}

    def ikinci_kanalda_patla(*args, **kwargs):
        cagri["n"] += 1
        if cagri["n"] == 3:                     # C'nin ikinci kanalı (B-C) kurulurken hata
            raise RuntimeError("yapay hata")
        return orijinal(*args, **kwargs)

    test_motoru.wrap_key = ikinci_kanalda_patla
    with pytest.raises(RuntimeError):
        servisler.accounts.register("kullanici_c", "Kullanıcı C", PAROLA)
    test_motoru.wrap_key = orijinal

    assert UserRepository(db).get_by_username("kullanici_c") is None
    assert len(ChannelRepository(db).list_all()) == 1          # yalnızca A-B kaldı; A-C de geri alındı


@pytest.mark.parametrize("ad, gorunen, parola", [
    ("ab", "X", PAROLA),                   # kullanıcı adı çok kısa
    ("Buyuk", "X", PAROLA),                # büyük harf
    ("ışık", "X", PAROLA),                 # Türkçe karakter (I/ı tuzağı nedeniyle ASCII kuralı)
    ("kullanici_x", "", PAROLA),           # boş görünen ad
    ("kullanici_x", "X" * 51, PAROLA),     # çok uzun görünen ad
    ("kullanici_x", "X", "kisa1"),         # parola en az 8 karakter
])
def test_gecersiz_kayit_bilgisi(servisler, ad, gorunen, parola):
    with pytest.raises(ValidationError):
        servisler.accounts.register(ad, gorunen, parola)


def test_ayni_kullanici_adi_reddedilir(servisler):
    _kaydet(servisler, "kullanici_a")
    with pytest.raises(ValidationError):
        servisler.accounts.register("kullanici_a", "Başka", PAROLA)


def test_turkce_gorunen_ad_desteklenir(servisler):
    u = servisler.accounts.register("ogulcan", "Oğulcan Işıkçı", PAROLA)
    assert u.display_name == "Oğulcan Işıkçı"


def test_giris_basarili_oturum_gizli_anahtarlari_acar(servisler):
    _kaydet(servisler, "kullanici_a")
    oturum = servisler.accounts.login("kullanici_a", PAROLA)
    assert oturum.user.username == "kullanici_a"
    assert oturum.wrap_private_key.n.bit_length() == 2048
    assert oturum.sign_private_key.n != oturum.wrap_private_key.n   # anahtar ayrımı: iki ayrı çift


def test_yanlis_parola_ve_olmayan_kullanici_ayni_hatayi_verir(servisler):
    _kaydet(servisler, "kullanici_a")
    with pytest.raises(AuthenticationError) as yanlis:
        servisler.accounts.login("kullanici_a", "YanlisParola1")
    with pytest.raises(AuthenticationError) as olmayan:
        servisler.accounts.login("boyle_biri_yok", PAROLA)
    assert str(yanlis.value) == str(olmayan.value)   # kullanıcı adı var mı yok mu belli edilmez


def test_oturum_kapatma_anahtarlari_bellekten_siler(servisler):
    _kaydet(servisler, "kullanici_a")
    oturum = servisler.accounts.login("kullanici_a", PAROLA)
    oturum.close()
    assert oturum.wrap_private_key is None and oturum.sign_private_key is None


def test_kayit_ilerleme_adimlari_sirayla_bildirilir(servisler):
    from app.services import account_service as h
    adimlar = []
    servisler.accounts.register("kullanici_a", "Kullanıcı A", PAROLA, ilerleme=adimlar.append)
    assert adimlar == [h.ADIM_SARMALAMA_ANAHTARI, h.ADIM_IMZA_ANAHTARI, h.ADIM_PAROLA, h.ADIM_KANALLAR, h.ADIM_TAMAM]
