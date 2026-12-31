@echo off
setlocal
cd /d "%~dp0"
if exist ".venv\Scripts\streamlit.exe" goto calistir

set "PY="
where py >nul 2>nul && py -3 -c "import sys; sys.exit(sys.version_info < (3,11))" >nul 2>nul && set "PY=py -3"
if not defined PY python -c "import sys; sys.exit(sys.version_info < (3,11))" >nul 2>nul && set "PY=python"
if not defined PY "%USERPROFILE%\anaconda3\python.exe" -c "import sys; sys.exit(sys.version_info < (3,11))" >nul 2>nul && set PY="%USERPROFILE%\anaconda3\python.exe"
if not defined PY goto python_yok

echo Ilk kurulum yapiliyor, birkac dakika surebilir...
%PY% -m venv .venv
if errorlevel 1 goto hata
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 goto hata

:calistir
echo KentNabiz aciliyor. Kapatmak icin bu pencerede Ctrl+C yapin.
".venv\Scripts\python.exe" -m streamlit run app.py
pause
exit /b

:python_yok
echo Python 3.11 veya ustu bulunamadi. python.org adresinden Python 3.13 kurun.
pause
exit /b 1

:hata
echo Kurulum tamamlanamadi. Yukaridaki mesaji kopyalayip Claude'a gonderin.
pause
exit /b 1
