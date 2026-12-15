"""Gera os ícones do app a partir do logo (EF RF-29, tarefa F1-1-T06).

Uso (a partir da raiz do repositório):
    uv run --with pillow python scripts/build-icons.py

Entradas: docs/logo-youchannel-fundo-claro.webp e docs/logo-youchannel-fundo-escuro.webp.
Saídas:
    app/resources/icon.ico     ICO com 16, 32, 48 e 256 px (instalador, atalho, janela)
    app/resources/icon.png     símbolo em 256 px (janela e barra de tarefas)
    app/resources/tray.png     símbolo em 32 px (bandeja)
    app/resources/brand/       logos completos, nas duas variantes
"""

from __future__ import annotations

import shutil
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
DOCS = ROOT / "docs"
RESOURCES = ROOT / "app" / "resources"
BRAND = RESOURCES / "brand"

SOURCE_LIGHT = DOCS / "logo-youchannel-fundo-claro.webp"
SOURCE_DARK = DOCS / "logo-youchannel-fundo-escuro.webp"

# Região do símbolo (sem o texto "youchannel") na imagem de 1024×1024, medida no logo.
SYMBOL_BOX = (120, 380, 340, 640)
ICO_SIZES = [(16, 16), (32, 32), (48, 48), (256, 256)]


def crop_symbol(source: Path) -> Image.Image:
    image = Image.open(source).convert("RGBA")
    symbol = image.crop(SYMBOL_BOX)
    alpha_box = symbol.getchannel("A").getbbox()
    if alpha_box is None:
        raise SystemExit(f"símbolo não encontrado em {source}")
    symbol = symbol.crop(alpha_box)
    # Quadrado transparente com margem de 4% para o símbolo não encostar na borda do ícone.
    side = max(symbol.size)
    margin = round(side * 0.04)
    square = Image.new("RGBA", (side + 2 * margin, side + 2 * margin), (0, 0, 0, 0))
    square.paste(symbol, ((square.width - symbol.width) // 2, (square.height - symbol.height) // 2))
    return square


def main() -> None:
    RESOURCES.mkdir(parents=True, exist_ok=True)
    BRAND.mkdir(parents=True, exist_ok=True)

    # O Pillow só grava no ICO tamanhos até o da imagem de origem; o símbolo recortado tem
    # ~230 px, então a origem é levada a 256 px antes de gravar o ICO.
    symbol = crop_symbol(SOURCE_LIGHT).resize((256, 256), Image.Resampling.LANCZOS)
    symbol.save(RESOURCES / "icon.png")
    symbol.resize((32, 32), Image.Resampling.LANCZOS).save(RESOURCES / "tray.png")
    symbol.save(RESOURCES / "icon.ico", format="ICO", sizes=ICO_SIZES)

    shutil.copyfile(SOURCE_LIGHT, BRAND / "logo-fundo-claro.webp")
    shutil.copyfile(SOURCE_DARK, BRAND / "logo-fundo-escuro.webp")
    print(f"ícones gerados em {RESOURCES.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
