"""Arayüz teması (QSS). Revize 3 paleti: mat Oxford mavisi (#002147) → gece laciverti (#050E1D) zemin, çok ince
cam kenarlıklar (beyaz %8), vurgu ve odakta şampanya altını (#D4AF37), ikincil metinlerde gümüş-mavi
(#94A3B8 / #CBD5E1). Göz yoran neon camgöbeği tonları kullanılmaz.

Bileşenler `objectName` ile biçimlenir; durum (seçili, üye, hata) Qt özellikleriyle (property) verilir.

Yazı tipleri (revize 3): başlık, marka, düğme ve kullanıcı adlarında kalın (700–800) Montserrat → Bahnschrift →
Segoe UI Semibold; gövde metinlerinde tok (500–600) Segoe UI Variable; teknik göstergelerde Cascadia Code. Bilgisayarda yüklü olmayan yazı
tipi için zincirdeki bir sonrakine düşülür; QSS'teki __BASLIK__ / __METIN__ / __MONO__ yer tutucuları stil()
çağrılırken çözülür.
"""
from pathlib import Path

VARLIKLAR = Path(__file__).resolve().parent / "assets"
# QSS içinde url("...") tırnaklı yazılır: tırnaksız yolda Türkçe harf (ör. "Mühür_Kaynak_Kod") ya da boşluk olursa
# Qt stil sayfasını ayrıştıramaz ve bütün tema düşer.
_ONAY_ISARETI = (VARLIKLAR / "onay.svg").as_posix()

UYGULAMA_ADI = "MÜHÜR"

# Avatar renk çiftleri (kullanıcı adından sabit bir sırayla seçilir; yalnızca görsel amaçlıdır).
AVATAR_RENKLERI = [
    ("#C9A54A", "#8A6A1E"), ("#5B7DB1", "#2C4775"), ("#7D8CA3", "#46536A"),
    ("#8C6A88", "#553A53"), ("#4E8A7F", "#2C5A52"), ("#A3735C", "#6A4434"),
]

OXFORD, GECE = "#002147", "#050E1D"
ALTIN, ALTIN_ACIK, ALTIN_KOYU = "#D4AF37", "#E6CB73", "#B8962E"
GUMUS, GUMUS_ACIK = "#94A3B8", "#CBD5E1"
ZEMIN = f"qlineargradient(x1:0,y1:0,x2:1,y2:1, stop:0 {GECE}, stop:1 {OXFORD})"
VURGU = f"qlineargradient(x1:0,y1:0,x2:1,y2:0, stop:0 {ALTIN_ACIK}, stop:1 {ALTIN_KOYU})"
MONO = "'__MONO__'"

BASLIK_ZINCIRI = ("Montserrat", "Bahnschrift", "Segoe UI Semibold", "Segoe UI", "Arial")
METIN_ZINCIRI = ("Segoe UI Variable Text", "Segoe UI", "Arial")
MONO_ZINCIRI = ("Cascadia Code", "Consolas", "Cascadia Mono", "Courier New")
_YAZI_TIPLERI: dict[str, str] | None = None


def yazi_tipi_sec(zincir: tuple[str, ...], yuklu: set[str]) -> str:
    """Zincirdeki ilk yüklü yazı tipi; hiçbiri yoksa son (her sistemde bulunan) yedek."""
    return next((ad for ad in zincir if ad in yuklu), zincir[-1])


def YAZI_TIPLERI() -> dict[str, str]:  # noqa: N802 — sabit gibi kullanılır
    global _YAZI_TIPLERI
    if _YAZI_TIPLERI is None:
        from PyQt6.QtGui import QFontDatabase
        from PyQt6.QtWidgets import QApplication
        yuklu = set(QFontDatabase.families()) if QApplication.instance() else set()
        sonuc = {"baslik": yazi_tipi_sec(BASLIK_ZINCIRI, yuklu), "metin": yazi_tipi_sec(METIN_ZINCIRI, yuklu),
                 "mono": yazi_tipi_sec(MONO_ZINCIRI, yuklu)}
        if not QApplication.instance():
            return sonuc                       # uygulama yokken önbelleğe alınmaz
        _YAZI_TIPLERI = sonuc
    return _YAZI_TIPLERI


