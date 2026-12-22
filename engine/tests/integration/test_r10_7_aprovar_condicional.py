"""R10-7: aprovar e descartar só valem no estado lido; a corrida não duplica publicações."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from fastapi import HTTPException
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from youchannel_engine import review
from youchannel_engine.api.v1 import revisao
from youchannel_engine.api.v1.schemas import AprovarRequest
from youchannel_engine.db.migrate import migrate_database
from youchannel_engine.db.models import Account, Item, ItemMetadata, Publication
from youchannel_engine.db.session import create_sqlite_engine, database_path
from youchannel_engine.pipeline import automatico

T0 = datetime(2026, 12, 15, 12, 0, tzinfo=UTC)


@pytest.fixture
def engine(tmp_path: Path) -> Iterator[Engine]:
    migrate_database(tmp_path)
    banco = create_sqlite_engine(database_path(tmp_path))
    yield banco
    banco.dispose()


def _semeia(engine: Engine, estado: str = "transcrito") -> int:
    with Session(engine) as session:
        item = Item(source_path="a.mp4", file_hash="abc", state=estado, created_at=T0)
        conta = Account(network="youtube", display_name="c", external_id="id", state="conectada")
        session.add_all([item, conta])
        session.flush()
        session.add(
            ItemMetadata(
                item_id=item.id,
                network="youtube",
                title="t",
                description="d",
                hashtags=[],
                tags=[],
                adjusted=False,
                created_at=T0,
            )
        )
        session.commit()
        return item.id


def _corpo() -> AprovarRequest:
    return AprovarRequest(scheduled_for=datetime.now(UTC) + timedelta(hours=1))


def _publicacoes(engine: Engine) -> list[str]:
    with Session(engine) as session:
        return [p.state for p in session.scalars(select(Publication)).all()]


def _estado(engine: Engine, item_id: int) -> str:
    with Session(engine) as session:
        item = session.get(Item, item_id)
        assert item is not None
        return item.state


def test_r10_7_segunda_aprovacao_concorrente_da_409_sem_duplicar(engine: Engine) -> None:
    item_id = _semeia(engine)
    with Session(engine) as atrasada:
        lido = atrasada.get(Item, item_id)  # leu 'transcrito' antes da outra gravar
        assert lido is not None
        with Session(engine) as primeira:
            revisao.aprovar(item_id, _corpo(), primeira)
        with pytest.raises(HTTPException) as erro:
            revisao.aprovar(item_id, _corpo(), atrasada)

    assert erro.value.status_code == 409
    assert _publicacoes(engine) == ["agendado"]


def test_r10_7_descarte_atrasado_nao_sobrescreve_aprovacao(engine: Engine) -> None:
    item_id = _semeia(engine)
    with Session(engine) as atrasada:
        lido = atrasada.get(Item, item_id)
        assert lido is not None
        with Session(engine) as primeira:
            revisao.aprovar(item_id, _corpo(), primeira)
        with pytest.raises(review.AcaoInvalidaError):
            review.descarta(atrasada, item_id)

    assert _estado(engine, item_id) == "aprovado"
    assert _publicacoes(engine) == ["agendado"]


def test_r10_7_aprovacao_atrasada_nao_sobrescreve_descarte(engine: Engine) -> None:
    item_id = _semeia(engine)
    with Session(engine) as atrasada:
        lido = atrasada.get(Item, item_id)
        assert lido is not None
        with Session(engine) as primeira:
            review.descarta(primeira, item_id)
        with pytest.raises(HTTPException) as erro:
            revisao.aprovar(item_id, _corpo(), atrasada)

    assert erro.value.status_code == 409
    assert _estado(engine, item_id) == "descartado"
    assert _publicacoes(engine) == []


def test_r10_7_redes_faltantes_nao_agenda_item_descartado_no_meio(engine: Engine) -> None:
    item_id = _semeia(engine, "aprovado")
    with Session(engine) as atrasada:
        lido = atrasada.get(Item, item_id)
        assert lido is not None
        with Session(engine) as primeira:
            review.descarta(primeira, item_id)
        with pytest.raises(review.AcaoInvalidaError):
            automatico.agenda_redes_faltantes(
                atrasada, item_id, datetime.now(UTC) + timedelta(hours=1), datetime.now(UTC)
            )

    assert _publicacoes(engine) == []


def test_r10_7_descarte_desfeito_se_surge_publicacao_no_meio(
    engine: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    item_id = _semeia(engine, "aprovado")

    def agenda(publicacao_de: int) -> None:
        with Session(engine) as outra:
            automatico.agenda_redes_faltantes(
                outra, publicacao_de, datetime.now(UTC) + timedelta(hours=1), datetime.now(UTC)
            )

    original = Session.scalars
    feito = False

    def scalars_e_perde_a_corrida(session: Session, *args: Any, **kwargs: Any) -> Any:
        nonlocal feito
        resultado = original(session, *args, **kwargs)
        if not feito and "FROM publications" in str(args[0]):
            feito = True
            linhas = resultado.all()
            agenda(item_id)
            return type("Lidas", (), {"all": lambda self: linhas})()
        return resultado

    with Session(engine) as session:
        monkeypatch.setattr(Session, "scalars", scalars_e_perde_a_corrida)
        with pytest.raises(review.AcaoInvalidaError):
            review.descarta(session, item_id)
        monkeypatch.undo()

    assert _estado(engine, item_id) == "aprovado"
    assert _publicacoes(engine) == ["agendado"]
