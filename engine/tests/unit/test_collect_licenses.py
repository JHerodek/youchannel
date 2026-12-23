"""Textos de licença que vão no instalador (FP-T01)."""

from __future__ import annotations

import importlib.util
from pathlib import Path
from types import ModuleType

RAIZ = Path(__file__).resolve().parents[3]
SCRIPT = RAIZ / "scripts" / "collect-licenses.py"


def _carregar() -> ModuleType:
    spec = importlib.util.spec_from_file_location("collect_licenses", SCRIPT)
    assert spec is not None and spec.loader is not None
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


licencas = _carregar()


def test_fp_t01_dependencias_incluem_as_indiretas_e_nao_as_de_desenvolvimento() -> None:
    nomes = {
        licencas.normaliza(d.metadata["Name"]) for d in licencas.dependencias_python("fastapi")
    }
    assert {"starlette", "pydantic", "pydantic-core"} <= nomes
    assert "fastapi" not in nomes

    motor = licencas.dependencias_python("youchannel-engine")
    do_motor = {licencas.normaliza(d.metadata["Name"]) for d in motor}
    assert {"av", "mediapipe", "pillow"} <= do_motor
    assert not {"pytest", "ruff", "mypy", "pyinstaller"} & do_motor


def test_fp_t01_copia_mantem_textos_de_mesmo_nome(tmp_path: Path) -> None:
    for pasta in ("a", "b"):
        (tmp_path / pasta).mkdir()
        (tmp_path / pasta / "LICENSE").write_text(pasta, encoding="utf-8")
    destino = tmp_path / "saida"

    origem = [tmp_path / "a" / "LICENSE", tmp_path / "b" / "LICENSE"]
    assert licencas.copia("app-@escopo/pacote@1", origem, destino)
    copiados = sorted((destino / "app-@escopo__pacote@1").iterdir())
    assert sorted(c.read_text(encoding="utf-8") for c in copiados) == ["a", "b"]


def test_fp_t01_pacote_sem_texto_nao_cria_pasta(tmp_path: Path) -> None:
    assert not licencas.copia("x", [tmp_path / "LICENSE"], tmp_path / "saida")
    assert not (tmp_path / "saida" / "x").exists()


def test_fp_t01_instalador_leva_licencas_e_arquivo_do_canal_beta() -> None:
    builder = (RAIZ / "app" / "electron-builder.yml").read_text(encoding="utf-8")
    release = (RAIZ / ".github" / "workflows" / "release.yml").read_text(encoding="utf-8")
    assert "from: resources/licenses" in builder
    assert "scripts/collect-licenses.py" in release
    # Uma versão -beta gera beta.yml no lugar de latest.yml.
    assert "app/release/beta.yml" in release and "app/release/latest.yml" in release
