"""R18-12: no Windows, derivado aberto (player, FFmpeg) não vira falha definitiva nem órfão."""

from __future__ import annotations

import asyncio
import os
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from youchannel_engine import main, review
from youchannel_engine.core.config import Settings
from youchannel_engine.db.migrate import migrate_database
from youchannel_engine.db.models import Derivative, Item, Job, Setting, Transcript
from youchannel_engine.db.session import create_sqlite_engine, database_path
from youchannel_engine.jobs import cleanup
from youchannel_engine.jobs.queue import JobQueue, JobState
from youchannel_engine.jobs.worker import Worker
from youchannel_engine.pipeline.edit import handler_legendas
from youchannel_engine.pipeline.edit.etapas import salva_etapas_do_item
from youchannel_engine.pipeline.edit.silence import saida_atomica

DEPOIS_DA_ESPERA = timedelta(minutes=2)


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


def _worker(engine: Engine, tmp_path: Path) -> tuple[JobQueue, Worker]:
    fila = JobQueue(engine)
    settings = Settings(port=8765, session_token="t", data_dir=tmp_path / "dados")
    return fila, Worker(fila, main.handlers_do_pipeline(settings, engine, fila))


def _job(engine: Engine, job_id: int) -> Job:
    with Session(engine) as session:
        return session.get_one(Job, job_id)


def _caminhos(engine: Engine, item_id: int) -> list[str]:
    with Session(engine) as session:
        return list(session.scalars(select(Derivative.path).where(Derivative.item_id == item_id)))


def _prende(monkeypatch: pytest.MonkeyPatch, preso: Path) -> None:
    """Simula o Windows: apagar o arquivo aberto em outro programa levanta `PermissionError`."""
    original = Path.unlink

    def unlink(self: Path, missing_ok: bool = False) -> None:
        if self == preso:
            raise PermissionError(32, "file in use", str(self))
        original(self, missing_ok=missing_ok)

    monkeypatch.setattr(Path, "unlink", unlink)


@pytest.mark.parametrize(
    ("kind", "etapa", "derivado", "pasta_do_arquivo"),
    [
        ("cortar_silencios", "corte", "corte", "."),
        ("reenquadrar", "reenquadramento", "reenquadrado", "."),
        ("legendar", "legendas", "legendado", "."),
        ("gerar_thumbnails", "quadros", "capa", "thumbnails-1"),
    ],
)
def test_r18_12_etapa_desligada_com_arquivo_em_uso_apaga_na_retentativa(
    banco: Engine,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    kind: str,
    etapa: str,
    derivado: str,
    pasta_do_arquivo: str,
) -> None:
    pasta = tmp_path / "dados" / "derivados" / pasta_do_arquivo
    preso = _arquivo(pasta / "preso.mp4")
    livre = _arquivo(pasta / "livre.mp4")
    bruto = _arquivo(tmp_path / "bruto.mp4")
    item_id = _item(banco, bruto, [(derivado, preso), (derivado, livre)])
    salva_etapas_do_item(banco, item_id, {etapa: False})
    fila, worker = _worker(banco, tmp_path)
    job_id = fila.enqueue(item_id, kind)

    with monkeypatch.context() as contexto:
        _prende(contexto, preso)
        worker.process_next()

    job = _job(banco, job_id)
    assert (job.state, job.attempts) == (JobState.NA_FILA, 1), job.error
    assert _caminhos(banco, item_id) == [str(preso)]
    assert not livre.exists()

    worker.process_next(datetime.now(UTC) + DEPOIS_DA_ESPERA)

    assert _job(banco, job_id).state == JobState.CONCLUIDO
    assert not preso.exists()
    assert _caminhos(banco, item_id) == []


