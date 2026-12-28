# Mühür: Uçtan Uca Şifreli Üç Kullanıcılı Masaüstü Mesajlaşma Uygulaması

Kriptoloji dersi ödevi. Üç kullanıcının (A, B, C) ikili kanallarda yazıştığı bir PyQt6 masaüstü uygulamasıdır.
Kriptografik algoritmaların hepsi (SHA-256, HMAC-SHA256, PBKDF2-HMAC-SHA256, HKDF, AES-256-CBC + PKCS#7,
RSA-2048 OAEP ve PSS) hazır kütüphane kullanılmadan saf Python ile yazılmıştır. Dışarıdan yalnızca işletim
sisteminin güvenli rastgele kaynağı `os.urandom` ve Python'un yerleşik `pow(a, b, m)` işlemi kullanılır.

## Özellikler

- Her kullanıcı çifti (A-B, A-C, B-C) için ayrı 64 baytlık kanal anahtarı; anahtar yalnızca iki üyeye RSA-OAEP ile sarmalanır.
- İletiler AES-256-CBC ile şifrelenir (her iletide yeni rastgele IV), HMAC-SHA256 ile etiketlenir (Encrypt-then-MAC) ve RSA-PSS ile imzalanır.
- Veritabanında düz metin sütunu yoktur; günlük dosyasına ileti, parola ya da anahtar yazılmaz.
- Üye olmayan kullanıcı başka çiftin kanalını yalnızca şifreli görür (İzolasyon Denetimi paneli).
- Tek görünümlük ileti: alıcı açtığında şifreli veri veritabanından silinir (kriptografik imha).
- Giriş kilidi: 3 hatalı denemede hesap 10 dakika kilitlenir; son hatadan 10 dakika sonra sayaç sıfırlanır.
- Ayarlar: parola değiştirme, tema, otomatik oturum kilidi, anahtar parmak izleri.

## Teknoloji yığını

| Katman | Teknoloji |
|---|---|
| Arayüz | PyQt6 |
| İş katmanı | Python 3.13 |
| Veritabanı | PostgreSQL 17 (`psycopg` 3) |
| Test | pytest + NIST / RFC test vektörleri |

## Kurulum ve çalıştırma (Windows)

Gerekenler: Python 3.11+ ("Add python.exe to PATH" işaretli) ve PostgreSQL 17.

`baslat.bat` dosyasına çift tıklayın. İlk açılışta sırasıyla şunları yapar:

1. Python sürümünü denetler (`python`, olmazsa `py -3`).
2. `.venv` sanal ortamını kurar ve `requirements.txt` paketlerini yükler. Başka bir bilgisayardan kopyalanmış,
   çalışmayan bir `.venv` bulursa silip yeniden kurar.
3. `.env` yoksa `ilk_kurulum.py` ile PostgreSQL `postgres` parolasını sorar (3 deneme), parolayı deneyip
   `.env.example` dosyasından `.env` üretir. Demo hesap parolaları `kullanici_a1234` biçimindedir.
4. `init_db.py` ile `kriptoloji_db` ve `kriptoloji_test` veritabanlarını, tabloları ve `kullanici_a`, `kullanici_b`,
   `kullanici_c` demo hesaplarını kurar. Var olanlara dokunmaz; her açılışta güvenle çalışır.
5. Uygulamayı açar.

Bir adım başarısız olursa pencere kapanmaz ve nedenini yazar. `py init_db.py --reset` tüm tabloları silip şemayı
sıfırdan kurar (onay ister).

## Testler

```powershell
py -m pytest
```

## Klasör yapısı

```
app/
  main.py          uygulamayı başlatır, bileşenleri birbirine bağlar
  crypto_engine/   saf Python kriptografik motor; başka katmanı içe aktarmaz
  storage/         PostgreSQL bağlantısı, şema, depo sınıfları
  services/        hesap, anahtar deposu, mesajlaşma iş kuralları
  controllers/     arayüz olaylarını servislere bağlar, uzun işleri QThread'de çalıştırır
  ui/              PyQt6 ekranları ve simgeler
  common/          ayarlar, günlük yapılandırması, düz metin süzgeci
tests/             birim, test vektörü, izolasyon ve arayüz testleri
scripts/           simge üretimi ve PBKDF2 süre ölçümü
```
