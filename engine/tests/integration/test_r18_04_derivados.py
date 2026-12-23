"""R18-04: miniatura desligada e descarte removem os derivados do disco (RN-05, RF-21)."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path

import pytest
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from youchannel_engine import review
from youchannel_engine.db.migrate import migrate_database
from youchannel_engine.db.models import Derivative, Item, Job, Setting
from youchannel_engine.db.session import create_sqlite_engine, database_path
from youchannel_engine.jobs.cleanup import (
    SETTING_CLEANUP_ENABLED,
    SETTING_RAW_TO_TRASH,
    limpar_apos_edicao,
)
from youchannel_engine.jobs.queue import JobQueue, JobState
from youchannel_engine.jobs.worker import Worker
from youchannel_engine.pipeline.edit.etapas import ETAPA_QUADROS, salva_etapas_do_item
from youchannel_engine.pipeline.thumbnails.handler import criar_handler_thumbnails


@pytest.fixture
def banco(tmp_path: Path) -> Iterator[Engine]:
    migrate_database(tmp_path / "dados")
    engine = create_sqlite_engine(database_path(tmp_path / "dados"))
    yield engine
    engine.dispose()


def _arquivo(caminho: Path) -> Path:
    caminho.parent.mkdir(parents=True, exist_ok=True)
    caminho.write_bytes(b"conteudo")
    return caminho


def _item(engine: Engine, bruto: Path, derivados: list[tuple[str, Path]]) -> int:
    with Session(engine) as session:
        item = Item(
            source_path=str(bruto),
            file_hash="h",
            state="transcrito",
            created_at=datetime(2026, 12, 22, tzinfo=UTC),
        )
        session.add(item)
        session.flush()
        for kind, caminho in derivados:
            session.add(Derivative(item_id=item.id, kind=kind, path=str(caminho), params={}))
        session.commit()
        return item.id


def _quadros_e_capa(pasta: Path) -> list[tuple[str, Path]]:
    pasta_item = pasta / "thumbnails-1"
    return [
        ("thumbnail", pasta_item / "quadro-1.jpg"),
        ("thumbnail", pasta_item / "quadro-2.jpg"),
        ("capa", pasta_item / "capa.jpg"),
    ]


def _desliga_quadros_e_roda(engine: Engine, item_id: int, pasta: Path) -> None:
    salva_etapas_do_item(engine, item_id, {ETAPA_QUADROS: False})
    fila = JobQueue(engine)
    job_id = fila.enqueue(item_id, "gerar_thumbnails")
    Worker(fila, {"gerar_thumbnails": criar_handler_thumbnails(engine, pasta)}).process_next()
    with Session(engine) as session:
        job = session.get(Job, job_id)
        assert job is not None and job.state == JobState.CONCLUIDO, job.error if job else job


def _descarta(engine: Engine, item_id: int) -> None:
    with Session(engine) as session:
        review.descarta(session, item_id)


def _linhas(engine: Engine, item_id: int) -> list[Derivative]:
    with Session(engine) as session:
        return list(session.scalars(select(Derivative).where(Derivative.item_id == item_id)))


def _configura(engine: Engine, chave: str, valor: str) -> None:
    with Session(engine) as session:
        session.merge(Setting(key=chave, value=valor))
        session.commit()


def test_r18_04_miniatura_desligada_remove_quadros_e_capa(banco: Engine, tmp_path: Path) -> None:
    pasta = tmp_path / "derivados"
    bruto = _arquivo(tmp_path / "bruto.mp4")
    derivados = _quadros_e_capa(pasta)
    for _, caminho in derivados:
        _arquivo(caminho)
    corte = _arquivo(pasta / "item-1-sem-silencios.mp4")
    item_id = _item(banco, bruto, [*derivados, ("corte", corte)])

    _desliga_quadros_e_roda(banco, item_id, pasta)

    assert [linha.kind for linha in _linhas(banco, item_id)] == ["corte"]
    assert not any(caminho.exists() for _, caminho in derivados)
    assert corte.exists()
    assert bruto.exists()
    assert (pasta / "thumbnails-1").is_dir()


def test_r18_04_miniatura_desligada_nao_apaga_fora_da_pasta_do_item(
    banco: Engine, tmp_path: Path
) -> None:
    pasta = tmp_path / "derivados"
    bruto = _arquivo(tmp_path / "bruto.mp4")
    fora = _arquivo(tmp_path / "outra" / "capa.jpg")
    item_id = _item(banco, bruto, [("capa", fora)])

    _desliga_quadros_e_roda(banco, item_id, pasta)

    assert _linhas(banco, item_id) == []
    assert fora.exists()


def test_r18_04_miniatura_desligada_com_arquivo_ausente_nao_gera_erro(
    banco: Engine, tmp_path: Path
) -> None:
    pasta = tmp_path / "derivados"
    bruto = _arquivo(tmp_path / "bruto.mp4")
    for _, caminho in _quadros_e_capa(pasta):
        caminho.parent.mkdir(parents=True, exist_ok=True)
    item_id = _item(banco, bruto, _quadros_e_capa(pasta))

    _desliga_quadros_e_roda(banco, item_id, pasta)

    assert _linhas(banco, item_id) == []


@pytest.mark.parametrize("bruto_para_lixeira", ["0", "1"])
def test_r18_04_descartar_apaga_derivados_e_mantem_o_bruto(
    banco: Engine, tmp_path: Path, bruto_para_lixeira: str
) -> None:
    pasta = tmp_path / "derivados"
    bruto = _arquivo(tmp_path / "bruto.mp4")
    derivados = [*_quadros_e_capa(pasta), ("legendado", pasta / "item-1-legendado.mp4")]
    for _, caminho in derivados:
        _arquivo(caminho)
    # No modo de teste o derivado é o próprio bruto (RN-05).
    item_id = _item(banco, bruto, [*derivados, ("corte", bruto)])
    _configura(banco, SETTING_RAW_TO_TRASH, bruto_para_lixeira)

    _descarta(banco, item_id)

    assert [linha.path for linha in _linhas(banco, item_id)] == [str(bruto)]
    assert not any(caminho.exists() for _, caminho in derivados)
    assert bruto.exists()
    with Session(banco) as session:
        item = session.get(Item, item_id)
        assert item is not None and item.state == "descartado"


def test_r18_04_descartar_com_arquivo_ausente_nao_gera_erro(banco: Engine, tmp_path: Path) -> None:
    bruto = _arquivo(tmp_path / "bruto.mp4")
    (tmp_path / "derivados").mkdir()
    item_id = _item(banco, bruto, [("legendado", tmp_path / "derivados" / "sumiu.mp4")])

    _descarta(banco, item_id)

    assert _linhas(banco, item_id) == []


def test_r18_04_descartado_com_edicao_pendente_apaga_no_fim(banco: Engine, tmp_path: Path) -> None:
    bruto = _arquivo(tmp_path / "bruto.mp4")
    derivado = _arquivo(tmp_path / "derivados" / "item-1-sem-silencios.mp4")
    item_id = _item(banco, bruto, [("corte", derivado)])
    fila = JobQueue(banco)
    job_id = fila.enqueue(item_id, "legendar")

    _descarta(banco, item_id)
    assert derivado.exists()

    fila.cancel(job_id)
    limpar_apos_edicao(banco, item_id)

    assert not derivado.exists()
    assert _linhas(banco, item_id) == []


def test_r18_04_limpeza_desligada_preserva_os_derivados_no_descarte(
    banco: Engine, tmp_path: Path
) -> None:
    bruto = _arquivo(tmp_path / "bruto.mp4")
    derivado = _arquivo(tmp_path / "derivados" / "item-1-legendado.mp4")
    item_id = _item(banco, bruto, [("legendado", derivado)])
    _configura(banco, SETTING_CLEANUP_ENABLED, "0")

    _descarta(banco, item_id)

    assert derivado.exists()
    assert len(_linhas(banco, item_id)) == 1
