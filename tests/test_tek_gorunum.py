"""Tek görünümlük ileti (view-once) ve kriptografik imha.

Güvenlik gerekçeleri (rapordaki "ek güvenlik katmanı" anlatımının kanıtı):
- Tek görünümlük bayrağı ek veriye (`|once`) bağlanır; HMAC-SHA256 ve RSA-PSS imzası bu veri üzerinden
  hesaplanır. Veritabanında bayrak kaldırılırsa (ileti kalıcı yapılmak istenirse) ya da kalıcı iletiye
  eklenirse doğrulama başarısız olur, düz metin üretilmez.
- Alıcı iletiyi açtığı anda (aynı veritabanı işleminde, yalnızca bir kez kazanılabilen koşullu UPDATE ile)
  satırın iv, ciphertext ve mac alanları NULL yapılır: kanal anahtarı ele geçse bile ileti artık çözülemez.
- Gönderen kendi tek görünümlük iletisini de açamaz; üye olmayan kişi hiç açamaz (anahtar açma denemesi yok).
"""
import pytest
from PyQt6.QtCore import Qt
from PyQt6.QtTest import QTest

from app.services import messaging_service as ms
from app.services.errors import AccessDeniedError, ValidationError, ViewOnceError
from app.storage.repositories import ChannelRepository
from app.storage.schema import migrate_schema
from tests.test_ui import GIZLI, giris_yap, pencere, tum_metinler, uc_kullanici  # noqa: F401

PAROLA = "GucluParola1"
AB = "kullanici_a-kullanici_b"


@pytest.fixture()
def uc(servisler, db):
    for h in "abc":
        servisler.accounts.register(f"kullanici_{h}", f"Kullanıcı {h.upper()}", PAROLA)
    return {k.code: k.id for k in ChannelRepository(db).list_all()}


def giris(servisler, h):
    return servisler.accounts.login(f"kullanici_{h}", PAROLA)


def _satir(db, mesaj_id):
    with db.transaction() as c:
        return c.execute("SELECT iv, ciphertext, mac, signature, view_once, destroyed_at FROM messages "
                         "WHERE id = %s", (mesaj_id,)).fetchone()


# --- Ek veri ---

def test_ek_veri_tek_gorunum_bayragini_icerir():
    assert ms.associated_data("a-b", "a") == b"a-b|a"
    assert ms.associated_data("a-b", "a", tek_gorunum=True) == b"a-b|a|once"


# --- Oluşturma ---

def test_tek_gorunumluk_ileti_olusturulur_ve_muhurlu_gorunur(servisler, uc, db):
    a, b, c = giris(servisler, "a"), giris(servisler, "b"), giris(servisler, "c")
    gonderilen = servisler.messaging.send_message(a, uc[AB], GIZLI, tek_gorunum=True)
    assert gonderilen.view_once and gonderilen.status == ms.DURUM_TEK_GONDERILDI and gonderilen.text is None
    alici = servisler.messaging.read_channel(b, uc[AB])[0]
    assert alici.status == ms.DURUM_MUHURLU and alici.text is None and alici.view_once   # açılmadan çözülmez
    kendi = servisler.messaging.read_channel(a, uc[AB])[0]
    assert kendi.status == ms.DURUM_TEK_GONDERILDI and kendi.text is None
    ucuncu = servisler.messaging.read_channel(c, uc[AB])[0]
    assert ucuncu.status == ms.DURUM_SIFRELI and ucuncu.view_once and ucuncu.ciphertext_hex
    iv, sifreli, mac, imza, bayrak, imha = _satir(db, gonderilen.id)
    assert bayrak is True and imha is None and len(iv) == 16 and len(mac) == 32 and len(imza) == 256
    assert GIZLI.encode("utf-8") not in bytes(sifreli)


# --- Bir kez okuma ve kriptografik imha ---

def test_bir_kez_okunur_ve_sifreli_veri_imha_edilir(servisler, uc, db):
    a, b, c = giris(servisler, "a"), giris(servisler, "b"), giris(servisler, "c")
    m = servisler.messaging.send_message(a, uc[AB], GIZLI, tek_gorunum=True)
    acilan = servisler.messaging.open_view_once(b, m.id)
    assert acilan.status == ms.DURUM_OK and acilan.text == GIZLI
    iv, sifreli, mac, imza, bayrak, imha = _satir(db, m.id)
    assert iv is None and sifreli is None and mac is None and imha is not None and bayrak is True
    for oturum in (a, b, c):                                    # herkes için artık yalnızca "imha edildi"
        g = servisler.messaging.read_channel(oturum, uc[AB])[0]
        assert g.status == ms.DURUM_IMHA and g.text is None and g.iv_hex == g.ciphertext_hex == g.mac_hex == ""