def test_r18_12_troca_do_derivado_em_uso_e_tentada_de_novo(
    banco: Engine, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    pasta = tmp_path / "dados" / "derivados"
    bruto = _arquivo(tmp_path / "bruto.mp4")
    item_id = _item(banco, bruto, [])
    antigo = _arquivo(pasta / f"item-{item_id}-legendado.mp4")
    with Session(banco) as session:
        session.add(Derivative(item_id=item_id, kind="legendado", path=str(antigo), params={}))
        session.add(
            Transcript(
                item_id=item_id,
                language="pt",
                text="oi",
                segments=[{"start": 0.0, "end": 1.0, "text": "oi"}],
            )
        )
        session.commit()
    salva_etapas_do_item(
        banco, item_id, {"corte": False, "reenquadramento": False, "legendas": True}
    )

    def queima(_video: Path, _blocos: Any, destino: Path, *_resto: Any) -> None:
        with saida_atomica(destino) as parcial:
            parcial.write_bytes(b"novo")

    def em_uso(_origem: Path, destino: Path) -> None:
        raise PermissionError(32, "file in use", str(destino))

    monkeypatch.setattr(handler_legendas, "queima_legendas", queima)
    fila, worker = _worker(banco, tmp_path)
    job_id = fila.enqueue(item_id, "legendar")

    with monkeypatch.context() as contexto:
        contexto.setattr(os, "replace", em_uso)
        worker.process_next()

    assert _job(banco, job_id).state == JobState.NA_FILA
    assert antigo.read_bytes() == b"conteudo"

    worker.process_next(datetime.now(UTC) + DEPOIS_DA_ESPERA)

    assert _job(banco, job_id).state == JobState.CONCLUIDO
    assert antigo.read_bytes() == b"novo"


def _descarta_com_arquivo_em_uso(
    engine: Engine, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> tuple[int, Path, Path]:
    bruto = _arquivo(tmp_path / "bruto.mp4")
    preso = _arquivo(tmp_path / "dados" / "derivados" / "item-1-legendado.mp4")
    item_id = _item(engine, bruto, [("legendado", preso), ("corte", bruto)])
    with monkeypatch.context() as contexto:
        _prende(contexto, preso)
        with Session(engine) as session:
            review.descarta(session, item_id)
        cleanup.repetir_limpezas_pendentes(engine)  # ainda aberto: a linha fica
    assert preso.exists()
    assert str(preso) in _caminhos(engine, item_id)
    return item_id, bruto, preso


def test_r18_12_limpeza_pendente_apaga_quando_o_arquivo_e_liberado(
    banco: Engine, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    item_id, bruto, preso = _descarta_com_arquivo_em_uso(banco, tmp_path, monkeypatch)

    cleanup.repetir_limpezas_pendentes(banco)

    assert not preso.exists()
    assert bruto.exists()
    assert _caminhos(banco, item_id) == [str(bruto)]


def test_r18_12_limpeza_pendente_respeita_a_limpeza_desligada(
    banco: Engine, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    item_id, _bruto, preso = _descarta_com_arquivo_em_uso(banco, tmp_path, monkeypatch)
    with Session(banco) as session:
        session.merge(Setting(key=cleanup.SETTING_CLEANUP_ENABLED, value="0"))
        session.commit()

    cleanup.repetir_limpezas_pendentes(banco)

    assert preso.exists()
    assert str(preso) in _caminhos(banco, item_id)


def test_r18_12_limpeza_pendente_nao_toca_item_aberto(banco: Engine, tmp_path: Path) -> None:
    derivado = _arquivo(tmp_path / "dados" / "derivados" / "item-1-legendado.mp4")
    item_id = _item(banco, _arquivo(tmp_path / "bruto.mp4"), [("legendado", derivado)])

    cleanup.repetir_limpezas_pendentes(banco)

    assert derivado.exists()
    assert _caminhos(banco, item_id) == [str(derivado)]


def test_r18_12_o_tique_do_motor_repete_a_limpeza_pendente(
    banco: Engine, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _item_id, _bruto, preso = _descarta_com_arquivo_em_uso(banco, tmp_path, monkeypatch)

    async def um_tique_so(_segundos: float) -> None:
        raise asyncio.CancelledError

    monkeypatch.setattr(asyncio, "sleep", um_tique_so)
    with pytest.raises(asyncio.CancelledError):
        asyncio.run(main._tique_do_agendador(banco, JobQueue(banco)))

    assert not preso.exists()
