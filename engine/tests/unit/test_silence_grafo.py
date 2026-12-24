"""Grafo do corte de silêncios: sem arquivo quando cabe na linha de comando (FP-T03)."""

from __future__ import annotations

from pathlib import Path

from youchannel_engine.pipeline.edit.silence import LIMITE_DO_GRAFO_NA_LINHA, argumentos_do_grafo


def test_fp_t03_grafo_curto_vai_na_linha_sem_arquivo(tmp_path: Path) -> None:
    # `-filter_complex_script` não existe no FFmpeg recente do build Windows do release.
    argumentos, script = argumentos_do_grafo("[0:a:0]atrim=start=0:end=1[outa]", tmp_path)

    assert argumentos == ["-filter_complex", "[0:a:0]atrim=start=0:end=1[outa]"]
    assert script is None
    assert list(tmp_path.iterdir()) == []


def test_fp_t03_grafo_longo_vai_em_arquivo_e_e_apagado_pelo_chamador(tmp_path: Path) -> None:
    grafo = "[0:a:0]atrim=start=0:end=1[a0];" * (LIMITE_DO_GRAFO_NA_LINHA // 20 + 1)

    argumentos, script = argumentos_do_grafo(grafo, tmp_path)

    assert script is not None and script.parent == tmp_path
    assert argumentos == ["-filter_complex_script", str(script)]
    assert script.read_text(encoding="utf-8") == grafo