def test_ikinci_kez_okuma_reddedilir(servisler, uc):
    a, b = giris(servisler, "a"), giris(servisler, "b")
    m = servisler.messaging.send_message(a, uc[AB], GIZLI, tek_gorunum=True)
    servisler.messaging.open_view_once(b, m.id)
    with pytest.raises(ViewOnceError) as hata:
        servisler.messaging.open_view_once(b, m.id)
    assert "imha" in str(hata.value)


def test_gonderen_ucuncu_kisi_ve_normal_ileti_acamaz(servisler, uc, db):
    a, b, c = giris(servisler, "a"), giris(servisler, "b"), giris(servisler, "c")
    m = servisler.messaging.send_message(a, uc[AB], GIZLI, tek_gorunum=True)
    with pytest.raises(ViewOnceError):
        servisler.messaging.open_view_once(a, m.id)              # gönderen kendi iletisini açamaz
    with pytest.raises(AccessDeniedError):
        servisler.messaging.open_view_once(c, m.id)              # üye olmayan: anahtar açma denemesi yok
    assert _satir(db, m.id)[1] is not None                       # başarısız denemeler imha etmez
    normal = servisler.messaging.send_message(a, uc[AB], "kalıcı")
    with pytest.raises(ValidationError):
        servisler.messaging.open_view_once(b, normal.id)


def test_es_zamanli_ikinci_acis_imhayi_kaybeder(servisler, uc):
    """Koşullu UPDATE yalnızca bir kez kazanılır: imha başka yerde olduysa çözülen metin geri verilmez."""
    a, b = giris(servisler, "a"), giris(servisler, "b")
    m = servisler.messaging.send_message(a, uc[AB], GIZLI, tek_gorunum=True)
    servisler.messaging._mesajlar.destroy(m.id)
    assert servisler.messaging._mesajlar.destroy(m.id) is False
    with pytest.raises(ViewOnceError):
        servisler.messaging.open_view_once(b, m.id)


def test_imha_kanal_surumunu_degistirir_ve_loga_metin_yazmaz(servisler, uc, log_kaydi):
    a, b = giris(servisler, "a"), giris(servisler, "b")
    m = servisler.messaging.send_message(a, uc[AB], GIZLI, tek_gorunum=True)
    once = servisler.messaging.channel_revision(uc[AB])
    servisler.messaging.open_view_once(b, m.id)
    assert servisler.messaging.channel_revision(uc[AB]) != once   # gönderenin ekranı yoklamada tazelenir
    log = "\n".join(log_kaydi[1])
    assert GIZLI not in log and f"id={m.id}" in log and "imha" in log


# --- Bayrak bütünlüğü: HMAC + RSA-PSS ---

def test_bayrak_kaldirilirsa_butunluk_hatasi(servisler, uc, db):
    """Saldırgan bayrağı false yaparak iletiyi kalıcı hâle getirmeye çalışır: ek veri değişir, doğrulama bozulur."""
    a, b = giris(servisler, "a"), giris(servisler, "b")
    m = servisler.messaging.send_message(a, uc[AB], GIZLI, tek_gorunum=True)
    with db.transaction() as c:
        c.execute("UPDATE messages SET view_once = false WHERE id = %s", (m.id,))
    g = servisler.messaging.read_channel(b, uc[AB])[0]
    assert g.status == ms.DURUM_BUTUNLUK_HATASI and g.text is None


def test_kalici_iletiye_bayrak_eklenirse_acilamaz_ve_imha_edilmez(servisler, uc, db):
    a, b = giris(servisler, "a"), giris(servisler, "b")
    m = servisler.messaging.send_message(a, uc[AB], GIZLI)
    with db.transaction() as c:
        c.execute("UPDATE messages SET view_once = true WHERE id = %s", (m.id,))
    assert servisler.messaging.read_channel(b, uc[AB])[0].status == ms.DURUM_MUHURLU
    g = servisler.messaging.open_view_once(b, m.id)
    assert g.status == ms.DURUM_BUTUNLUK_HATASI and g.text is None
    assert _satir(db, m.id)[1] is not None                       # doğrulanamayan kayıt imha edilmez


def test_degistirilmis_tek_gorunum_sifreli_metni_imha_edilmez(servisler, uc, db):
    a, b = giris(servisler, "a"), giris(servisler, "b")
    m = servisler.messaging.send_message(a, uc[AB], GIZLI, tek_gorunum=True)
    with db.transaction() as c:
        c.execute("UPDATE messages SET mac = %s WHERE id = %s", (bytes(32), m.id))
    assert servisler.messaging.open_view_once(b, m.id).status == ms.DURUM_BUTUNLUK_HATASI
    assert _satir(db, m.id)[5] is None


# --- Şema ---

