# Empacotamento do motor com PyInstaller em modo onedir (RP-03).
# Gera dist/youchannel_engine/ com o executável e os recursos (alembic.ini, migrations/,
# modelo de rosto e MediaPipe).
# Uso: `make build` (ou `uv run pyinstaller --noconfirm youchannel_engine.spec` em engine/).
from PyInstaller.utils.hooks import collect_all, collect_submodules

# O MediaPipe carrega `mediapipe.tasks.c` e a libmediapipe por nome, em tempo de execução.
mediapipe_datas, mediapipe_binaries, mediapipe_imports = collect_all("mediapipe")

a = Analysis(
    ["src/youchannel_engine/__main__.py"],
    pathex=["src"],
    binaries=mediapipe_binaries,
    datas=[
        ("migrations", "migrations"),
        ("alembic.ini", "."),
        # Modelo de rosto do reenquadramento (ver `caminho_do_modelo` em pipeline/edit/reframe.py).
        (
            "src/youchannel_engine/pipeline/edit/modelos/blaze_face_short_range.tflite",
            "youchannel_engine/pipeline/edit/modelos",
        ),
        *mediapipe_datas,
    ],
    # uvicorn carrega protocolos e loops por nome, então o PyInstaller não os vê sozinho.
    hiddenimports=[*collect_submodules("uvicorn"), *mediapipe_imports],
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
