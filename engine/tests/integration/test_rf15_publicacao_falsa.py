"""Publicação com a janela fechada no modo de teste (RF-15, RN-07, RN-01), sem rede."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from youchannel_engine.core.config import Settings
from youchannel_engine.db.models import Account, Base, Derivative, Item, ItemMetadata, Publication
from youchannel_engine.db.session import create_sqlite_engine
from youchannel_engine.jobs.queue import JobQueue
from youchannel_engine.jobs.worker import JobContext
from youchannel_engine.main import handlers_do_pipeline
from youchannel_engine.publishers.base import PedidoPublicacao
from youchannel_engine.publishers.falso import PublicadorFalso, preparar_derivado_de_teste
from youchannel_engine.scheduler.dispatch import (
    AGENDADO,
    ENFILEIRADA,
    PUBLICADO,
    enfileira_vencidas,
)

AGORA = datetime(2026, 12, 16, 12, 0, tzinfo=UTC)


@pytest.fixture
def banco(tmp_path: Path) -> Iterator[Engine]:
    engine = create_sqlite_engine(tmp_path / "d.db")
    Base.metadata.create_all(engine)
    yield engine
    engine.dispose()


def _settings(tmp_path: Path) -> Settings:
    return Settings(
        data_dir=tmp_path,
        session_token="t" * 32,
        port=8765,
        fake_pipeline=True,
    )


def _publicacao_sem_derivado(engine: Engine, tmp_path: Path, horario: datetime) -> int:
    """Item com metadados do YouTube e conta conectada; publicação agendada sem derivado."""
    bruto = tmp_path / "bruto.mp4"
    bruto.write_bytes(b"video sintetico")
    with Session(engine) as session:
        item = Item(source_path=str(bruto), file_hash="c" * 64, state="pronto", warnings=[])
        session.add(item)
        session.flush()
        conta = Account(
            network="youtube",
            display_name="Canal de teste",
            external_id="ext-youtube",
            state="conectada",
            created_at=AGORA,
        )
        session.add(conta)
        session.flush()
        meta = ItemMetadata(
            item_id=item.id,
            network="youtube",
            title="Título",
            description="Descrição",
            hashtags=[],
            tags=[],
            adjusted=False,
            created_at=AGORA,
        )
        session.add(meta)
        session.flush()
        publicacao = Publication(
            item_id=item.id,
            account_id=conta.id,
            derivative_id=None,
            metadata_id=meta.id,
            network="youtube",
            scheduled_for=horario,
            state=AGENDADO,
            created_at=AGORA,
            updated_at=AGORA,
        )
        session.add(publicacao)
        session.commit()
        return publicacao.id


def test_rf15_publicador_falso_aceita_envio_sem_rede(tmp_path: Path) -> None:
    pedido = PedidoPublicacao(titulo="t", descricao="d", tags=(), privacidade="private")
    resultado = PublicadorFalso().upload("token", pedido, tmp_path / "aula.mp4")
    assert resultado.external_id == "falso-aula"


def test_rf15_derivado_de_teste_liga_publicacoes_sem_derivado(
    banco: Engine, tmp_path: Path
) -> None:
    pid = _publicacao_sem_derivado(banco, tmp_path, AGORA + timedelta(hours=1))
    item_id = _item_da_publicacao(banco, pid)

    preparar_derivado_de_teste(banco, item_id)

    with Session(banco) as session:
        publicacao = session.get(Publication, pid)
        assert publicacao is not None and publicacao.derivative_id is not None
        derivado = session.get(Derivative, publicacao.derivative_id)
        assert derivado is not None and derivado.path == str(tmp_path / "bruto.mp4")


def test_rf15_publicacao_com_janela_fechada_chega_a_publicado(
    banco: Engine, tmp_path: Path
) -> None:
    # YouTube tem agendamento nativo (só com visibilidade `public`, FC2-T12): o job entra na
    # fila até 24 h antes do horário.
    from youchannel_engine import settings_store

    settings_store.gravar(banco, {"youtube_visibility": "public"})
    agora = datetime.now(UTC)  # o handler lê o relógio real (RN-07 no nativo, FC3-T11)
    pid = _publicacao_sem_derivado(banco, tmp_path, agora + timedelta(hours=1))
    item_id = _item_da_publicacao(banco, pid)
    preparar_derivado_de_teste(banco, item_id)
    fila = JobQueue(banco)
    tipos = handlers_do_pipeline(_settings(tmp_path), banco, fila)

    enfileiradas = enfileira_vencidas(banco, fila, agora)
    assert enfileiradas == [pid]
    with Session(banco) as session:
        assert session.get(Publication, pid).state == ENFILEIRADA  # type: ignore[union-attr]

    ctx = JobContext(
        job_id=1,
        item_id=item_id,
        kind="publicar",
        attempts=1,
        payload={"publication_id": pid, "atraso_s": 0},
        _queue=fila,
    )
    tipos["publicar"](ctx)

    with Session(banco) as session:
        publicacao = session.get(Publication, pid)
        assert publicacao is not None
        assert publicacao.state == PUBLICADO
        assert publicacao.external_id == "falso-bruto"


def _item_da_publicacao(engine: Engine, pid: int) -> int:
    with Session(engine) as session:
        publicacao = session.scalars(select(Publication).where(Publication.id == pid)).one()
        return publicacao.item_id
