"""Limpeza após a confirmação em todas as redes e o bruto preservado por padrão (RF-21, RN-05)."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path

import pytest
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from youchannel_engine.db.models import (
    Account,
    Base,
    Derivative,
    Item,
    Publication,
    Setting,
)
from youchannel_engine.db.session import create_sqlite_engine
from youchannel_engine.jobs.cleanup import (
    ITEM_CONCLUIDO,
    SETTING_RAW_TO_TRASH,
    limpar_se_concluido,
)

AGORA = datetime(2026, 12, 16, 12, 0, tzinfo=UTC)


@pytest.fixture
def engine(tmp_path: Path) -> Iterator[Engine]:
    motor = create_sqlite_engine(tmp_path / "banco.db")
    Base.metadata.create_all(motor)
    yield motor
    motor.dispose()


@pytest.fixture
def item_com_derivado(engine: Engine, tmp_path: Path) -> tuple[int, Path, Path]:
    """Item com o bruto e um derivado (corte) em disco, e uma conta por rede."""
    bruto = tmp_path / "bruto.mp4"
    bruto.write_bytes(b"bruto")
    derivado = tmp_path / "corte.mp4"
    derivado.write_bytes(b"corte")
    with Session(engine) as session:
        item = Item(source_path=str(bruto), file_hash="abc", state="agendado", created_at=AGORA)
        session.add(item)
        session.flush()
        session.add(Derivative(item_id=item.id, kind="corte", path=str(derivado)))
        for rede in ("youtube", "tiktok"):
            session.add(
                Account(
                    network=rede,
                    display_name=f"Conta {rede}",
                    external_id=f"ext-{rede}",
                    state="conectada",
                    created_at=AGORA,
                )
            )
        session.commit()
        item_id = item.id
    return item_id, bruto, derivado


def _publica(engine: Engine, item_id: int, rede: str, estado: str) -> None:
    with Session(engine) as session:
        conta_id = session.query(Account.id).filter(Account.network == rede).scalar()
        session.add(
            Publication(
                item_id=item_id,
                account_id=conta_id,
                network=rede,
                state=estado,
                scheduled_for=AGORA,
                created_at=AGORA,
                updated_at=AGORA,
            )
        )
        session.commit()


def _estado_do_item(engine: Engine, item_id: int) -> str:
    with Session(engine) as session:
        item = session.get(Item, item_id)
        assert item is not None
        return item.state


def test_rf21_so_apos_todas_as_redes(
    engine: Engine, item_com_derivado: tuple[int, Path, Path]
) -> None:
    item_id, bruto, derivado = item_com_derivado
    _publica(engine, item_id, "youtube", "publicado")
    _publica(engine, item_id, "tiktok", "agendado")
    lixeira: list[Path] = []

    limpou = limpar_se_concluido(engine, item_id, lixeira=lixeira.append)

    # Só o YouTube confirmou: nada é apagado.
    assert limpou is False
    assert derivado.exists()
    assert _estado_do_item(engine, item_id) == "agendado"

    with Session(engine) as session:
        tiktok = session.query(Publication).filter(Publication.network == "tiktok").one()
        tiktok.state = "publicado"
        session.commit()

    limpou = limpar_se_concluido(engine, item_id, lixeira=lixeira.append)

    # As duas redes confirmaram: o derivado sai, o bruto continua, o item fica concluído.
    assert limpou is True
    assert not derivado.exists()
    assert bruto.exists()
    assert _estado_do_item(engine, item_id) == ITEM_CONCLUIDO
    assert lixeira == []


def test_rn05_bruto_preservado_por_padrao(
    engine: Engine, item_com_derivado: tuple[int, Path, Path]
) -> None:
    item_id, bruto, _derivado = item_com_derivado
    _publica(engine, item_id, "youtube", "publicado")
    lixeira: list[Path] = []

    limpar_se_concluido(engine, item_id, lixeira=lixeira.append)

    # Padrão: opção de bruto desligada, então o bruto não vai à Lixeira nem é apagado.
    assert bruto.exists()
    assert lixeira == []


def test_rn05_bruto_vai_para_lixeira_so_com_opcao_ligada(
    engine: Engine, item_com_derivado: tuple[int, Path, Path]
) -> None:
    item_id, bruto, _derivado = item_com_derivado
    _publica(engine, item_id, "youtube", "publicado")
    with Session(engine) as session:
        session.add(Setting(key=SETTING_RAW_TO_TRASH, value="1"))
        session.commit()
    lixeira: list[Path] = []

    limpar_se_concluido(engine, item_id, lixeira=lixeira.append)

    # Com a opção ligada, o bruto é enviado à Lixeira (o app nunca apaga em definitivo).
    assert lixeira == [bruto]
    assert _estado_do_item(engine, item_id) == ITEM_CONCLUIDO


def test_rn05_bruto_nunca_apagado_como_derivado(engine: Engine, tmp_path: Path) -> None:
    """No modo de teste o derivado é o próprio bruto: a limpeza não pode apagá-lo."""
    bruto = tmp_path / "bruto.mp4"
    bruto.write_bytes(b"bruto")
    with Session(engine) as session:
        item = Item(source_path=str(bruto), file_hash="abc", state="agendado", created_at=AGORA)
        session.add(item)
        session.flush()
        session.add(Derivative(item_id=item.id, kind="teste", path=str(bruto)))
        session.add(
            Account(
                network="youtube",
                display_name="Conta",
                external_id="x",
                state="c",
                created_at=AGORA,
            )
        )
        session.commit()
        item_id = item.id
    _publica(engine, item_id, "youtube", "publicado")

    limpar_se_concluido(engine, item_id, lixeira=lambda _caminho: None)

    assert bruto.exists()
