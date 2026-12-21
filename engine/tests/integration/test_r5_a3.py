"""R5-A3: limpeza só com todas as redes agendadas, limpeza parcial e trava do agendamento."""

from __future__ import annotations

import threading
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from sqlalchemy import Engine, func, select
from sqlalchemy.orm import Session

from youchannel_engine.db.migrate import migrate_database
from youchannel_engine.db.models import (
    Account,
    CrosspostRule,
    Derivative,
    Item,
    ItemMetadata,
    Publication,
    Setting,
)
from youchannel_engine.db.session import create_sqlite_engine, database_path
from youchannel_engine.jobs.cleanup import SETTING_RAW_TO_TRASH, limpar_se_concluido
from youchannel_engine.pipeline import automatico

T0 = datetime(2026, 12, 15, 12, 0, tzinfo=UTC)


@pytest.fixture
def engine(tmp_path: Path) -> Iterator[Engine]:
    migrate_database(tmp_path / "dados")
    motor = create_sqlite_engine(database_path(tmp_path / "dados"))
    yield motor
    motor.dispose()


def _cenario(engine: Engine, tmp_path: Path) -> tuple[int, Path, Path]:
    """Item aprovado, regra youtube+instagram, contas e metadados nas duas redes."""
    bruto = tmp_path / "bruto.mp4"
    bruto.write_bytes(b"b")
    d1 = tmp_path / "d1.mp4"
    d1.write_bytes(b"1")
    d2 = tmp_path / "d2.mp4"
    d2.write_bytes(b"2")
    with Session(engine) as s:
        s.add(CrosspostRule(name="r", networks=["youtube", "instagram"], interval_minutes=0))
        item = Item(source_path=str(bruto), file_hash="h", state="aprovado", created_at=T0)
        s.add(item)
        s.flush()
        s.add(Derivative(item_id=item.id, kind="corte", path=str(d1)))
        s.add(Derivative(item_id=item.id, kind="corte2", path=str(d2)))
        for rede in ("youtube", "instagram"):
            s.add(
                Account(
                    network=rede,
                    display_name=rede,
                    external_id=rede,
                    state="conectada",
                    created_at=T0,
                )
            )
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
        s.commit()
        return item.id, d1, d2


def _publica_youtube(engine: Engine, item_id: int, estado: str) -> None:
    with Session(engine) as s:
        conta = s.scalars(select(Account).where(Account.network == "youtube")).one()
        meta = s.scalars(
            select(ItemMetadata).where(
                ItemMetadata.item_id == item_id, ItemMetadata.network == "youtube"
            )
        ).one()
        s.add(
            Publication(
                item_id=item_id,
                account_id=conta.id,
                metadata_id=meta.id,
                network="youtube",
                state=estado,
                scheduled_for=T0,
                created_at=T0,
                updated_at=T0,
            )
        )
        s.commit()


def test_r5_a3_limpeza_nao_fecha_item_enquanto_falta_rede(engine: Engine, tmp_path: Path) -> None:
    item_id, d1, d2 = _cenario(engine, tmp_path)
    _publica_youtube(engine, item_id, "publicado")

    assert limpar_se_concluido(engine, item_id, lixeira=lambda _p: None) is False

    assert d1.exists() and d2.exists()
    with Session(engine) as s:
        item = s.get(Item, item_id)
        assert item is not None and item.state == "aprovado"


def test_r5_a3_limpeza_parcial_confirma_o_que_ja_foi_removido(
    engine: Engine, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    item_id, d1, d2 = _cenario(engine, tmp_path)
    with Session(engine) as s:
        s.add(Setting(key=SETTING_RAW_TO_TRASH, value="1"))
        s.commit()
    with Session(engine) as s:
        # Sem rede faltando: tira a regra para só o YouTube valer.
        for regra in s.scalars(select(CrosspostRule)).all():
            regra.networks = ["youtube"]
        s.commit()
    _publica_youtube(engine, item_id, "publicado")
    original = Path.unlink

    def unlink(self: Path, missing_ok: bool = False) -> None:
        if self == d1:
            raise PermissionError("arquivo aberto")
        original(self, missing_ok=missing_ok)

    def lixeira(_p: Path) -> None:
        raise OSError("sem Lixeira")

    monkeypatch.setattr(Path, "unlink", unlink)

    assert limpar_se_concluido(engine, item_id, lixeira=lixeira) is True

    assert d1.exists() and not d2.exists()
    with Session(engine) as s:
        caminhos = [d.path for d in s.scalars(select(Derivative)).all()]
        assert caminhos == [str(d1)]
        item = s.get(Item, item_id)
        assert item is not None and item.state == "concluido"


def test_r5_a3_agendar_faltantes_simultaneo_nao_duplica(
    engine: Engine, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    item_id, _d1, _d2 = _cenario(engine, tmp_path)
    _publica_youtube(engine, item_id, "agendado")
    barreira = threading.Barrier(2, timeout=1.5)
    original = automatico.redes_a_agendar

    def com_barreira(session: Session, item: int) -> list[str]:
        resultado = original(session, item)
        try:
            barreira.wait()
        except threading.BrokenBarrierError:
            pass
        return resultado

    monkeypatch.setattr(automatico, "redes_a_agendar", com_barreira)
    horario = datetime.now(UTC) + timedelta(hours=2)

    def agenda() -> None:
        with Session(engine) as s:
            automatico.agenda_redes_faltantes(s, item_id, horario, datetime.now(UTC))

    threads = [threading.Thread(target=agenda) for _ in range(2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    with Session(engine) as s:
        total = s.scalar(
            select(func.count()).select_from(Publication).where(Publication.network == "instagram")
        )
        assert total == 1
