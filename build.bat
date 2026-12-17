@echo off
setlocal
cd /d "%~dp0"

python -m pip install -r requirements.txt pyinstaller

REM Gera o executavel a partir do codigo-fonte em src\
python -m PyInstaller --onefile --noconsole --clean ^
  --distpath releases --workpath .build --specpath .build ^
  --add-data "%cd%\assets;assets" ^
  --name Spomierfy src\tray_app.py

rmdir /s /q .build 2>nul

echo.
echo Pronto: releases\Spomierfy.exe
echo.
echo O app guarda credenciais/token no registro do Windows:
echo   HKCU\Software\Spomierfy
echo Abra o menu da bandeja em Configuracoes para informar Client ID e Secret.
pause
