# Mühür Kullanım Rehberi

Mühür, Kriptoloji dersi ödevi için yazılmış bir masaüstü mesajlaşma uygulamasıdır. Kullanıcılar ikişerli kanallarda yazışır. Her ileti gönderilmeden önce şifrelenir ve imzalanır, veritabanına yalnızca şifreli hâliyle yazılır. Bir kanalın üyesi olmayan kullanıcı o kanaldaki iletileri açamaz. Bu rehberde uygulamanın kurulumu ve kriptografik senaryoların adım adım nasıl deneneceği anlatılıyor.

| | |
| --- | --- |
| Platform ve arayüz | Windows masaüstü uygulaması, Python 3.13 ve PyQt6 |
| Veritabanı | Yerel PostgreSQL 17 (`kriptoloji_db`, testler için `kriptoloji_test`) |
| Kriptografik motor | `app/crypto_engine/` altında saf Python ile yazılmış SHA-256, HMAC-SHA256, PBKDF2, HKDF, AES-256-CBC, RSA-2048 OAEP ve PSS; dışarıdan yalnızca `os.urandom` ve `pow(a, b, m)` kullanılır |
| Başlatma dosyası | `baslat.bat` (kurulum ve çalıştırma için tek dosya) |

> Not: RSA-2048 anahtar üretimi ve PBKDF2 saf Python ile çalıştığı için yavaştır. Kayıt genellikle 2-4 saniye, giriş yaklaşık bir saniye sürer. Bu sırada düğmede bekleme göstergesi döner; işlem arka planda yapıldığı için pencere donmaz.

## 1. Kurulum ve Çalıştırma

Bilgisayarda iki programın kurulu olması yeterlidir:

- Python 3.11 veya daha yenisi (önerilen 3.13). Kurulumun ilk ekranında "Add python.exe to PATH" kutusu işaretlenmelidir.
- PostgreSQL 17. Kurulum sırasında `postgres` kullanıcısı için belirlenen parola bir kez gerekecek.

Kurulum adımları:

1. Zip dosyasını kısa yollu bir klasöre açın, örneğin `C:\Muhur`. Windows uzun dosya yollarını varsayılan olarak desteklemediği için klasör çok derindeyse paketler kurulamaz; `baslat.bat` bu durumu kurulumdan önce fark edip uyarır.
2. `Mühür_Kaynak_Kod` klasöründeki `baslat.bat` dosyasına çift tıklayın.
3. İlk açılışta pencere şunları kendiliğinden yapar:
   - Python sürümünü denetler.
   - `.venv` sanal ortamını kurar ve gerekli paketleri internetten indirir. İlerleme ekranda görünür, birkaç dakika sürebilir.
   - "PostgreSQL (postgres) kullanici parolanizi girin:" diye sorar. Parolayı yazıp Enter'a basın; yazarken ekranda görünmez. Üç deneme hakkı vardır.
   - `kriptoloji_db` ve `kriptoloji_test` veritabanlarını, tabloları ve üç demo hesabı oluşturur. Demo hesaplar için RSA anahtarları üretildiğinden bu adım yaklaşık 10 saniye sürer.
   - Uygulama penceresini açar.
4. Sonraki açılışlarda yine `baslat.bat` kullanılır. Kurulu olan adımlar atlanır ve uygulama birkaç saniye içinde açılır.

Bir adımda sorun çıkarsa pencere kapanmaz, nedenini yazar ve bir tuşa basılmasını bekler:

| Ekrandaki durum | Yapılacak |
| --- | --- |
| Python 3.11 veya daha yeni bir sürüm bulunamadı | Python'u "Add python.exe to PATH" işaretli olarak kurup `baslat.bat`'ı yeniden çalıştırın. |
| Klasörün bulunduğu yol çok uzun | `Mühür_Kaynak_Kod` klasörünü `C:\Muhur` gibi kısa bir konuma taşıyıp `baslat.bat`'ı oradan çalıştırın. |
| Paketler yüklenemedi | İnternet bağlantısını kontrol edip `baslat.bat`'ı yeniden çalıştırın; kurulum kaldığı yerden tamamlanır. |
| PostgreSQL'e bağlanılamadı | PostgreSQL 17'nin kurulu olduğunu ve "Hizmetler" (services.msc) içinde `postgresql-x64-17` servisinin çalıştığını kontrol edin. |
| Parola 3 kez yanlış girildi | `baslat.bat`'ı yeniden çalıştırıp doğru parolayı girin. |
| PostgreSQL parolası kabul edilmedi | `Mühür_Kaynak_Kod` klasöründeki `.env` dosyasını silip `baslat.bat`'ı yeniden çalıştırın; parola yeniden sorulur. |

