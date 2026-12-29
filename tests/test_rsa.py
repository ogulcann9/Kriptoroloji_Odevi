"""RSA testleri: ders kitabı örneği, RSA-2048 anahtar üretimi, CRT, OAEP (RFC 8017 7.1) ve PSS (RFC 8017 8.1)."""
import pytest

from app.crypto_engine.errors import DecryptionError, InvalidInputError
from app.crypto_engine.number_theory import i2osp, is_probable_prime
from app.crypto_engine.rsa import (
    RSAPrivateKey, RSAPublicKey, generate_keypair, mgf1, oaep_decrypt, oaep_encrypt,
    private_key_from_bytes, private_key_to_bytes, public_key_from_bytes, public_key_to_bytes,
    pss_sign, pss_verify, rsadp, rsaep,
)


@pytest.fixture(scope="module")
def anahtar_cifti():
    return generate_keypair(2048)


@pytest.fixture(scope="module")
def diger_cift():
    return generate_keypair(2048)


# --- Ders kitabı örneği: p = 61, q = 53 ---

def test_kucuk_ornek_rsa_ilkeli():
    acik = RSAPublicKey(n=3233, e=17)
    gizli = RSAPrivateKey.from_primes(p=61, q=53, e=17)
    # d, λ(n) = ekok(60, 52) = 780'e göre e'nin tersidir (FIPS 186-5); φ(n)'e göre ters olan 2753 de çalışır
    assert (17 * gizli.d) % 780 == 1
    assert rsaep(acik, 65) == 2790                  # 65^17 mod 3233
    assert rsadp(gizli, 2790) == 65                 # CRT ile çözme


# --- Anahtar üretimi ---

