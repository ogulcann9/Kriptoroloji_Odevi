"""SHA-256 testleri: NIST FIPS 180-4 / NIST CSRC "Example Algorithms" resmi örnekleri."""
import pytest

from app.crypto_engine.sha256 import SHA256, sha256

# (mesaj, beklenen özet) – NIST'in yayımladığı örnek değerler
NIST_VEKTORLERI = [
    (b"", "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"),
    (b"abc", "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"),
    # 448 bit: dolgunun ikinci bloğa taşması gereken durum
    (b"abcdbcdecdefdefgefghfghighijhijkijkljklmklmnlmnomnopnopq",
     "248d6a61d20638b8e5c026930c3e6039a33ce45964ff2167f6ecedd419db06c1"),
    # 896 bit: iki tam bloktan uzun mesaj
    (b"abcdefghbcdefghicdefghijdefghijkefghijklfghijklmghijklmnhijklmno"
     b"ijklmnopjklmnopqklmnopqrlmnopqrsmnopqrstnopqrstu",
     "cf5b16a778af8380036ce59e7b0492370b249b11e8f07a51afac45037afee9d1"),
]


@pytest.mark.parametrize("mesaj, beklenen", NIST_VEKTORLERI)
def test_nist_vektorleri(mesaj, beklenen):
    assert sha256(mesaj).hex() == beklenen


def test_bir_milyon_a():
    # NIST uzun mesaj örneği: 1.000.000 adet 'a'
    beklenen = "cdc76e5c9914fb9281a1c7e284d73e67f1809a48a497200e046d39ccc7112cd0"
    assert sha256(b"a" * 1_000_000).hex() == beklenen


def test_parca_parca_besleme_tek_seferle_ayni():
    veri = bytes(range(256)) * 5
    tek = sha256(veri)
    for parca_boyu in (1, 3, 55, 56, 63, 64, 65, 127, 1000):
        h = SHA256()
        for i in range(0, len(veri), parca_boyu):
            h.update(veri[i:i + parca_boyu])
        assert h.digest() == tek, f"parça boyu {parca_boyu}"


def test_digest_durumu_bozmaz_ve_copy_bagimsizdir():
    h = SHA256(b"ab")
    kopya = h.copy()
    ilk = h.digest()
    assert h.digest() == ilk          # digest() ikinci kez çağrılınca aynı sonucu verir
    h.update(b"c")
    assert h.hexdigest() == NIST_VEKTORLERI[1][1]
    assert kopya.digest() == ilk      # kopya, asıl nesnedeki değişiklikten etkilenmez


def test_ozet_32_bayt_ve_tip_denetimi():
    assert len(sha256(b"x")) == 32
    with pytest.raises(TypeError):
        sha256("metin")  # type: ignore[arg-type]
