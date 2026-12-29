"""AES-256 testleri: NIST FIPS-197 resmi örnekleri (Şekil 7 S-kutusu, Ek A.3 anahtar genişletme, Ek C.3)."""
import pytest

from app.crypto_engine.aes import AES256, INV_SBOX, SBOX, expand_key
from app.crypto_engine.errors import InvalidInputError
from app.crypto_engine.gf256 import gf_inverse, gf_multiply


# --- GF(2^8) aritmetiği (FIPS-197 Bölüm 4) ---

def test_gf_carpma_fips197_ornegi():
    # FIPS-197 Bölüm 4.2: {57} • {83} = {c1}  ve  4.2.1: {57} • {13} = {fe}
    assert gf_multiply(0x57, 0x83) == 0xC1
    assert gf_multiply(0x57, 0x13) == 0xFE


def test_gf_ters_eleman():
    assert gf_inverse(0) == 0  # tanım gereği 0'ın tersi 0 kabul edilir
    for a in range(1, 256):
        assert gf_multiply(a, gf_inverse(a)) == 1


# --- S-kutusu (FIPS-197 Şekil 7 ve 14) ---

def test_sbox_ilk_satir_ve_bilinen_degerler():
    ilk_satir = bytes.fromhex("637c777bf26b6fc53001672bfed7ab76")
    assert bytes(SBOX[:16]) == ilk_satir
    assert SBOX[0x53] == 0xED  # FIPS-197 Bölüm 5.1.1'deki örnek
    assert SBOX[0xFF] == 0x16


def test_sbox_birebir_ve_ters_sbox_tutarli():
    assert sorted(SBOX) == list(range(256))
    for x in range(256):
        assert INV_SBOX[SBOX[x]] == x


# --- Anahtar genişletme (FIPS-197 Ek A.3, 256 bit anahtar) ---

def test_anahtar_genisletme_ek_a3():
    anahtar = bytes.fromhex("603deb1015ca71be2b73aef0857d77811f352c073b6108d72d9810a30914dff4")
    w = expand_key(anahtar)
    assert len(w) == 60                         # Nb * (Nr + 1) = 4 * 15
    assert w[0] == 0x603DEB10 and w[7] == 0x0914DFF4
    assert w[8] == 0x9BA35411                   # ilk türetilen kelime
    assert w[59] == 0x706C631E                  # son kelime


# --- Blok şifreleme (FIPS-197 Ek C.3) ---

ANAHTAR_C3 = bytes(range(32))
DUZ_C3 = bytes.fromhex("00112233445566778899aabbccddeeff")
SIFRELI_C3 = bytes.fromhex("8ea2b7ca516745bfeafc49904b496089")


def test_fips197_ek_c3_sifreleme():
    assert AES256(ANAHTAR_C3).encrypt_block(DUZ_C3) == SIFRELI_C3


def test_fips197_ek_c3_cozme():
    assert AES256(ANAHTAR_C3).decrypt_block(SIFRELI_C3) == DUZ_C3


@pytest.mark.parametrize("uzunluk", [0, 16, 24, 31, 33])
def test_yalnizca_256_bit_anahtar(uzunluk):
    with pytest.raises(InvalidInputError):
        AES256(bytes(uzunluk))


@pytest.mark.parametrize("uzunluk", [0, 15, 17, 32])
def test_blok_16_bayt_olmali(uzunluk):
    with pytest.raises(InvalidInputError):
        AES256(ANAHTAR_C3).encrypt_block(bytes(uzunluk))
