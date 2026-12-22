"""R11-8: o modo automático pula os picos já ocupados na mesma conta."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from youchannel_engine import settings_store
from youchannel_engine.db.migrate import migrate_database
from youchannel_engine.db.models import (
    Account,
    CrosspostRule,
    Item,
    ItemMetadata,
    Publication,
    Transcript,
)
from youchannel_engine.db.session import create_sqlite_engine, database_path
from youchannel_engine.pipeline.automatico import aplica_modo_automatico

# Segunda 2026-12-21 20:00 em São Paulo.
AGORA = datetime(2026, 12, 21, 23, 0, tzinfo=UTC)
# Domingo 2026-12-27 10:00 em São Paulo, único pico padrão do YouTube.
DOMINGO = datetime(2026, 12, 27, 13, 0, tzinfo=UTC)
SEMANA = timedelta(weeks=1)


@pytest.fixture
def engine(tmp_path: Path) -> Engine:
    migrate_database(tmp_path / "dados")
    criado = create_sqlite_engine(database_path(tmp_path / "dados"))
    settings_store.gravar(criado, {"review_mode": "automatico", "timezone": "America/Sao_Paulo"})
    return criado


def _conta(engine: Engine, rede: str = "youtube", externo: str = "UC1") -> int:
    with Session(engine) as session:
        conta = Account(
            network=rede,
            display_name="Canal",
            external_id=externo,
            state="conectada",
            created_at=AGORA,
        )
        session.add(conta)
        session.commit()
        return conta.id


def _item(engine: Engine, nome: str, redes: tuple[str, ...] = ("youtube",)) -> int:
    with Session(engine) as session:
        item = Item(
            source_path=f"/videos/{nome}.mp4",
            file_hash=nome,
            state="transcrito",
            created_at=AGORA,
        )
        session.add(item)
        session.flush()
        session.add(
            Transcript(item_id=item.id, language="pt", text="texto", segments=[], created_at=AGORA)
        )
        for rede in redes:
            session.add(
                ItemMetadata(
                    item_id=item.id,
                    network=rede,
                    title="Título",
                    description="Descrição",
                    hashtags=[],
                    tags=[],
                    adjusted=False,
                    created_at=AGORA,
                )
            )
        session.commit()
        return item.id


def _publicacao(engine: Engine, conta: int, estado: str, horario: datetime) -> None:
    item = _item(engine, f"antigo-{conta}-{estado}")
    with Session(engine) as session:
        metadados = session.scalars(select(ItemMetadata).where(ItemMetadata.item_id == item)).one()
        session.add(
            Publication(
                item_id=item,
                account_id=conta,
                metadata_id=metadados.id,
                network="youtube",
                scheduled_for=horario,
                state=estado,
                created_at=AGORA,
                updated_at=AGORA,
            )
        )
        session.commit()


def _horarios(engine: Engine, item: int) -> dict[str, datetime | None]:
    with Session(engine) as session:
        linhas = session.scalars(select(Publication).where(Publication.item_id == item)).all()
        return {linha.network: linha.scheduled_for for linha in linhas}


def test_r11_8_videos_do_modo_automatico_nao_caem_no_mesmo_horario(engine: Engine) -> None:
    _conta(engine)
    itens = [_item(engine, f"v{i}") for i in range(5)]

    for item in itens:
        assert aplica_modo_automatico(engine, item, AGORA) is True

    assert [_horarios(engine, i)["youtube"] for i in itens] == [
        DOMINGO + n * SEMANA for n in range(5)
    ]


def test_r11_8_videos_processados_ao_mesmo_tempo_nao_caem_no_mesmo_horario(
    engine: Engine,
) -> None:
    _conta(engine)
    itens = [_item(engine, f"v{i}") for i in range(5)]

    with ThreadPoolExecutor(max_workers=5) as executor:
        assert all(executor.map(lambda i: aplica_modo_automatico(engine, i, AGORA), itens))

    horarios = sorted(_horarios(engine, i)["youtube"] for i in itens)  # type: ignore[type-var]
    assert horarios == [DOMINGO + n * SEMANA for n in range(5)]


@pytest.mark.parametrize(
    "estado",
    ["agendado", "enfileirada", "publicando", "aguardando_quota", "atrasado", "publicado"],
)
def test_r11_8_publicacao_da_conta_ocupa_o_pico(engine: Engine, estado: str) -> None:
    # `publicado` com horário futuro é o envio antecipado do YouTube (publishAt).
    conta = _conta(engine)
    _publicacao(engine, conta, estado, DOMINGO)
    item = _item(engine, "novo")

    aplica_modo_automatico(engine, item, AGORA)

    assert _horarios(engine, item)["youtube"] == DOMINGO + SEMANA


def test_r11_8_cancelada_e_outra_conta_nao_ocupam_o_pico(engine: Engine) -> None:
    conta = _conta(engine)
    _publicacao(engine, conta, "cancelado", DOMINGO)
    with Session(engine) as session:
        outra = Account(
            network="youtube",
            display_name="Antigo",
            external_id="UC2",
            state="desconectada",
            created_at=AGORA,
        )
        session.add(outra)
        session.commit()
        outra_id = outra.id
    _publicacao(engine, outra_id, "agendado", DOMINGO)
    item = _item(engine, "novo")

    aplica_modo_automatico(engine, item, AGORA)

    assert _horarios(engine, item)["youtube"] == DOMINGO


def test_r11_8_crossposting_nao_repete_horario_em_nenhuma_conta(engine: Engine) -> None:
    redes = ("youtube", "instagram")
    _conta(engine)
    _conta(engine, "instagram", "ig1")
    with Session(engine) as session:
        session.add(CrosspostRule(name="duas", networks=list(redes), interval_minutes=60))
        session.commit()
    itens = [_item(engine, f"v{i}", redes) for i in range(3)]

    for item in itens:
        assert aplica_modo_automatico(engine, item, AGORA) is True

    for rede in redes:
        assert len({_horarios(engine, i)[rede] for i in itens}) == 3
