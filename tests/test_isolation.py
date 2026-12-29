"""3 kullanıcı izolasyonu ve mesaj bütünlüğü testleri (Kriter 2 ve 3'ün uçtan uca kanıtı).

Senaryo: A, B ve C kayıtlı. A-B kanalında mesajlaşılır; C bu mesajları yalnızca şifreli (hex) görür ve
kanal anahtarını açma denemesi bile yapılmaz. Depoda bir bayt değiştirilirse "bütünlük hatası" alınır.
"""
import pytest

from app.services.errors import AccessDeniedError, ValidationError
from app.services.messaging_service import DURUM_BUTUNLUK_HATASI, DURUM_OK, DURUM_SIFRELI
from app.storage.repositories import ChannelRepository
from app.storage.schema import TABLES

PAROLA = "GucluParola1"
GIZLI_MESAJ = "Toplantı yarın saat 14:00'te, kod adı: Mavi Kuş"


@pytest.fixture()
def senaryo(servisler, db):
    for ad in ("kullanici_a", "kullanici_b", "kullanici_c"):
        servisler.accounts.register(ad, ad[-1].upper() + " Kullanıcısı", PAROLA)
    oturumlar = {ad[-1]: servisler.accounts.login(ad, PAROLA) for ad in ("kullanici_a", "kullanici_b", "kullanici_c")}
    kanallar = {k.code: k for k in ChannelRepository(db).list_all()}
    return oturumlar, kanallar


def _ab(kanallar):
    return kanallar["kullanici_a-kullanici_b"]


def test_a_gonderir_b_ve_a_okur(servisler, senaryo):
    o, k = senaryo
    servisler.messaging.send_message(o["a"], _ab(k).id, GIZLI_MESAJ)
    for okuyan in ("a", "b"):
        mesajlar = servisler.messaging.read_channel(o[okuyan], _ab(k).id)
        assert len(mesajlar) == 1
        assert mesajlar[0].status == DURUM_OK and mesajlar[0].text == GIZLI_MESAJ
        assert mesajlar[0].sender_username == "kullanici_a"
    assert servisler.messaging.read_channel(o["a"], _ab(k).id)[0].is_own
    assert not servisler.messaging.read_channel(o["b"], _ab(k).id)[0].is_own


def test_c_ab_konusmasini_yalnizca_sifreli_gorur(servisler, senaryo, test_motoru):
    o, k = senaryo
    servisler.messaging.send_message(o["a"], _ab(k).id, GIZLI_MESAJ)
    servisler.messaging.send_message(o["b"], _ab(k).id, "Tamam, orada olurum.")

    acma_denemesi = {"n": 0}
    orijinal = test_motoru.unwrap_key

    def say(*args, **kwargs):
        acma_denemesi["n"] += 1
        return orijinal(*args, **kwargs)

    test_motoru.unwrap_key = say
    mesajlar = servisler.messaging.read_channel(o["c"], _ab(k).id)
    test_motoru.unwrap_key = orijinal

    assert len(mesajlar) == 2
    for m in mesajlar:
        assert m.status == DURUM_SIFRELI and m.text is None
        assert len(m.iv_hex) == 32 and len(m.mac_hex) == 64 and len(m.ciphertext_hex) % 32 == 0
        assert GIZLI_MESAJ.encode().hex() not in m.ciphertext_hex
    assert acma_denemesi["n"] == 0          # C için kanal anahtarını açma denemesi bile yapılmadı


@pytest.mark.parametrize("kanal_kodu", ["kullanici_a-kullanici_b", "kullanici_a-kullanici_c", "kullanici_b-kullanici_c"])
def test_tum_ikili_eslesmelerde_ucuncu_kisi_sifreli_gorur(servisler, senaryo, kanal_kodu):
    o, k = senaryo
    kanal = k[kanal_kodu]
    uyeler = {kanal_kodu.split("-")[0][-1], kanal_kodu.split("-")[1][-1]}
    gonderen = sorted(uyeler)[0]
    ucuncu = ({"a", "b", "c"} - uyeler).pop()
    servisler.messaging.send_message(o[gonderen], kanal.id, GIZLI_MESAJ)
    for uye in uyeler:
        assert servisler.messaging.read_channel(o[uye], kanal.id)[0].text == GIZLI_MESAJ
    m = servisler.messaging.read_channel(o[ucuncu], kanal.id)[0]
    assert m.status == DURUM_SIFRELI and m.text is None


