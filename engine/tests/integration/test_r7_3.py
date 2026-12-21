"""R7-3: cancelar uma rede não pode travar a limpeza nem o `concluido` (RF-21)."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path

import pytest
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from youchannel_engine.db.migrate import migrate_database
from youchannel_engine.db.models import (
    Account,
    CrosspostRule,
    Derivative,
    Item,
    ItemMetadata,
    Publication,
)
from youchannel_engine.db.session import create_sqlite_engine, database_path
from youchannel_engine.jobs.cleanup import limpar_se_concluido
from youchannel_engine.pipeline.automatico import redes_a_agendar

T0 = datetime(2026, 12, 15, 12, 0, tzinfo=UTC)


@pytest.fixture
def engine(tmp_path: Path) -> Iterator[Engine]:
    migrate_database(tmp_path / "dados")
    motor = create_sqlite_engine(database_path(tmp_path / "dados"))
    yield motor
    motor.dispose()


@pytest.mark.parametrize(
    ("regra", "redes_das_contas"),
    [
        (["youtube", "instagram"], ["youtube", "instagram"]),
        (None, ["youtube", "youtube"]),
    ],
    ids=["instagram_cancelado", "segunda_conta_youtube_cancelada"],
)
def test_r7_3_publicacao_cancelada_nao_bloqueia_a_limpeza(
    engine: Engine, tmp_path: Path, regra: list[str] | None, redes_das_contas: list[str]
) -> None:
    derivado = tmp_path / "corte.mp4"
    derivado.write_bytes(b"1")
    with Session(engine) as s:
        if regra is not None:
            s.add(CrosspostRule(name="r", networks=regra, interval_minutes=0))
        item = Item(
            source_path=str(tmp_path / "bruto.mp4"), file_hash="h", state="aprovado", created_at=T0
        )
        s.add(item)
        s.flush()
        s.add(Derivative(item_id=item.id, kind="corte", path=str(derivado)))
        for rede in set(redes_das_contas):
            s.add(
                ItemMetadata(
                    item_id=item.id,
                    network=rede,
                    title="t",
                    description="d",
                    hashtags=[],
                    tags=[],
                    adjusted=False,
                    created_at=T0,
                )
            )
        for i, (rede, estado) in enumerate(
            zip(redes_das_contas, ["publicado", "cancelado"], strict=True)
        ):
            conta = Account(
                network=rede,
                display_name=rede,
                external_id=f"ext-{i}",
                state="conectada",
                created_at=T0,
            )
            s.add(conta)
            s.flush()
            s.add(
                Publication(
                    item_id=item.id,
                    account_id=conta.id,
                    network=rede,
                    state=estado,
                    scheduled_for=T0,
                    created_at=T0,
                    updated_at=T0,
                )
            )
        s.commit()
        item_id = item.id

    assert limpar_se_concluido(engine, item_id, lixeira=lambda _p: None) is True

    assert not derivado.exists()
    with Session(engine) as s:
        concluido = s.get(Item, item_id)
        assert concluido is not None and concluido.state == "concluido"
        # "Agendar nas redes que faltam" continua oferecendo a cancelada.
        assert redes_a_agendar(s, item_id) == [redes_das_contas[1]]
