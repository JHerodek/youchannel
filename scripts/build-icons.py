"""Gera os ícones do app a partir do logo (EF RF-29, tarefa F1-1-T06).

Uso (a partir da raiz do repositório):
    uv run --with pillow python scripts/build-icons.py

Entradas: docs/logo-youchannel-fundo-claro.webp e docs/logo-youchannel-fundo-escuro.webp.
Saídas:
    app/resources/icon.ico     ICO com 16, 32, 48 e 256 px (instalador, atalho, janela)
    app/resources/icon.png     símbolo em 256 px (janela e barra de tarefas)
    app/resources/tray.png     símbolo em 32 px (bandeja)
    app/resources/tray-publicado.png, tray-falhou.png
                               ícone da bandeja com a marca do resultado (RF-15)
    app/resources/brand/       logos completos, nas duas variantes
"""

from __future__ import annotations

import shutil
from pathlib import Path

from PIL import Image, ImageDraw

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


def with_badge(icon: Image.Image, success: bool) -> Image.Image:
    """Marca no canto inferior direito; a forma (visto ou X) não depende só da cor."""
    scale = 8
    size = icon.width * scale
    badge = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(badge)

    def point(x: float, y: float) -> tuple[float, float]:
        return (x * size, y * size)

    color = (22, 130, 60, 255) if success else (200, 30, 30, 255)
    draw.ellipse(
        (point(0.40, 0.40), point(1, 1)), fill=color, outline="white", width=round(size / 32)
    )
    strokes = (
        [[(0.53, 0.71), (0.65, 0.82), (0.86, 0.59)]]
        if success
        else [[(0.58, 0.58), (0.82, 0.82)], [(0.82, 0.58), (0.58, 0.82)]]
    )
    for stroke in strokes:
        draw.line([point(*p) for p in stroke], fill="white", width=round(size / 11), joint="curve")
    return Image.alpha_composite(icon, badge.resize(icon.size, Image.Resampling.LANCZOS))


def build_tray_badges() -> None:
    tray = Image.open(RESOURCES / "tray.png").convert("RGBA")
    with_badge(tray, success=True).save(RESOURCES / "tray-publicado.png")
    with_badge(tray, success=False).save(RESOURCES / "tray-falhou.png")


def main() -> None:
    RESOURCES.mkdir(parents=True, exist_ok=True)
    BRAND.mkdir(parents=True, exist_ok=True)

    # O Pillow só grava no ICO tamanhos até o da imagem de origem; o símbolo recortado tem
    # ~230 px, então a origem é levada a 256 px antes de gravar o ICO.
    symbol = crop_symbol(SOURCE_LIGHT).resize((256, 256), Image.Resampling.LANCZOS)
    symbol.save(RESOURCES / "icon.png")
    symbol.resize((32, 32), Image.Resampling.LANCZOS).save(RESOURCES / "tray.png")
    symbol.save(RESOURCES / "icon.ico", format="ICO", sizes=ICO_SIZES)

    build_tray_badges()

    shutil.copyfile(SOURCE_LIGHT, BRAND / "logo-fundo-claro.webp")
    shutil.copyfile(SOURCE_DARK, BRAND / "logo-fundo-escuro.webp")
    print(f"ícones gerados em {RESOURCES.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