def test_uye_olmayan_kanala_mesaj_gonderemez(servisler, senaryo):
    o, k = senaryo
    with pytest.raises(AccessDeniedError):
        servisler.messaging.send_message(o["c"], _ab(k).id, "araya girmeye çalışıyorum")


def test_kanal_listesi_uyelik_bilgisi(servisler, senaryo):
    o, _ = senaryo
    kendi = servisler.messaging.list_channels(o["c"])
    assert {g.code for g in kendi} == {"kullanici_a-kullanici_c", "kullanici_b-kullanici_c"}
    assert all(g.is_member for g in kendi)
    tumu = servisler.messaging.list_all_channels(o["c"])
    assert {g.code: g.is_member for g in tumu}["kullanici_a-kullanici_b"] is False
    assert {g.other_display_name for g in kendi} == {"A Kullanıcısı", "B Kullanıcısı"}


@pytest.mark.parametrize("metin", ["", "   ", "x" * 2001])
def test_gecersiz_mesaj_metni(servisler, senaryo, metin):
    o, k = senaryo
    with pytest.raises(ValidationError):
        servisler.messaging.send_message(o["a"], _ab(k).id, metin)


# --- Bütünlük: depoda değiştirilen kayıt çözülmez ---

@pytest.mark.parametrize("sutun", ["iv", "ciphertext", "mac", "signature"])
def test_depoda_degistirilen_bayt_butunluk_hatasi_verir(servisler, senaryo, db, sutun):
    o, k = senaryo
    servisler.messaging.send_message(o["a"], _ab(k).id, GIZLI_MESAJ)
    with db.transaction() as c:
        # Seçilen sütunun ilk baytını 1 bit değiştir (saldırganın veritabanına doğrudan müdahalesi)
        c.execute(f"UPDATE messages SET {sutun} = set_byte({sutun}, 0, get_byte({sutun}, 0) # 1)")
    m = servisler.messaging.read_channel(o["b"], _ab(k).id)[0]
    assert m.status == DURUM_BUTUNLUK_HATASI and m.text is None


def test_mesaj_baska_kanala_tasinirsa_reddedilir(servisler, senaryo, db):
    o, k = senaryo
    servisler.messaging.send_message(o["a"], _ab(k).id, GIZLI_MESAJ)
    ac = k["kullanici_a-kullanici_c"]
    with db.transaction() as c:
        c.execute("UPDATE messages SET channel_id = %s", (ac.id,))
    m = servisler.messaging.read_channel(o["a"], ac.id)[0]
    assert m.status == DURUM_BUTUNLUK_HATASI and m.text is None


def test_gonderen_degistirilirse_reddedilir(servisler, senaryo, db):
    # Saldırgan, A'nın mesajını B göndermiş gibi göstermeye çalışır
    o, k = senaryo
    servisler.messaging.send_message(o["a"], _ab(k).id, GIZLI_MESAJ)
    with db.transaction() as c:
        c.execute("UPDATE messages SET sender_id = %s", (o["b"].user.id,))
    m = servisler.messaging.read_channel(o["b"], _ab(k).id)[0]
    assert m.status == DURUM_BUTUNLUK_HATASI and m.text is None


# --- Depoda ve logda düz metin yok ---

def test_tam_senaryo_sonrasi_depoda_ve_logda_duz_metin_yok(servisler, senaryo, db, log_kaydi):
    o, k = senaryo
    servisler.messaging.send_message(o["a"], _ab(k).id, GIZLI_MESAJ)
    servisler.messaging.send_message(o["b"], _ab(k).id, "Cevap: anlaşıldı")
    servisler.messaging.read_channel(o["b"], _ab(k).id)
    servisler.messaging.read_channel(o["c"], _ab(k).id)

    depo = b""
    with db.transaction() as c:
        for tablo in TABLES:
            for satir in c.execute(f"SELECT * FROM {tablo}"):
                for d in satir:
                    depo += bytes(d) if isinstance(d, (bytes, memoryview)) else str(d).encode()
    _, satirlar = log_kaydi
    log = "\n".join(satirlar)

    for gizli in (GIZLI_MESAJ, "Mavi Kuş", "Cevap: anlaşıldı", PAROLA):
        assert gizli.encode() not in depo
        assert gizli not in log
    assert "mesaj gönderildi" in log and "kanal=kullanici_a-kullanici_b" in log   # log gerçekten yazılıyor