QSS = f"""
* {{ font-family: '__METIN__'; }}
#kok, QMainWindow, QStackedWidget {{ background: {ZEMIN}; }}
QToolTip {{ background: #0A1628; color: #E2E8F0; border: 1px solid #22344F; padding: 4px 8px; }}
QLabel {{ color: #E2E8F0; font-size: 13px; font-weight: 500; background: transparent; }}

/* --- Ortak form ögeleri --- */
#kart {{ background: rgba(255,255,255,0.035); border: 1px solid rgba(255,255,255,0.08); border-radius: 18px; }}
#kartAyraci {{ background: rgba(255,255,255,0.06); }}
#ust {{ color: #D4AF37; font-family: '__BASLIK__'; font-size: 12px; font-weight: 800; letter-spacing: 2px; }}
#baslik {{ font-family: '__BASLIK__'; font-size: 27px; font-weight: 800; color: #ffffff; }}
#alt {{ color: #94A3B8; font-weight: 600; }}
#alanEtiket {{ color: #CBD5E1; font-family: '__BASLIK__'; font-size: 12px; font-weight: 700; letter-spacing: 0.6px; }}
#kural {{ color: #94A3B8; font-size: 11px; font-weight: 600; }}
#kural[durum="ok"] {{ color: #7FBF95; }}
#kural[durum="hata"] {{ color: #E57373; }}
#hataMetni {{ color: #E57373; font-size: 12px; font-weight: 600; }}
#bilgiMetni {{ color: #7FBF95; font-size: 12px; font-weight: 600; }}
#notMetni {{ color: #94A3B8; font-size: 11px; font-weight: 600; }}
QLineEdit {{ background: rgba(3,10,24,0.55); border: 1px solid #22344F; border-radius: 9px; min-height: 40px;
            padding: 0 12px; color: #ffffff; font-size: 14px; selection-background-color: #D4AF37; }}
QLineEdit:focus {{ border: 1px solid rgba(212,175,55,0.70); }}
QLineEdit[kompakt="true"] {{ min-height: 36px; }}
QLineEdit:disabled {{ color: #64748B; background: rgba(8,16,32,0.35); border: 1px solid #1A2A44; }}
QPushButton {{ background: {VURGU}; color: #0A1628; border: none; border-radius: 22px; min-height: 44px;
              font-family: '__BASLIK__'; font-size: 15px; font-weight: 800; letter-spacing: 1px; padding: 0 30px; }}
QPushButton:disabled {{ background: rgba(120,140,170,0.25); color: #64748B; }}
#ikincil {{ background: transparent; color: #E6CB73; border: 1px solid rgba(212,175,55,0.36); }}
#ikincil:hover {{ background: rgba(212,175,55,0.08); }}
#baglanti {{ background: transparent; color: #D4AF37; border: none; min-height: 20px; padding: 0;
            font-size: 12px; font-weight: 700; }}
#baglanti:hover {{ color: #E6CB73; background: transparent; }}
QCheckBox {{ color: #CBD5E1; font-size: 13px; spacing: 8px; }}
QCheckBox::indicator {{ width: 18px; height: 18px; border-radius: 5px; border: 1px solid #D4AF37;
                       background: rgba(8,16,32,0.65); }}
QCheckBox::indicator:checked {{ background: {VURGU}; image: url("{_ONAY_ISARETI}"); }}
QProgressBar {{ background: rgba(212,175,55,0.12); border: none; border-radius: 4px; max-height: 8px;
               min-height: 8px; }}
QProgressBar::chunk {{ background: {VURGU}; border-radius: 4px; }}

/* --- Kayıt ekranı: anahtar üretimi şeridi --- */
#serit {{ background: rgba(212,175,55,0.06); border: 1px solid rgba(212,175,55,0.32); border-radius: 12px; }}
#seritBaslik {{ color: #D4AF37; font-weight: 700; }}
#seritAlt {{ color: #94A3B8; font-size: 11px; }}
#cip {{ background: rgba(8,16,32,0.6); border: 1px solid rgba(212,175,55,0.28); border-radius: 10px;
       color: #E6CB73; font-family: {MONO}; font-size: 11px; font-weight: 600; padding: 3px 9px; }}

/* --- Giriş ekranı: hatırlanan hesap kartları --- */
#hesapKarti {{ background: rgba(255,255,255,0.05); border: 1px solid rgba(255,255,255,0.08); border-radius: 16px;
              min-height: 150px; max-height: 150px; min-width: 150px; max-width: 150px; padding: 0; }}
#hesapKarti:hover {{ background: rgba(212,175,55,0.06); }}
#hesapKarti[secili="true"] {{ background: rgba(212,175,55,0.11); border: 2px solid #D4AF37; }}
#kartAd {{ color: #F1F5F9; font-family: '__BASLIK__'; font-size: 13px; font-weight: 800; }}
#kartAlt {{ color: #94A3B8; font-family: {MONO}; font-size: 11px; }}
#kaldir {{ color: #94A3B8; font-size: 14px; font-weight: 700; background: rgba(8,16,32,0.75);
          border: 1px solid rgba(255,255,255,0.11); border-radius: 12px; min-height: 24px; max-height: 24px;
          min-width: 24px; max-width: 24px; padding: 0; }}
#kaldir:hover {{ color: #E57373; border: 1px solid #E57373; background: rgba(8,16,32,0.9); }}

/* --- Revize 2: marka, çark paneli, odak, Caps Lock, anahtar durumu şeridi --- */
#markaYazi {{ color: #ffffff; font-family: '__BASLIK__'; font-size: 18px; font-weight: 800; letter-spacing: 2px; }}
#ayrac {{ background: qlineargradient(x1:0,y1:0,x2:0,y2:1, stop:0 rgba(255,255,255,0.06), stop:0.5 rgba(255,255,255,0.13),
         stop:1 rgba(255,255,255,0.06)); }}
#kimlikBuyuk {{ color: #ffffff; font-family: '__BASLIK__'; font-size: 19px; font-weight: 800; }}
#monoKucuk {{ color: #D4AF37; font-family: {MONO}; font-size: 12px; font-weight: 600; }}
#hakMetni {{ font-family: '__BASLIK__'; font-size: 12px; font-weight: 700; letter-spacing: 0.3px; }}
#kilitSaati {{ color: #D4AF37; font-family: {MONO}; font-size: 30px; font-weight: 700; letter-spacing: 2px;
              background: rgba(0,33,71,0.55); border: 1px solid rgba(212,175,55,0.35); border-radius: 14px;
              padding: 6px 0; }}
#alanEtiket[odak="true"] {{ color: #D4AF37; }}
#capsUyari {{ color: #E6CB73; background: rgba(212,175,55,0.10); border: 1px solid rgba(212,175,55,0.40);
             border-radius: 8px; font-family: '__BASLIK__'; font-size: 12px; font-weight: 600; padding: 3px 10px; }}
#anahtarSeridi {{ background: rgba(4,10,24,0.55); border: 1px solid rgba(255,255,255,0.07); border-radius: 10px; }}
#anahtarSeridi:hover {{ border: 1px solid rgba(212,175,55,0.32); }}
#seritOzet {{ color: #CBD5E1; font-family: {MONO}; font-size: 11px; font-weight: 600; }}
#seritAyrinti {{ color: #CBD5E1; font-family: {MONO}; font-size: 11px; font-weight: 500; }}
#seritDugme {{ background: transparent; color: #D4AF37; border: none; min-height: 20px; padding: 0 2px;
              font-family: {MONO}; font-size: 11px; font-weight: 600; letter-spacing: 0; }}
#seritDugme:hover {{ color: #ffffff; background: transparent; }}
#seritYuzde {{ color: #D4AF37; font-family: {MONO}; font-size: 11px; font-weight: 700; }}
#seritCubuk {{ background: rgba(212,175,55,0.12); border: none; border-radius: 2px; max-height: 4px; min-height: 4px; }}
#seritCubuk::chunk {{ background: {VURGU}; border-radius: 2px; }}
#avatarAd {{ color: #ffffff; font-family: '__BASLIK__'; font-size: 17px; font-weight: 800; }}

/* --- Ana ekran (hibrit: zaman omurgası + cam çerçeve + yüzen kapsül) --- */
#marka {{ color: #ffffff; font-family: '__BASLIK__'; font-size: 15px; font-weight: 800; letter-spacing: 2px; }}
#ustDugme {{ background: rgba(255,255,255,0.045); color: #CBD5E1; border: 1px solid rgba(255,255,255,0.09);
            border-radius: 17px; min-height: 34px; max-height: 34px; padding: 0 16px; font-size: 12px;
            font-weight: 800; letter-spacing: 0.6px; }}
#ustDugme:hover {{ background: rgba(212,175,55,0.10); color: #E6CB73; border: 1px solid rgba(212,175,55,0.40); }}
#kimlikCipi {{ background: rgba(255,255,255,0.04); border: 1px solid rgba(255,255,255,0.08); border-radius: 19px; }}
#kimlikAd {{ color: #ffffff; font-family: '__BASLIK__'; font-size: 13px; font-weight: 800; }}
#kimlik {{ color: #D4AF37; font-family: {MONO}; font-size: 11px; font-weight: 600; }}
#ikonDugme {{ background: transparent; color: #CBD5E1; border: 1px solid rgba(255,255,255,0.10); border-radius: 15px;
             min-height: 30px; max-height: 30px; min-width: 30px; max-width: 30px; padding: 0; font-size: 14px; }}
#ikonDugme:hover {{ color: #E6CB73; border: 1px solid rgba(212,175,55,0.45); background: rgba(212,175,55,0.08); }}
#sohbetOgesi {{ background: transparent; border: 1px solid transparent; border-radius: 16px; min-height: 58px; max-height: 58px;
               padding: 0; text-align: left; }}
#sohbetOgesi:hover {{ background: rgba(255,255,255,0.04); border: 1px solid rgba(255,255,255,0.07); }}
#sohbetOgesi[secili="true"] {{ background: rgba(212,175,55,0.12); border: 1px solid rgba(212,175,55,0.45); }}
#sohbetAd {{ color: #F1F5F9; font-family: '__BASLIK__'; font-size: 13px; font-weight: 800; }}
#sohbetAlt {{ color: #94A3B8; font-family: {MONO}; font-size: 11px; }}
#oturumKarti {{ background: rgba(255,255,255,0.035); border: 1px solid rgba(255,255,255,0.08); border-radius: 18px; }}
#oturumDurum {{ color: #7FBF95; font-family: '__BASLIK__'; font-size: 12px; font-weight: 700; }}
#oturumSatiri {{ color: #CBD5E1; font-family: {MONO}; font-size: 11px; font-weight: 600; }}
#parmakIzi {{ color: #D4AF37; font-family: {MONO}; font-size: 11px; font-weight: 700; }}
#sohbetCercevesi {{ background: rgba(5,14,29,0.38); border: 1px solid rgba(255,255,255,0.08); border-radius: 26px; }}
#baslikAd {{ color: #ffffff; font-family: '__BASLIK__'; font-size: 17px; font-weight: 800; }}
#baslikAlt {{ color: #94A3B8; font-family: {MONO}; font-size: 11px; font-weight: 600; }}
QScrollArea, #mesajAlani {{ background: transparent; border: none; }}
#omurgaKaydirma > QWidget > QWidget, #izolasyonKaydirma > QWidget > QWidget {{ background: transparent; }}
QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: rgba(255,255,255,0.11); border-radius: 4px; min-height: 30px; }}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{ background: transparent; }}
#balonKarsi {{ background: rgba(255,255,255,0.05); border: 1px solid rgba(255,255,255,0.09); border-radius: 16px; }}
#balonKendi {{ background: rgba(212,175,55,0.12); border: 1px solid rgba(212,175,55,0.30); border-radius: 16px; }}
#balonKarsi:hover, #balonKendi:hover {{ border: 1px solid rgba(212,175,55,0.55); }}
#balonKarsi[secili="true"], #balonKendi[secili="true"] {{ background: rgba(212,175,55,0.20);
              border: 1px solid rgba(212,175,55,0.85); }}
#balonMetin {{ color: #F1F5F9; font-size: 13px; }}
#balonSaat {{ color: #94A3B8; font-family: {MONO}; font-size: 10px; font-weight: 600; }}
#omurgaSaat {{ color: #94A3B8; font-family: {MONO}; font-size: 11px; font-weight: 700; }}
#butunlukHatasi {{ background: rgba(248,113,113,0.08); border: 1px solid rgba(248,113,113,0.45); border-radius: 14px; }}
#butunlukHatasi[secili="true"] {{ border: 1px solid #E57373; }}
#butunlukMetni {{ color: #EBA0A0; font-size: 12px; font-weight: 600; }}
#kapsulGirdi {{ background: transparent; border: none; min-height: 34px; padding: 0 4px; font-size: 14px; }}
#kapsulGirdi:focus {{ border: none; }}
#kapsulGirdi:disabled {{ background: transparent; border: none; }}
#kapsulSayac {{ color: #94A3B8; font-family: {MONO}; font-size: 10px; font-weight: 600; }}
#muhurluKart {{ background: rgba(212,175,55,0.07); border: 1.5px solid rgba(212,175,55,0.75); border-radius: 16px; }}
#muhurluKart:hover, #muhurluKart[secili="true"] {{ background: rgba(212,175,55,0.14); border: 1.5px solid #E6CB73; }}
#tekGonderildi {{ background: rgba(212,175,55,0.05); border: 1px dashed rgba(212,175,55,0.55); border-radius: 14px; }}
#tekGonderildi[secili="true"] {{ border: 1px solid rgba(212,175,55,0.85); }}
#acilanTek {{ background: rgba(212,175,55,0.10); border: 1.5px solid #D4AF37; border-radius: 16px; }}
#imhaKarti {{ background: rgba(255,255,255,0.025); border: 1px dashed rgba(148,163,184,0.40); border-radius: 14px; }}
#imhaKarti[secili="true"] {{ border: 1px solid rgba(212,175,55,0.70); }}
#tekBaslik {{ color: #E6CB73; font-family: '__BASLIK__'; font-size: 13px; font-weight: 800; }}
#tekAlt {{ color: #CBD5E1; font-size: 11px; font-weight: 600; }}
#tekUst {{ color: #D4AF37; font-family: '__BASLIK__'; font-size: 11px; font-weight: 800; letter-spacing: 1px; }}
#imhaMetni {{ color: #94A3B8; font-size: 12px; font-weight: 700; }}
#imhaDugme {{ min-height: 30px; max-height: 30px; border-radius: 14px; padding: 0 16px; font-size: 12px; }}
#paketOk[durum="tek"] {{ color: #E6CB73; }}
#gonderDugme {{ min-height: 42px; max-height: 42px; border-radius: 21px; padding: 0 24px; font-size: 14px; }}
#paketKarti, #katmanKarti {{ background: rgba(5,14,29,0.55); border: 1px solid rgba(212,175,55,0.30);
              border-radius: 22px; }}
#katmanKarti {{ background: rgba(8,20,40,0.94); }}
#paketKaynak {{ color: #CBD5E1; font-family: {MONO}; font-size: 11px; font-weight: 600; }}
#paketAlan {{ color: #D4AF37; font-family: '__BASLIK__'; font-size: 11px; font-weight: 800; letter-spacing: 1.2px;
             padding-top: 4px; }}
#paketHex {{ color: #CBD5E1; font-family: {MONO}; font-size: 11px; }}
#paketOk {{ color: #7FBF95; font-family: '__BASLIK__'; font-size: 12px; font-weight: 700; }}
#paketOk[durum="hata"] {{ color: #E57373; }}
#paketKapat {{ background: transparent; color: #94A3B8; border: 1px solid rgba(255,255,255,0.10); border-radius: 14px;
              min-height: 28px; max-height: 28px; min-width: 28px; max-width: 28px; padding: 0; font-size: 12px; }}
#paketKapat:hover {{ color: #E6CB73; border: 1px solid rgba(212,175,55,0.45); }}
#ayarBolumu {{ background: rgba(255,255,255,0.03); border: 1px solid rgba(255,255,255,0.08); border-radius: 16px; }}
#ayarBaslik {{ color: #ffffff; font-family: '__BASLIK__'; font-size: 13px; font-weight: 800; }}
#ayarSatiri {{ color: #CBD5E1; font-size: 12px; font-weight: 600; }}
#segment {{ background: rgba(255,255,255,0.04); color: #CBD5E1; border: 1px solid rgba(255,255,255,0.09);
           border-radius: 15px; min-height: 30px; max-height: 30px; padding: 0 16px; font-size: 12px; }}
#segment:hover {{ border: 1px solid rgba(212,175,55,0.40); }}
#segment[secili="true"] {{ background: rgba(212,175,55,0.16); color: #D4AF37; border: 1px solid rgba(212,175,55,0.50); }}
#altinKucuk {{ min-height: 34px; max-height: 34px; border-radius: 17px; padding: 0 18px; font-size: 13px; }}
#kilitliAciklama {{ color: #D9B65C; font-size: 12px; font-weight: 600; }}
#kanitKutu {{ background: rgba(8,16,32,0.55); border: 1px solid rgba(212,175,55,0.20); border-radius: 12px; }}
#kanitBaslik {{ color: #F1F5F9; font-size: 13px; font-weight: 700; }}
#cozulemez {{ color: #D9B65C; font-size: 11px; }}
#hex {{ color: #CBD5E1; font-family: {MONO}; font-size: 11px; }}
#hexEtiket {{ color: #D4AF37; font-family: {MONO}; font-size: 11px; font-weight: 700; }}
#bosMetin {{ color: #94A3B8; font-size: 13px; }}

/* --- Faz 8 eklentileri (iki temada ortak) --- */
QComboBox {{ background: rgba(8,16,32,0.65); border: 1px solid #22344F; border-radius: 9px; min-height: 40px;
            padding: 0 10px; color: #E2E8F0; font-size: 12px; }}
QComboBox:disabled {{ color: #64748B; border: 1px solid #1A2A44; }}
QComboBox::drop-down {{ border: none; width: 18px; }}
QComboBox QAbstractItemView {{ background: #0A1628; color: #E2E8F0; selection-background-color: #1E3A63;
                              border: 1px solid #22344F; }}
QDialog {{ background: {ZEMIN}; }}
"""


