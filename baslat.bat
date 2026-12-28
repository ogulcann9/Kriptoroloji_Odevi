@echo off
rem Muhur (kriptoloji mesajlasma uygulamasi) icin tek giris noktasi. Sirasiyla:
rem   1) Python 3.11+ kontrolu ("python", olmazsa "py -3")
rem   2) .venv yoksa ya da bu bilgisayarda calismiyorsa kurar, paketleri yukler
rem   3) .env yoksa ilk_kurulum.py ile PostgreSQL parolasini sorup .env olusturur
rem   4) init_db.py: veritabanlarini, tablolari ve demo hesaplari kurar (tekrar calistirmak guvenlidir)
rem   5) uygulamayi konsolsuz baslatir
rem Kurulum isaret dosyasi kullanilmaz: her adim her acilista gercek durumu kontrol eder.
rem Herhangi bir adimda hata olursa pencere kapanmaz, aciklama yazar ve bekler.
setlocal
chcp 65001 >nul
set PYTHONUTF8=1
cd /d "%~dp0"
title Muhur

rem ---------------------------------------------------------------- 1) Python
set "PYCMD="
python -c "import sys; sys.exit(0 if sys.version_info >= (3, 11) else 3)" >nul 2>&1
if not errorlevel 1 set "PYCMD=python"
if not defined PYCMD (
    py -3 -c "import sys; sys.exit(0 if sys.version_info >= (3, 11) else 3)" >nul 2>&1
    if not errorlevel 1 set "PYCMD=py -3"
)
if not defined PYCMD goto :python_yok

rem ---------------------------------------------------------------- 2) Sanal ortam ve paketler
if exist ".venv\Scripts\python.exe" (
    ".venv\Scripts\python.exe" -c "import sys" >nul 2>&1
    if errorlevel 1 (
        echo Sanal ortam bu bilgisayarda calismiyor, baska bir bilgisayardan kopyalanmis olabilir.
        echo Eski sanal ortam siliniyor ve yeniden kuruluyor...
        rmdir /s /q ".venv"
    )
)
rem Kurulum gerekiyorsa once klasor yolunun uzunlugu denetlenir: PyQt6 paketindeki en uzun dosya .venv altinda
rem ~144 karakterlik bir yola sahiptir; Windows'ta uzun yol destegi kapaliyken tam yol 259 karakteri asarsa
rem pip kurulumu yarida kirilir.
set "KURULUM="
if not exist ".venv\Scripts\python.exe" set "KURULUM=1"
if not defined KURULUM (
    ".venv\Scripts\python.exe" -c "import PyQt6.QtWidgets, psycopg" >nul 2>&1
    if errorlevel 1 set "KURULUM=1"
)
if defined KURULUM (
    %PYCMD% -c "import os, sys; sys.exit(0 if len(os.getcwd()) + 151 <= 259 else 4)"
    if errorlevel 1 goto :yol_uzun
)
if not exist ".venv\Scripts\python.exe" (
    echo Sanal ortam olusturuluyor...
    %PYCMD% -m venv .venv
    if errorlevel 1 goto :venv_hata
)
".venv\Scripts\python.exe" -c "import PyQt6.QtWidgets, psycopg" >nul 2>&1
if errorlevel 1 (
    echo Gerekli paketler yukleniyor. Internet baglantisi gerekir, bu adim birkac dakika surebilir...
    ".venv\Scripts\python.exe" -m pip install -r requirements.txt
    if errorlevel 1 goto :pip_hata
)

rem ---------------------------------------------------------------- 3) .env (PostgreSQL parolasi)
if not exist ".env" (
    ".venv\Scripts\python.exe" ilk_kurulum.py
    if errorlevel 1 goto :adim_hata
)

rem ---------------------------------------------------------------- 4) Veritabani
".venv\Scripts\python.exe" init_db.py
if errorlevel 1 goto :adim_hata

rem ---------------------------------------------------------------- 5) Uygulama
rem Konsolsuz Python (pythonw) ile baslatilir; siyah pencere ekranda kalmaz. Ayrinti logs\app.log dosyasindadir.
start "" ".venv\Scripts\pythonw.exe" -m app.main
exit /b 0

:python_yok
echo.
echo [HATA] Python 3.11 veya daha yeni bir surum bulunamadi.
echo        python.org adresinden Python 3.13'u indirip kurun. Kurulumun ilk ekraninda
echo        "Add python.exe to PATH" kutusunu isaretleyin, sonra baslat.bat'i yeniden calistirin.
goto :bekle

:yol_uzun
echo.
echo [HATA] Klasorun bulundugu yol cok uzun:
echo        %CD%
echo        Windows uzun dosya yollarini desteklemedigi icin gerekli paketler bu konuma kurulamaz.
echo        Bu klasoru (baslat.bat dosyasinin bulundugu klasor) C:\Muhur gibi kisa bir konuma tasiyip baslat.bat'i oradan calistirin.
goto :bekle

:venv_hata
echo.
echo [HATA] Sanal ortam olusturulamadi. Python kurulumunu ve klasore yazma izninizi kontrol edin.
goto :bekle

:pip_hata
echo.
echo [HATA] Paketler yuklenemedi. Internet baglantinizi kontrol edip baslat.bat'i yeniden calistirin.
echo        Yarim kalan kurulum bir sonraki calistirmada otomatik olarak tamamlanir.
goto :bekle

:adim_hata
echo.
echo Kurulum yukaridaki hata nedeniyle durdu. Sorunu giderip baslat.bat'i yeniden calistirin.
goto :bekle

:bekle
echo.
pause
exit /b 1
