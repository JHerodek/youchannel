"""Exporta o OpenAPI do motor para o build do cliente do renderer (F2-1-T03).

Uso: `uv run python -m youchannel_engine.openapi_export <arquivo.json>`.
A documentação não fica exposta em HTTP (ver `main.create_app`); o schema sai só aqui.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from youchannel_engine.core.config import Settings
from youchannel_engine.main import create_app

# Valores fictícios: o app é criado só para gerar o schema; nada é aberto nem gravado.
_SETTINGS_EXPORTACAO = Settings(port=1, session_token="exportacao", data_dir=Path.cwd())


def exporta(destino: Path) -> None:
    schema = create_app(_SETTINGS_EXPORTACAO).openapi()
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_text(json.dumps(schema, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def main(argv: list[str] | None = None) -> None:
    args = sys.argv[1:] if argv is None else argv
    if len(args) != 1:
        raise SystemExit("uso: python -m youchannel_engine.openapi_export <arquivo.json>")
    exporta(Path(args[0]))


if __name__ == "__main__":
    main()
