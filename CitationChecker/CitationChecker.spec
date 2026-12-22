# -*- mode: python ; coding: utf-8 -*-
# 빌드:  pyinstaller --clean --noconfirm CitationChecker.spec
a = Analysis(
    ['run.py'],
    pathex=['.'],
    datas=[('styles', 'styles')],            # 양식 규칙(JSON): exe 안에 넣어 두고, 실행 시 exe 옆 styles 폴더로 꺼냄
    hiddenimports=['openpyxl.cell._writer'],
    excludes=['numpy', 'pandas', 'PIL', 'matplotlib', 'scipy', 'IPython', 'pytest', 'lxml'],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz, a.scripts, a.binaries, a.datas, [],
    name='CitationChecker',
    console=False,                           # 검은 창 없이 화면만 실행. 문제 추적이 필요하면 True
    upx=False,
)