# Açık tema: koyu temanın üzerine yazılan geçersiz kılmalar. Seçim kullanıcı başına veritabanında saklanır.
ACIK_TEMA_ISARETI = "/* tema: acik */"
ACIK_QSS = ACIK_TEMA_ISARETI + """
#kok, QMainWindow, QStackedWidget, QDialog { background: qlineargradient(x1:0,y1:0,x2:1,y2:1, stop:0 #eef3fa, stop:1 #dfe8f5); }
QLabel { color: #1d2b44; }
#kart { background: #ffffff; border: 1px solid #c9d6ea; }
#baslik, #baslikAd, #kimlikAd, #marka, #kanitBaslik, #kartAd { color: #0f1b30; }
#alt, #notMetni, #kimlik, #kartAlt, #seritAlt, #bosMetin { color: #4a5f80; }
#alanEtiket { color: #33476a; }
QLineEdit, QComboBox { background: #ffffff; border: 1px solid #b8c7de; color: #0f1b30; }
QLineEdit:disabled, QComboBox:disabled { background: #eef2f8; color: #8a9bb6; border: 1px solid #d3dceb; }
QComboBox QAbstractItemView { background: #ffffff; color: #0f1b30; selection-background-color: #bfe6f7; }
#sohbetBaslik { background: rgba(255,255,255,0.7); border-bottom: 1px solid #c9d6ea; }
#baslikAlt { color: #15803d; }
#baslikAlt[kilitli="true"] { color: #b45309; }
#balonKarsi { background: #ffffff; border: 1px solid #c9d6ea; }
#balonKarsi #balonMetin { color: #0f1b30; }
#balonKarsi #balonSaat { color: #5b6f90; }
#kanitKutu { background: #ffffff; border: 1px solid #b8d8ea; }
#hex { color: #0b6e99; }
#hexEtiket { color: #0b7fa8; }
#cozulemez { color: #b45309; }
#butunlukHatasi { background: #fff1f1; border: 1px solid #f3a5a5; }
#butunlukMetni { color: #b91c1c; }
#serit { background: #eaf7fd; border: 1px solid #9fd8ef; }
#seritBaslik, #ust { color: #0b7fa8; }
#cip { background: #ffffff; color: #0b6e99; border: 1px solid #9fd8ef; }
#markaYazi, #kimlikBuyuk { color: #0f1b30; }
#monoKucuk, #seritAyrinti { color: #0b6e99; }
#anahtarSeridi { background: #f3f8fd; border: 1px solid #c9d6ea; }
#seritOzet { color: #33476a; }
#hesapKarti { background: #ffffff; border: 1px solid #c9d6ea; }
#hesapKarti[secili="true"] { background: #eaf7fd; border: 2px solid #36c5f0; }
#ikincil, #kucukDugme { color: #0b6e99; border: 1px solid #7cc8e6; }
QCheckBox { color: #33476a; }
QCheckBox::indicator { background: #ffffff; }
QScrollBar::handle:vertical { background: #b8c7de; }
#sohbetCercevesi { background: rgba(255,255,255,0.55); border: 1px solid #c9d6ea; }
#oturumKarti, #kimlikCipi, #ayarBolumu { background: rgba(255,255,255,0.75); border: 1px solid #c9d6ea; }
#paketKarti { background: rgba(255,255,255,0.80); border: 1px solid #d9c27a; }
#katmanKarti { background: #f7f9fd; border: 1px solid #d9c27a; }
#ustDugme, #segment, #ikonDugme, #paketKapat { background: #ffffff; color: #33476a; border: 1px solid #c9d6ea; }
#segment[secili="true"] { background: #fbf3d9; color: #8a6d12; border: 1px solid #d4af37; }
#sohbetOgesi[secili="true"] { background: #fbf3d9; border: 1px solid #d4af37; }
#sohbetAd, #ayarBaslik, #balonKendi #balonMetin { color: #0f1b30; }
#sohbetAlt, #oturumSatiri, #paketKaynak, #paketHex, #omurgaSaat, #balonSaat, #kapsulSayac, #ayarSatiri { color: #4a5f80; }
#parmakIzi, #kimlik, #paketAlan { color: #8a6d12; }
#balonKendi { background: #fbf3d9; border: 1px solid #e3cf8a; }
#kapsulGirdi { color: #0f1b30; }
#muhurluKart, #acilanTek { background: #fbf3d9; border: 1.5px solid #d4af37; }
#tekGonderildi, #imhaKarti { background: rgba(255,255,255,0.7); }
#tekBaslik, #tekUst, #paketOk[durum="tek"] { color: #8a6d12; }
#tekAlt, #imhaMetni { color: #4a5f80; }
#oturumDurum, #paketOk { color: #2e7d4f; }
"""


