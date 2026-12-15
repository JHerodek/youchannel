# Empacotamento do motor com PyInstaller em modo onedir (RP-03).
# Gera dist/youchannel_engine/ com o executável e os recursos (alembic.ini, migrations/).
# Uso: `make build` (ou `uv run pyinstaller --noconfirm youchannel_engine.spec` em engine/).
from PyInstaller.utils.hooks import collect_submodules

a = Analysis(
    ["src/youchannel_engine/__main__.py"],
    pathex=["src"],
    binaries=[],
    datas=[("migrations", "migrations"), ("alembic.ini", ".")],
    # uvicorn carrega protocolos e loops por nome, então o PyInstaller não os vê sozinho.
    hiddenimports=collect_submodules("uvicorn"),
    hookspath=[],
    excludes=[],
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="youchannel_engine",
    # Console aberto para o stderr chegar ao app; o app o oculta com windowsHide.
    console=True,
    upx=False,
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    name="youchannel_engine",
)