def test_imha_tutarlilik_kisiti(servisler, uc, db):
    import psycopg
    a = giris(servisler, "a")
    m = servisler.messaging.send_message(a, uc[AB], "kalıcı")
    with pytest.raises(psycopg.errors.CheckViolation):          # kalıcı iletinin şifreli verisi boşaltılamaz
        with db.transaction() as c:
            c.execute("UPDATE messages SET iv = NULL, ciphertext = NULL, mac = NULL, destroyed_at = now() "
                      "WHERE id = %s", (m.id,))


def test_eski_semadan_gecis(db):
    """Süreli mesaj sütunlu eski şema yerinde yükseltilir; ikinci çalıştırma bir şey değiştirmez."""
    with db.transaction() as c:
        c.execute("ALTER TABLE messages DROP CONSTRAINT messages_imha_tutarli")
        c.execute("ALTER TABLE messages DROP COLUMN view_once, DROP COLUMN destroyed_at")
        c.execute("ALTER TABLE messages ADD COLUMN expires_at TIMESTAMPTZ")
        c.execute("ALTER TABLE messages ALTER COLUMN iv SET NOT NULL, ALTER COLUMN ciphertext SET NOT NULL, "
                  "ALTER COLUMN mac SET NOT NULL")
    for _ in range(2):
        with db.transaction() as c:
            migrate_schema(c)
    with db.transaction() as c:
        sutunlar = {r[0]: r[1] for r in c.execute(
            "SELECT column_name, is_nullable FROM information_schema.columns WHERE table_name = 'messages'")}
        kisit = c.execute("SELECT count(*) FROM pg_constraint WHERE conname = 'messages_imha_tutarli'").fetchone()[0]
    assert "expires_at" not in sutunlar and sutunlar["view_once"] == "NO" and sutunlar["iv"] == "YES"
    assert kisit == 1


# --- Arayüz ---

def _gonder(ana, metin, tek=False):
    if tek:
        ana.tek_dugmesi.click()
    ana.mesaj_kutusu.setText(metin); ana.gonder_dugmesi.click()


def _son_satir(ana):
    return ana.mesaj_alani.satirlar()[-1]


def _altin_piksel_orani(w) -> float:
    """Düğmenin çizimindeki şampanya altını (#D4AF37'ye yakın) piksellerin oranı."""
    resim = w.grab().toImage()
    altin = toplam = 0
    for x in range(resim.width()):
        for y in range(resim.height()):
            c = resim.pixelColor(x, y)
            toplam += 1
            if c.alpha() > 100 and abs(c.red() - 212) < 40 and abs(c.green() - 175) < 40 and c.blue() < 120:
                altin += 1
    return altin / max(1, toplam)


def test_kapsulde_tek_gorunum_dugmesi(pencere, uc_kullanici):
    giris_yap(pencere, "kullanici_a")
    a = pencere.ana
    assert not hasattr(a, "sure_secici")                          # süreli mesaj kaldırıldı
    a.open_channel_by_code(AB)
    d = a.tek_dugmesi
    sira = [a.kapsul.yerlesim.itemAt(i).widget() for i in range(a.kapsul.yerlesim.count())]
    assert sira.index(d) == sira.index(a.mesaj_kutusu) - 1        # yazı alanının hemen solunda
    assert sira.index(d) == 0                                     # eski süre seçicinin yeri
    assert d.isCheckable() and d.text() == ""                     # Unicode ① yok: QPainter ile vektörel çizim
    assert _altin_piksel_orani(d) < 0.02                          # pasif: gümüş-mavi
    d.click()
    assert _altin_piksel_orani(d) > 0.05                          # aktif: şampanya altını
    assert d.isChecked() and d.property("aktif") is True and a.kapsul.tek_mod
    _gonder(a, GIZLI)
    assert not d.isChecked() and not a.kapsul.tek_mod              # gönderimden sonra normal moda döner
    assert d.property("aktif") is False


def test_gonderen_durum_karti_gorur(pencere, uc_kullanici):
    giris_yap(pencere, "kullanici_a")
    a = pencere.ana
    a.open_channel_by_code(AB)
    _gonder(a, GIZLI, tek=True)
    satir = _son_satir(a)
    assert satir.kendi and satir.balon.objectName() == "tekGonderildi"
    assert "Tek görünümlük ileti gönderildi" in tum_metinler(satir) and "imha" in tum_metinler(satir)
    assert GIZLI not in tum_metinler(pencere)


