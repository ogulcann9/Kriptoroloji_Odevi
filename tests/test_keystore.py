"""Anahtar deposu (keystore) testleri: paroladan türetme ve gizli anahtarların bağlamlı şifrelenmesi."""
import pytest

from app.crypto_engine.engine import CryptoEngine
from app.crypto_engine.errors import IntegrityError
from app.services.keystore import KeyStore


@pytest.fixture(scope="module")
def depo():
    return KeyStore(CryptoEngine())


def test_ayni_parola_ayni_tuz_ayni_kimlik_bilgisi(depo):
    a = depo.derive_credentials("Parola123!", b"t" * 16, 1000)
    b = depo.derive_credentials("Parola123!", b"t" * 16, 1000)
    assert a.verifier == b.verifier and a.enc_key == b.enc_key and a.mac_key == b.mac_key


def test_dogrulayici_ve_sifreleme_anahtarlari_birbirinden_bagimsiz(depo):
    k = depo.derive_credentials("Parola123!", b"t" * 16, 1000)
    assert len({k.verifier, k.enc_key, k.mac_key}) == 3
    assert k.verifier not in k.enc_key + k.mac_key


def test_farkli_tuz_veya_parola_farkli_sonuc(depo):
    temel = depo.derive_credentials("Parola123!", b"t" * 16, 1000)
    assert depo.derive_credentials("Parola123!", b"u" * 16, 1000).verifier != temel.verifier
    assert depo.derive_credentials("Parola124!", b"t" * 16, 1000).verifier != temel.verifier


def test_parola_dogrulama(depo):
    k = depo.derive_credentials("Parola123!", b"t" * 16, 1000)
    assert depo.verify_password("Parola123!", b"t" * 16, 1000, k.verifier) is not None
    assert depo.verify_password("parola123!", b"t" * 16, 1000, k.verifier) is None


def test_gizli_anahtar_sifreleme_gidis_donus(depo):
    k = depo.derive_credentials("Parola123!", b"t" * 16, 1000)
    gizli = b"RSAPRV1\x00" + bytes(range(256)) * 4
    blob = depo.encrypt_private_key(k, gizli, "user:kullanici_a:rsa")
    assert gizli not in blob
    assert depo.decrypt_private_key(k, blob, "user:kullanici_a:rsa") == gizli


def test_baska_kullanicinin_satirina_tasinan_anahtar_acilmaz(depo):
    # Bağlam etiketi MAC'e dahildir: aynı anahtarla bile başka bağlamda açılamaz
    k = depo.derive_credentials("Parola123!", b"t" * 16, 1000)
    blob = depo.encrypt_private_key(k, b"gizli anahtar", "user:kullanici_a:rsa")
    with pytest.raises(IntegrityError):
        depo.decrypt_private_key(k, blob, "user:kullanici_b:rsa")
    with pytest.raises(IntegrityError):
        depo.decrypt_private_key(k, blob, "user:kullanici_a:sign")   # sarmalama/imza anahtarı da karışmaz


def test_yanlis_parolayla_anahtar_acilmaz(depo):
    dogru = depo.derive_credentials("Parola123!", b"t" * 16, 1000)
    yanlis = depo.derive_credentials("Parola999!", b"t" * 16, 1000)
    blob = depo.encrypt_private_key(dogru, b"gizli anahtar", "user:kullanici_a:rsa")
    with pytest.raises(IntegrityError):
        depo.decrypt_private_key(yanlis, blob, "user:kullanici_a:rsa")


@pytest.mark.parametrize("bozuk", [b"", b"\x01" * 10, b"\x09" + bytes(100)])
def test_bozuk_blob_reddedilir(depo, bozuk):
    k = depo.derive_credentials("Parola123!", b"t" * 16, 1000)
    with pytest.raises(IntegrityError):
        depo.decrypt_private_key(k, bozuk, "user:kullanici_a:rsa")
