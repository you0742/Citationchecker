@echo off
rem ==== Citation Checker : build CitationChecker.exe (Windows) ====
rem Needs Python 3.10+ (tkinter included).  Double-click this file.
chcp 65001 >nul
cd /d "%~dp0"

set PY=py -3
%PY% --version >nul 2>&1 || set PY=python
%PY% --version >nul 2>&1 || (echo Python not found. Install Python 3.10+ from python.org and tick "Add to PATH". & pause & exit /b 1)

echo [1/3] Creating a clean build environment...
%PY% -m venv .build_venv || (echo venv failed & pause & exit /b 1)
call .build_venv\Scripts\activate.bat

echo [2/3] Installing packages...
python -m pip install --upgrade pip >nul
python -m pip install pyinstaller openpyxl pypdf || (echo pip install failed & pause & exit /b 1)

echo [3/3] Building exe...
pyinstaller --clean --noconfirm CitationChecker.spec || (echo build failed & pause & exit /b 1)

call .build_venv\Scripts\deactivate.bat
echo.
echo Done:  dist\CitationChecker.exe
echo Put CitationChecker.exe in any folder.  A "styles" folder is created next to it on first run.
pause
