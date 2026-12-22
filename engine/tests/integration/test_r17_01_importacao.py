"""Retomada da importação sem duplicar itens nem deixar órfãos (R17-01; RF-02, RF-27, RNF-09).

A queda do motor é simulada com uma `BaseException`, que o worker não trata: o job fica em
execução, como após um encerramento abrupto, e `recover_interrupted` o devolve à fila.
"""

from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from youchannel_engine import settings_store
from youchannel_engine.db.migrate import migrate_database
from youchannel_engine.db.models import Account, Item, ItemMetadata, Job, Publication
from youchannel_engine.db.session import create_sqlite_engine, database_path
from youchannel_engine.jobs.chain import depois_da_importacao
from youchannel_engine.jobs.queue import JobQueue, JobState
from youchannel_engine.jobs.worker import Handler, JobContext, Worker
from youchannel_engine.pipeline.automatico import agenda_na_revisao, aplica_modo_automatico
from youchannel_engine.pipeline.importer.handler import criar_handler_importar
from youchannel_engine.pipeline.importer.probe import MediaInfo
from youchannel_engine.review import aprova

AGORA = datetime(2026, 12, 16, 10, 20, tzinfo=UTC)


class Queda(BaseException):
    """O motor caiu."""


@pytest.fixture
def engine(tmp_path: Path) -> Iterator[Engine]:
    migrate_database(tmp_path / "dados")
    eng = create_sqlite_engine(database_path(tmp_path / "dados"))
    yield eng
    eng.dispose()


def _arquivos(pasta: Path, quantidade: int) -> list[str]:
    caminhos = []
    for numero in range(quantidade):
        arquivo = pasta / f"v{numero}.mp4"
        arquivo.write_bytes(f"video {numero}".encode())
        caminhos.append(str(arquivo))
    return caminhos


def _sonda(_arquivo: Path) -> MediaInfo:
    return MediaInfo(duration_ms=1000, width=160, height=120, has_video=True)


def _handler(engine: Engine, fila: JobQueue, queda_em: str | None = None) -> Handler:
    def sonda(arquivo: Path) -> MediaInfo:
        if arquivo.name == queda_em:
            raise Queda
        return _sonda(arquivo)

    return depois_da_importacao(engine, fila, criar_handler_importar(engine, sonda=sonda))


def _retoma(engine: Engine, fila: JobQueue) -> None:
    fila.recover_interrupted()
    worker = Worker(fila, {"importar": _handler(engine, fila)}, kinds=("importar",))
    assert worker.process_next()


def _confere(engine: Engine, job_id: int, caminhos: list[str]) -> None:
    with Session(engine) as session:
        itens = session.scalars(select(Item).order_by(Item.id)).all()
        transcricoes = session.scalars(select(Job).where(Job.kind == "transcrever")).all()
        job = session.get(Job, job_id)
    assert sorted(item.source_path for item in itens) == caminhos
    ids = [item.id for item in itens]
    assert sorted(j.item_id for j in transcricoes if j.item_id is not None) == ids
    assert job is not None and job.state == JobState.CONCLUIDO
    assert job.result is not None
    assert job.result["imported"] == len(caminhos)
    assert sorted(job.result["item_ids"]) == ids


def test_r17_01_queda_no_meio_nao_deixa_orfaos_nem_duplica(engine: Engine, tmp_path: Path) -> None:
    fila = JobQueue(engine)
    caminhos = _arquivos(tmp_path, 3)
    job_id = fila.enqueue(None, "importar", {"paths": caminhos})

    with pytest.raises(Queda):
        Worker(fila, {"importar": _handler(engine, fila, queda_em="v2.mp4")}).process_next()
    _retoma(engine, fila)

    _confere(engine, job_id, caminhos)


@pytest.mark.parametrize("encadeado", [False, True], ids=["antes-de-encadear", "antes-de-concluir"])
def test_r17_01_queda_depois_do_handler_nao_duplica(
    engine: Engine, tmp_path: Path, encadeado: bool
) -> None:
    fila = JobQueue(engine)
    caminhos = _arquivos(tmp_path, 3)
    job_id = fila.enqueue(None, "importar", {"paths": caminhos})
    interno = _handler(engine, fila) if encadeado else criar_handler_importar(engine, sonda=_sonda)

    def cai_no_fim(ctx: JobContext) -> None:
        interno(ctx)
        raise Queda

    with pytest.raises(Queda):
        Worker(fila, {"importar": cai_no_fim}).process_next()
    _retoma(engine, fila)

    _confere(engine, job_id, caminhos)