def test_rsa2048_anahtar_yapisi(anahtar_cifti):
    acik, gizli = anahtar_cifti
    assert acik.n.bit_length() == 2048
    assert acik.e == 65537
    assert gizli.p != gizli.q and gizli.p * gizli.q == acik.n
    assert is_probable_prime(gizli.p) and is_probable_prime(gizli.q)
    assert (acik.e * gizli.d) % ((gizli.p - 1) * (gizli.q - 1) // _gcd(gizli.p - 1, gizli.q - 1)) == 1
    # CRT parametreleri
    assert gizli.dp == gizli.d % (gizli.p - 1)
    assert gizli.dq == gizli.d % (gizli.q - 1)
    assert (gizli.qinv * gizli.q) % gizli.p == 1


def _gcd(a, b):
    while b:
        a, b = b, a % b
    return a


def test_ham_rsa_gidis_donus(anahtar_cifti):
    acik, gizli = anahtar_cifti
    m = 0x1234567890ABCDEF
    assert rsadp(gizli, rsaep(acik, m)) == m


# --- MGF1 ---

def test_mgf1_uzunluk_ve_belirlenimcilik():
    assert len(mgf1(b"tohum", 223)) == 223
    assert mgf1(b"tohum", 64) == mgf1(b"tohum", 64)
    assert mgf1(b"tohum", 64)[:32] == mgf1(b"tohum", 32)
    assert mgf1(b"tohum", 32) != mgf1(b"tohun", 32)


# --- RSA-OAEP ---

@pytest.mark.parametrize("veri", [b"", b"x", bytes(range(64)), b"k" * 190])
def test_oaep_gidis_donus(anahtar_cifti, veri):
    acik, gizli = anahtar_cifti
    sifreli = oaep_encrypt(acik, veri)
    assert len(sifreli) == 256
    assert oaep_decrypt(gizli, sifreli) == veri


def test_oaep_rastgele_ayni_veri_farkli_cikti(anahtar_cifti):
    acik, _ = anahtar_cifti
    assert oaep_encrypt(acik, b"kanal anahtari") != oaep_encrypt(acik, b"kanal anahtari")


def test_oaep_kodlama_yapisi(anahtar_cifti):
    # Ham RSA çözmesiyle EM'ye bakılır: EM = 0x00 || maskedSeed || maskedDB
    acik, gizli = anahtar_cifti
    em = i2osp(rsadp(gizli, int.from_bytes(oaep_encrypt(acik, b"abc"), "big")), 256)
    assert em[0] == 0


def test_oaep_mesaj_siniri(anahtar_cifti):
    acik, _ = anahtar_cifti
    with pytest.raises(InvalidInputError):
        oaep_encrypt(acik, b"k" * 191)              # k - 2*hLen - 2 = 256 - 64 - 2 = 190


def test_oaep_bozulmus_sifreli_metin_reddedilir(anahtar_cifti):
    acik, gizli = anahtar_cifti
    sifreli = bytearray(oaep_encrypt(acik, b"gizli kanal anahtari"))
    sifreli[100] ^= 0x01
    with pytest.raises(DecryptionError) as hata:
        oaep_decrypt(gizli, bytes(sifreli))
    assert str(hata.value) == "Şifre çözme başarısız."   # tek ve genel hata mesajı


def test_oaep_yanlis_anahtar_ve_etiket(anahtar_cifti, diger_cift):
    acik, gizli = anahtar_cifti
    sifreli = oaep_encrypt(acik, b"veri", etiket=b"kanal:1")
    with pytest.raises(DecryptionError):
        oaep_decrypt(diger_cift[1], sifreli)        # üçüncü kişinin anahtarıyla açılamaz
    with pytest.raises(DecryptionError):
        oaep_decrypt(gizli, sifreli, etiket=b"kanal:2")
    assert oaep_decrypt(gizli, sifreli, etiket=b"kanal:1") == b"veri"


@pytest.mark.parametrize("bozuk", [b"", b"\x00" * 255, b"\xff" * 256, b"\x00" * 257])
def test_oaep_gecersiz_uzunluk_veya_aralik(anahtar_cifti, bozuk):
    with pytest.raises(DecryptionError):
        oaep_decrypt(anahtar_cifti[1], bozuk)


# --- RSA-PSS ---

def test_pss_imzala_dogrula(anahtar_cifti):
    acik, gizli = anahtar_cifti
    imza = pss_sign(gizli, b"kanal|gonderen|iv|sifreli")
    assert len(imza) == 256
    assert pss_verify(acik, b"kanal|gonderen|iv|sifreli", imza)


def test_pss_rastgele_tuz_farkli_imza(anahtar_cifti):
    _, gizli = anahtar_cifti
    assert pss_sign(gizli, b"m") != pss_sign(gizli, b"m")


def test_pss_kodlama_yapisi(anahtar_cifti):
    # EM = maskedDB || H || 0xbc ve en soldaki bit sıfır (emBits = 2047)
    acik, gizli = anahtar_cifti
    em = i2osp(rsaep(acik, int.from_bytes(pss_sign(gizli, b"m"), "big")), 256)
    assert em[-1] == 0xBC
    assert em[0] & 0x80 == 0


def test_pss_bozulmus_mesaj_ve_imza_reddedilir(anahtar_cifti):
    acik, gizli = anahtar_cifti
    imza = pss_sign(gizli, b"orijinal mesaj")
    assert not pss_verify(acik, b"orijinal mesaJ", imza)
    bozuk = bytearray(imza)
    bozuk[-1] ^= 0x01
    assert not pss_verify(acik, b"orijinal mesaj", bytes(bozuk))
    assert not pss_verify(acik, b"orijinal mesaj", imza[:-1])
    assert not pss_verify(acik, b"orijinal mesaj", b"\xff" * 256)


def test_pss_baska_anahtarla_dogrulanmaz(anahtar_cifti, diger_cift):
    imza = pss_sign(anahtar_cifti[1], b"mesaj")
    assert not pss_verify(diger_cift[0], b"mesaj", imza)


# --- Anahtar serileştirme (depolama için) ---

def test_anahtar_serilestirme_gidis_donus(anahtar_cifti):
    acik, gizli = anahtar_cifti
    assert public_key_from_bytes(public_key_to_bytes(acik)) == acik
    assert private_key_from_bytes(private_key_to_bytes(gizli)) == gizli


@pytest.mark.parametrize("bozuk", [b"", b"XX", b"RSAPUB1\x00\x00\x00\x05abc"])
def test_bozuk_serilestirme_reddedilir(bozuk):
    with pytest.raises(InvalidInputError):
        public_key_from_bytes(bozuk)
