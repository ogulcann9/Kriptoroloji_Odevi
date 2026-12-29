"""Kriptografik politika parametreleri (algoritmaların kendisi app/crypto_engine/ içindedir).

PBKDF2 tekrar sayısı, saf Python hızına göre scripts/pbkdf2_olcum.py ile ölçülerek seçilmiştir.
Değer her kullanıcının satırında ayrıca saklanır; burada artırılırsa yalnızca yeni parolalar etkilenir,
eski kullanıcılar kendi kayıtlı değerleriyle giriş yapmaya devam eder.
"""

# Ölçüm (Faz 2, Python 3.13): geliştirme bilgisayarında ~5.200 tekrar/sn; 10.000 tekrar tek türetme için
# ~1,9 sn sürer (1-2 sn hedefinin üst sınırı: saf Python'da güvenlik ile giriş süresi arasındaki denge).
PBKDF2_ITERATIONS = 10_000

# Tuz uzunluğu (bayt): NIST SP 800-132 en az 128 bit önerir.
SALT_SIZE = 16
