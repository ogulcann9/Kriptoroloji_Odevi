"""Mimari ve "sıfırdan kripto" kuralının otomatik denetimi.

Kaynak kodu AST (soyut sözdizimi ağacı) ile tarar; böylece yorum veya metin içindeki kelimeler yanlış
alarm üretmez, yalnızca gerçek import ve çağrılar yakalanır.
"""
import ast
import re
from pathlib import Path

PROJE = Path(__file__).resolve().parent.parent
APP = PROJE / "app"
MOTOR = APP / "crypto_engine"
# Teslim edilen tüm Python kodu: uygulama + yardımcı betikler (init_db.py vb. kök dosyalar dahil)
KAYNAKLAR = [APP, PROJE / "scripts"]

# Projenin hiçbir yerinde kullanılamayacak hazır kripto modülleri (bkz. rehber Bölüm 3).
YASAKLI_KRIPTO = {
    "hashlib", "hmac", "secrets", "cryptography", "Crypto", "Cryptodome",
    "nacl", "bcrypt", "passlib", "ssl",
}
# Kriptografik işte asla kullanılmayacak tahmin edilebilir üreteç.
YASAKLI_UYGULAMADA = YASAKLI_KRIPTO | {"random"}
# Kripto motoru başka katmanı, arayüzü, veritabanını, dosya sistemini ve logu bilmez.
MOTORDA_YASAKLI = YASAKLI_UYGULAMADA | {
    "app", "PyQt6", "psycopg", "sqlite3", "logging", "pathlib", "io", "shutil", "tempfile",
}
# Qt'nin kripto sınıfları da yasak.
QT_KRIPTO = re.compile(r"QCryptographicHash|QMessageAuthenticationCode|QSslKey|QPasswordDigestor")


def _py_dosyalari(kok: Path):
    return sorted(p for p in kok.rglob("*.py") if "__pycache__" not in p.parts)


def _teslim_dosyalari():
    dosyalar = [d for kok in KAYNAKLAR if kok.exists() for d in _py_dosyalari(kok)]
    return dosyalar + sorted(PROJE.glob("*.py"))


def _importlar(dosya: Path) -> set[str]:
    """Dosyadaki tüm importların en üst modül adlarını döndürür (göreli importlar '.' ile işaretlenir)."""
    agac = ast.parse(dosya.read_text(encoding="utf-8-sig"), filename=str(dosya))
    adlar: set[str] = set()
    for dugum in ast.walk(agac):
        if isinstance(dugum, ast.Import):
            adlar.update(a.name.split(".")[0] for a in dugum.names)
        elif isinstance(dugum, ast.ImportFrom):
            if dugum.level:  # göreli import: motor içinde kalmalı
                adlar.add("." + (dugum.module or ""))
            elif dugum.module:
                adlar.add(dugum.module.split(".")[0])
        elif isinstance(dugum, ast.Call) and isinstance(dugum.func, ast.Name):
            if dugum.func.id == "__import__":
                adlar.add("__import__")
    return adlar


def test_uygulamada_yasakli_kripto_modulu_yok():
    ihlaller = {}
    for dosya in _teslim_dosyalari():
        bulunan = _importlar(dosya) & YASAKLI_UYGULAMADA
        if bulunan:
            ihlaller[str(dosya.relative_to(PROJE))] = sorted(bulunan)
    assert not ihlaller, f"Yasaklı modül kullanımı: {ihlaller}"


def test_qt_kripto_siniflari_kullanilmiyor():
    ihlaller = [str(d.relative_to(PROJE)) for d in _teslim_dosyalari()
                if QT_KRIPTO.search(d.read_text(encoding="utf-8-sig"))]
    assert not ihlaller, f"Qt kripto sınıfı kullanımı: {ihlaller}"


def test_kripto_motoru_izole():
    ihlaller = {}
    for dosya in _py_dosyalari(MOTOR):
        importlar = _importlar(dosya)
        bulunan = importlar & (MOTORDA_YASAKLI | {"__import__"})
        # os yalnızca rng.py içinde, yalnızca entropi kaynağı (os.urandom) için kullanılabilir.
        if "os" in importlar and dosya.name != "rng.py":
            bulunan.add("os")
        if bulunan:
            ihlaller[str(dosya.relative_to(PROJE))] = sorted(bulunan)
    assert not ihlaller, f"Kripto motoru izolasyon ihlali: {ihlaller}"


def test_kripto_motoru_dosya_acmiyor():
    ihlaller = []
    for dosya in _py_dosyalari(MOTOR):
        agac = ast.parse(dosya.read_text(encoding="utf-8-sig"))
        for dugum in ast.walk(agac):
            if isinstance(dugum, ast.Call) and isinstance(dugum.func, ast.Name) \
                    and dugum.func.id in {"open", "print", "eval", "exec"}:
                ihlaller.append(f"{dosya.name}:{dugum.lineno} {dugum.func.id}()")
    assert not ihlaller, f"Kripto motorunda yasaklı çağrı: {ihlaller}"


def test_requirements_kripto_paketi_icermiyor():
    satirlar = (PROJE / "requirements.txt").read_text(encoding="utf-8-sig").lower().splitlines()
    paketler = {re.split(r"[\[=<>~! ]", s.strip())[0] for s in satirlar
                if s.strip() and not s.strip().startswith("#")}
    yasakli = {"cryptography", "pycryptodome", "pycryptodomex", "pynacl", "bcrypt", "passlib",
               "pyopenssl", "argon2-cffi", "scrypt", "rsa", "ecdsa"}
    assert not (paketler & yasakli), f"requirements.txt içinde kripto paketi: {paketler & yasakli}"


def test_gizli_dosyalar_gitignore_icinde():
    kurallar = (PROJE / ".gitignore").read_text(encoding="utf-8-sig").splitlines()
    for kalip in (".env", ".venv/", "logs/", "*.db"):
        assert kalip in kurallar, f".gitignore içinde eksik: {kalip}"