def test_alici_muhurlu_karti_acar_ve_imha_eder(pencere, uc_kullanici, db, qapp):
    giris_yap(pencere, "kullanici_a")
    pencere.ana.open_channel_by_code(AB)
    _gonder(pencere.ana, GIZLI, tek=True)
    pencere.ana.kullanici_degistir.click()
    giris_yap(pencere, "kullanici_b")
    b = pencere.ana
    b.open_channel_by_code(AB)
    satir = _son_satir(b)
    assert satir.balon.objectName() == "muhurluKart"
    assert "Tek Görünümlük Şifreli İleti" in tum_metinler(satir) and "Açmak için tıklayın" in tum_metinler(satir)
    assert GIZLI not in tum_metinler(pencere)
    QTest.mouseClick(satir.balon, Qt.MouseButton.LeftButton)       # bellekte çözülür, depoda imha edilir
    satir = _son_satir(b)
    assert GIZLI in tum_metinler(satir) and satir.balon.imha_dugmesi.isVisible()
    with db.transaction() as c:
        assert c.execute("SELECT count(*) FROM messages WHERE ciphertext IS NULL").fetchone()[0] == 1
    b.poll(); qapp.processEvents()                                 # yoklama açık metni ekrandan düşürmez
    assert GIZLI in tum_metinler(_son_satir(b))
    _son_satir(b).balon.imha_dugmesi.click()                       # Okundu / İmha et
    assert GIZLI not in tum_metinler(pencere)
    assert "İleti imha edildi" in tum_metinler(_son_satir(b)) and _son_satir(b).balon.objectName() == "imhaKarti"
    QTest.mouseClick(_son_satir(b).balon, Qt.MouseButton.LeftButton)
    assert GIZLI not in tum_metinler(pencere)                      # ikinci kez açılamaz


def test_sohbetten_ayrilinca_ileti_ekrandan_kalkar(pencere, uc_kullanici):
    giris_yap(pencere, "kullanici_a")
    pencere.ana.open_channel_by_code(AB)
    _gonder(pencere.ana, GIZLI, tek=True)
    pencere.ana.kullanici_degistir.click()
    giris_yap(pencere, "kullanici_b")
    b = pencere.ana
    b.open_channel_by_code(AB)
    QTest.mouseClick(_son_satir(b).balon, Qt.MouseButton.LeftButton)
    assert GIZLI in tum_metinler(pencere)
    b.open_channel_by_code("kullanici_b-kullanici_c")              # sohbetten ayrıl
    b.open_channel_by_code(AB)
    assert GIZLI not in tum_metinler(pencere) and "İleti imha edildi" in tum_metinler(_son_satir(b))


def test_imha_sonrasi_gonderen_ve_ucuncu_kisi(pencere, uc_kullanici):
    giris_yap(pencere, "kullanici_a")
    pencere.ana.open_channel_by_code(AB)
    _gonder(pencere.ana, GIZLI, tek=True)
    pencere.ana.kullanici_degistir.click()
    giris_yap(pencere, "kullanici_b")
    pencere.ana.open_channel_by_code(AB)
    QTest.mouseClick(_son_satir(pencere.ana).balon, Qt.MouseButton.LeftButton)
    pencere.ana.kullanici_degistir.click()
    giris_yap(pencere, "kullanici_a")
    pencere.ana.open_channel_by_code(AB)
    assert "İleti imha edildi" in tum_metinler(_son_satir(pencere.ana))
    pencere.ana.kullanici_degistir.click()
    giris_yap(pencere, "kullanici_c")
    pencere.ana.izolasyon_dugmesi.click()
    metin = tum_metinler(pencere.ana.izolasyon_paneli)
    assert "imha edildi" in metin and GIZLI not in tum_metinler(pencere)


def test_acilan_kart_ve_butunluk_balonu_tasmaz(pencere, uc_kullanici, db, qapp):
    """Dar pencerede başlık ve bütünlük hatası metni balonun içinde kırılır, sağ kenardan taşmaz."""
    from PyQt6.QtWidgets import QLabel
    giris_yap(pencere, "kullanici_a")
    pencere.ana.open_channel_by_code(AB)
    _gonder(pencere.ana, "bozulacak ileti")
    _gonder(pencere.ana, GIZLI, tek=True)
    pencere.ana.kullanici_degistir.click()
    with db.transaction() as c:
        c.execute("UPDATE messages SET ciphertext = set_byte(ciphertext, 0, get_byte(ciphertext, 0) # 1) "
                  "WHERE NOT view_once")
    giris_yap(pencere, "kullanici_b")
    b = pencere.ana
    pencere.resize(1100, 760)
    b.open_channel_by_code(AB)
    QTest.mouseClick(_son_satir(b).balon, Qt.MouseButton.LeftButton)
    for _ in range(5):
        qapp.processEvents()
    for satir in b.mesaj_alani.satirlar():
        balon = satir.balon
        assert balon.objectName() in ("butunlukHatasi", "acilanTek")
        for e in balon.findChildren(QLabel):
            if len(e.text()) > 25:
                assert e.wordWrap(), e.text()
                assert e.geometry().right() <= balon.contentsRect().right(), e.text()
        assert getattr(balon, "metin_etiketi", None) is not None
