"""Saf Python kripto motoru.

Bu paket yalnızca bayt alır ve bayt döndürür. Arayüzü, veritabanını, dosya sistemini ve log
yapılandırmasını bilmez; hazır kriptografi kütüphanesi (hashlib, hmac, secrets, cryptography vb.)
kullanmaz. Tek dış bağımlılık, rng.py içindeki os.urandom çağrısıdır.
"""