def test_r17_01_arquivo_que_sumiu_antes_da_retomada_nao_fica_orfao(
    engine: Engine, tmp_path: Path
) -> None:
    fila = JobQueue(engine)
    pasta = tmp_path / "videos"
    pasta.mkdir()
    caminhos = _arquivos(pasta, 2)
    job_id = fila.enqueue(None, "importar", {"paths": [str(pasta)]})

    with pytest.raises(Queda):
        Worker(fila, {"importar": _handler(engine, fila, queda_em="v1.mp4")}).process_next()
    Path(caminhos[0]).unlink()
    _retoma(engine, fila)

    _confere(engine, job_id, caminhos)


def test_r17_01_reimportar_em_outro_job_cria_item_novo(engine: Engine, tmp_path: Path) -> None:
    fila = JobQueue(engine)
    caminhos = _arquivos(tmp_path, 1)
    worker = Worker(fila, {"importar": _handler(engine, fila)}, kinds=("importar",))

    for _ in range(2):
        fila.enqueue(None, "importar", {"paths": caminhos})
        assert worker.process_next()

    with Session(engine) as session:
        assert len(session.scalars(select(Item)).all()) == 2


def _conta(engine: Engine) -> None:
    settings_store.gravar(engine, {"review_mode": "automatico", "timezone": "America/Sao_Paulo"})
    with Session(engine) as session:
        session.add(
            Account(
                network="youtube",
                display_name="Canal",
                external_id="UC1",
                state="conectada",
                created_at=AGORA,
            )
        )
        session.commit()


def _item_transcrito(engine: Engine, file_hash: str = "mesmo") -> int:
    with Session(engine) as session:
        item = Item(source_path="/v/a.mp4", file_hash=file_hash, state="transcrito")
        session.add(item)
        session.flush()
        session.add(
            ItemMetadata(
                item_id=item.id,
                network="youtube",
                title="Título",
                description="Descrição",
                hashtags=[],
                tags=[],
            )
        )
        session.commit()
        return item.id


def _publicacoes(engine: Engine) -> list[Publication]:
    with Session(engine) as session:
        return list(session.scalars(select(Publication).order_by(Publication.id)))


def test_r17_01_rn11_automatico_nao_publica_o_mesmo_video_duas_vezes(engine: Engine) -> None:
    _conta(engine)
    primeiro, segundo = _item_transcrito(engine), _item_transcrito(engine)

    assert aplica_modo_automatico(engine, primeiro, AGORA) is True
    assert aplica_modo_automatico(engine, segundo, AGORA) is False

    assert [p.item_id for p in _publicacoes(engine)] == [primeiro]
    with Session(engine) as session:
        repetido = session.get(Item, segundo)
    assert repetido is not None and repetido.state == "transcrito"  # fica para a revisão


def test_r17_01_reimportado_pode_ser_publicado_pela_revisao(engine: Engine) -> None:
    _conta(engine)
    primeiro, segundo = _item_transcrito(engine), _item_transcrito(engine)
    aplica_modo_automatico(engine, primeiro, AGORA)
    horario = AGORA + timedelta(days=1)

    with Session(engine) as session:
        aprova(session, segundo, horario, agora=AGORA)
        agenda_na_revisao(session, segundo, horario, AGORA)

    assert [p.item_id for p in _publicacoes(engine)] == [primeiro, segundo]


def test_r17_01_publicacao_cancelada_nao_bloqueia_o_automatico(engine: Engine) -> None:
    _conta(engine)
    primeiro, segundo = _item_transcrito(engine), _item_transcrito(engine)
    aplica_modo_automatico(engine, primeiro, AGORA)
    with Session(engine) as session:
        session.scalars(select(Publication)).one().state = "cancelado"
        session.commit()

    assert aplica_modo_automatico(engine, segundo, AGORA) is True