Klasör başka bir bilgisayardan `.venv` ile birlikte kopyalanmış olsa bile sorun olmaz: `baslat.bat` eski sanal ortamın çalışmadığını fark eder, siler ve yeniden kurar.

## 2. Demo Hesaplar

Kurulum üç demo hesap açar. Parolalar `kullanıcı adı + 1234` kuralına göre belirlenmiştir:

| Kullanıcı adı | Görünen ad | Parola |
| --- | --- | --- |
| `kullanici_a` | Kullanıcı A | `kullanici_a1234` |
| `kullanici_b` | Kullanıcı B | `kullanici_b1234` |
| `kullanici_c` | Kullanıcı C | `kullanici_c1234` |

Kanal kodu, iki kullanıcı adının alfabetik sıraya dizilip araya kısa çizgi konmasıyla oluşur. Üç hesabın kanalları `kullanici_a-kullanici_b`, `kullanici_a-kullanici_c` ve `kullanici_b-kullanici_c` olur. Aşağıdaki senaryolarda A, B ve C bu üç hesabı gösterir.

## 3. Kayıt Olma, Giriş ve Hesap Kilidi

### Yeni hesap açma

1. Giriş ekranının altındaki **Kayıt olun** bağlantısına tıklayın.
2. Kullanıcı adı, görünen ad ve parolayı (iki kez) girin.
   - Kullanıcı adı 3-20 karakterdir. Yalnızca küçük İngilizce harf, rakam ve alt çizgi (`_`) kullanılabilir.
   - Görünen ad 1-50 karakter olabilir ve Türkçe harf içerebilir.
   - Parola 8-128 karakter olmalıdır.
3. **Kayıt ol** düğmesine basın. Uygulama arka planda yeni kullanıcı için iki RSA-2048 anahtar çifti üretir: biri kanal anahtarlarını sarmalamak (OAEP), diğeri iletileri imzalamak (PSS) için. Gizli anahtarlar, paroladan PBKDF2 ve HKDF ile türetilen anahtarlarla şifrelenerek saklanır.
4. Aynı işlemde sistemdeki her kullanıcıyla yeni bir kanal açılır. Her kanal için 64 baytlık ayrı bir anahtar üretilir ve yalnızca iki üyenin açık anahtarıyla sarmalanır.
5. Kayıt bitince onay mesajı görünür ve giriş ekranına dönülür.

### Giriş ve hesap çarkı

1. Kullanıcı adı ve parolayı yazıp **Giriş yap** düğmesine basın.
2. **Beni bu cihazda hatırla** kutusu işaretliyse hesap, giriş ekranının üstündeki hesap çarkına eklenir. Sonraki açılışlarda hesabı çarktan seçip yalnızca parolayı yazmanız yeterlidir.
3. Çarkta yalnızca kullanıcı adı ve görünen ad tutulur. Parola ya da anahtar bu listeye yazılmaz.

### Üç hatalı giriş ve 10 dakikalık kilit

1. Bir hesaba bilerek yanlış parola girin. Parola alanının altında üç parçalı hak göstergesi belirir ve bir parçası söner.
2. İkinci yanlış denemede bir parça daha söner.
3. Üçüncü yanlış denemede hesap 10 dakika kilitlenir. Form kapanır ve kalan süre `09:59` biçiminde geri sayılır. Bu sürede doğru parola da kabul edilmez.
4. Süre dolunca hesap açılır ve üç hak geri gelir.

### Kayan pencereyi deneme

Sayaç, son hatalı denemeden sonra 10 dakika yeni hata gelmezse kendiliğinden sıfırlanır.

1. Bir hesaba bir kez yanlış parola girin. Göstergede iki hak kalır.
2. 10 dakika bu hesapla deneme yapmadan bekleyin.
3. Yeniden yanlış parola girin. Gösterge yine iki hak gösterir, yani önceki hata artık sayılmaz.