def stil(tema: str) -> str:
    """Kullanıcının temasına göre tam stil sayfası (açık tema = koyu taban + geçersiz kılmalar)."""
    y = YAZI_TIPLERI()
    tam = QSS + (ACIK_QSS if tema == "acik" else "")
    return tam.replace("__BASLIK__", y["baslik"]).replace("__METIN__", y["metin"]).replace("__MONO__", y["mono"])


def avatar_renkleri(anahtar: str) -> tuple[str, str]:
    return AVATAR_RENKLERI[sum(map(ord, anahtar)) % len(AVATAR_RENKLERI)]


def avatar_stili(anahtar: str, yaricap: int) -> str:
    r1, r2 = avatar_renkleri(anahtar)
    return (f"background: qlineargradient(x1:0,y1:0,x2:1,y2:1, stop:0 {r1}, stop:1 {r2});"
            f"border-radius: {yaricap}px; color: white; font-weight: 800;")


def bas_harfler(gorunen_ad: str) -> str:
    """'Kullanıcı B' -> 'B', 'Ayşe Gül Şahin' -> 'AŞ', 'Mehmet' -> 'M'."""
    kelimeler = gorunen_ad.split()
    if not kelimeler:
        return "?"
    if len(kelimeler) > 1 and len(kelimeler[-1]) == 1:
        return kelimeler[-1].upper()
    if len(kelimeler) == 1:
        return kelimeler[0][0].upper()
    return (kelimeler[0][0] + kelimeler[-1][0]).upper()