Kayıtlı olmayan bir kullanıcı adıyla yapılan denemeler de aynı biçimde sayılır ve kilitlenir, bu yüzden giriş ekranından hangi adların kayıtlı olduğu anlaşılamaz.

## 4. Mesajlaşma, Paket Kartı ve Tek Görünümlük İleti

### İleti gönderme

1. Soldaki **Sohbetler** listesinden bir kişi seçin. Listede yalnızca üyesi olduğunuz kanallar görünür.
2. Alttaki kutuya iletinizi yazın (en fazla 2000 karakter) ve **Gönder** düğmesine basın.
3. İleti ortadaki zaman çizgisine eklenir. Her balonun altında `✓ PSS · ✓ HMAC` yazar: RSA-PSS imzası ve HMAC-SHA256 etiketi doğrulanmış, metin ancak bundan sonra AES-256-CBC ile çözülmüştür.

### Paket kartı

1. Zaman çizgisindeki bir iletiye tıklayın.
2. Sağda **Paket** kartı açılır. Kartta iletinin veritabanındaki hâli onaltılık olarak görünür: 16 baytlık IV, şifreli metin, HMAC-SHA256 etiketi ve RSA-PSS imzası.
3. Aynı metni iki kez gönderip iki paketi karşılaştırın. Her iletide yeni rastgele IV üretildiği için şifreli metinler farklıdır.
4. Kartı sağ üstteki ✕ ile kapatın.

### Tek görünümlük ileti gönderme

1. Mesaj kutusunun solundaki ① düğmesine basın. Kutudaki yazı "Tek görünümlük ileti…" olarak değişir.
2. İletiyi yazıp gönderin. Gönderen tarafta yalnızca "① Tek görünümlük ileti gönderildi" kartı görünür, metin tekrar gösterilmez.
3. Tek görünümlük işareti ek verinin (`|once`) içindedir. HMAC ve imza bu bilgiyi de kapsadığı için işaret veritabanında sonradan değiştirilirse doğrulama başarısız olur.

### Alıcının açması ve kriptografik imha

1. Sağ üstteki ⇄ düğmesiyle oturumu kapatıp alıcı hesapla girin.
2. İleti mühürlü bir kart olarak görünür. Karta tıklayın.
3. İmza ve HMAC doğrulanır, metin çözülüp açılan kartta gösterilir. Aynı anda veritabanındaki satırın `iv`, `ciphertext` ve `mac` alanları `NULL` yapılır, `destroyed_at` alanına açılma zamanı yazılır.
4. **Okundu, İmha et** düğmesine basın. Metin bellekten de silinir ve kartta yalnızca iletinin imha edildiği bilgisi kalır.
5. İmhayı veritabanında görmek isterseniz pgAdmin'de `kriptoloji_db` veritabanını açıp şu sorguyu çalıştırın:

```sql
SELECT id, view_once, iv IS NULL AS iv_yok, ciphertext IS NULL AS metin_yok, mac IS NULL AS mac_yok, destroyed_at
FROM messages ORDER BY id DESC LIMIT 3;
```

Açılan iletinin satırında `iv_yok`, `metin_yok` ve `mac_yok` değerleri doğru (true) görünür. Şifreli veri silindiği için kanal anahtarı ele geçirilse bile bu ileti artık çözülemez.

## 5. Üç Kullanıcılı İzolasyon Senaryosunu Deneme

Her kullanıcı çiftinin kendi kanalı ve kendi kanal anahtarı vardır. Bir kanalın anahtarı yalnızca iki üyesi için sarmalanır; üçüncü kişi için anahtar satırı hiç yazılmaz.

1. `kullanici_a` ile giriş yapın, Kullanıcı B ile olan sohbeti açıp bir ileti gönderin.
2. ⇄ düğmesiyle oturumu kapatın ve `kullanici_b` ile girin. İleti çözülmüş olarak, `✓ PSS · ✓ HMAC` rozetiyle görünür. B bir yanıt yazsın.
3. Oturumu kapatıp `kullanici_c` ile girin. Sol listede yalnızca C'nin üyesi olduğu A-C ve B-C kanalları vardır; A-B kanalı listede yer almaz.
4. Üst çubuktaki **◎ İzolasyon Denetimi** düğmesine basın. Düğmenin yanındaki sayı, C'nin üyesi olmadığı kanal sayısıdır.
5. Açılan panelde A-B kanalı `🔒 çözülemez` etiketiyle listelenir. Her kayıt için yalnızca IV, şifreli metin ve MAC onaltılık olarak görünür. C'nin bu kanal için sarmalanmış bir anahtarı olmadığından uygulama anahtar açma adımına hiç geçmez.
6. Diğer çiftler için de durum aynıdır: A ile C yazışırken B, B ile C yazışırken A bu kanalları yalnızca şifreli görür.

Kanal anahtarının üye olmayan birine yazılması veritabanı düzeyinde de engellenmiştir. `channel_keys` tablosundaki bir tetikleyici, kanal üyesi olmayan bir kullanıcı için anahtar satırı eklenmesini "Kanal anahtari yalnizca kanal uyelerine yazilabilir" hatasıyla reddeder.

## 6. Diğer Özellikler

Bu ayarlar üst çubuktaki **Ayarlar** düğmesiyle açılan paneldedir.

- Parola değiştirme: Mevcut parolayı ve yeni parolayı girin. İki gizli RSA anahtarı, yeni paroladan türetilen anahtarlarla yeniden şifrelenir. RSA anahtar çiftleri ve kanal anahtarları değişmediği için eski iletiler okunmaya devam eder.
- Tema: Koyu ve açık tema arasında geçiş yapılır. Seçim hesaba kaydedilir ve sonraki girişlerde de kullanılır.
- Otomatik oturum kilidi: 5 dk, 15 dk ya da Kapalı seçilebilir. Seçilen süre boyunca işlem yapılmazsa oturum kapanır ve çözülmüş anahtarlar bellekten silinir.
- Anahtar parmak izleri: Panelin altında şifreleme (OAEP) ve imza (PSS) açık anahtarlarınızın parmak izi görünür. Parmak izi, açık anahtarın SHA-256 özetinin ilk 16 onaltılık hanesidir. İki kullanıcı bu değerleri başka bir yoldan, örneğin yüz yüze karşılaştırarak doğru açık anahtarı kullandıklarını doğrulayabilir. İmza anahtarının parmak izi sol alttaki oturum kartında da yazar.

## 7. Testler ve Teknik Ayrıntılar

Kurulum bittikten sonra testleri çalıştırmak için `Mühür_Kaynak_Kod` klasöründe PowerShell açıp şunu yazın:

```powershell
.\.venv\Scripts\python.exe -m pytest
```

Her testin adını görmek için komutun sonuna `-v` ekleyin. Takımda 425 test vardır ve tamamı birkaç dakikada geçer. Testler yalnızca `kriptoloji_test` veritabanını kullanır ve her çalıştırmada onu temizler; `kriptoloji_db` içindeki hesaplara dokunmaz. Denetlenen konular NIST ve RFC test vektörleri, kanal izolasyonu, veritabanında ve günlükte düz metin bulunmaması, giriş kilidi, tek görünümlük iletinin imhası, kurulum adımları ve arayüz akışlarıdır. `test_architecture.py` ayrıca kodun sözdizim ağacını tarar; `hashlib`, `hmac`, `secrets` ya da `cryptography` gibi bir kriptografi modülü içe aktarılırsa test başarısız olur.

Kurulumun oluşturduğu dosyalar:

- `.env`: PostgreSQL bağlantı bilgileri ve parola. Yalnızca bu bilgisayarda kalır, kimseyle paylaşılmamalıdır.
- `.venv`: Python sanal ortamı.
- `logs\app.log`: Uygulama günlüğü. İleti, parola ya da anahtar içermez.

Varsayılan bağlantı ayarları `localhost`, port `5432`, kullanıcı `postgres` şeklindedir. PostgreSQL farklı bir portta çalışıyorsa `.env.example` dosyasındaki `DB_PORT` değerini değiştirip `.env` dosyasını silerek `baslat.bat`'ı yeniden çalıştırın. Tüm verileri silip veritabanını baştan kurmak için klasörde `.\.venv\Scripts\python.exe init_db.py --reset` komutu kullanılabilir; komut önce onay ister.
