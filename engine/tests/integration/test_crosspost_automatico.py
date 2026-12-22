"""Cross-posting no modo automático: cada rede no seu horário da regra (RF-12, RN-10)."""

from __future__ import annotations

from datetime import UTC, datetime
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
from youchannel_engine.scheduler.peaks import Janela, gravar_janelas

AGORA = datetime(2026, 12, 16, 10, 20, tzinfo=UTC)
HORA_CHEIA = datetime(2026, 12, 16, 11, 0, tzinfo=UTC)


@pytest.fixture
def engine(tmp_path: Path) -> Engine:
    migrate_database(tmp_path / "dados")
    motor = create_sqlite_engine(database_path(tmp_path / "dados"))
    settings_store.gravar(motor, {"review_mode": "automatico", "timezone": "America/Sao_Paulo"})
    # Sem pico cadastrado em nenhuma rede, o horário base é a próxima hora cheia.
    for rede in ("youtube", "instagram", "tiktok"):
        gravar_janelas(motor, rede, [])
    return motor


def _contas_e_item(engine: Engine, redes: list[str], sem_metadados: tuple[str, ...] = ()) -> int:
    with Session(engine) as session:
        for rede in redes:
            session.add(
                Account(
                    network=rede,
                    display_name=f"Conta {rede}",
                    external_id=f"ext-{rede}",
                    state="conectada",
                    created_at=AGORA,
                )
            )
        item = Item(
            source_path="/videos/aula.mp4", file_hash="h", state="transcrito", created_at=AGORA
        )
        session.add(item)
        session.flush()
        session.add(
            Transcript(item_id=item.id, language="pt", text="texto", segments=[], created_at=AGORA)
        )
        for rede in redes:
            if rede in sem_metadados:
                continue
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


def _regra(engine: Engine, redes: list[str], intervalo: int) -> None:
    with Session(engine) as session:
        session.add(CrosspostRule(name="regra", networks=redes, interval_minutes=intervalo))
        session.commit()


def _horarios_por_rede(engine: Engine) -> dict[str, datetime]:
    with Session(engine) as session:
        publicacoes = session.scalars(select(Publication)).all()
        return {p.network: p.scheduled_for for p in publicacoes if p.scheduled_for is not None}


def test_rf12_regra_escalona_as_redes_no_intervalo(engine: Engine) -> None:
    redes = ["youtube", "instagram", "tiktok"]
    _regra(engine, redes, intervalo=120)
    item_id = _contas_e_item(engine, redes)

    assert aplica_modo_automatico(engine, item_id, AGORA) is True

    # YouTube na hora cheia, Instagram 2 h depois e TikTok 4 h depois (ordem da regra).
    assert _horarios_por_rede(engine) == {
        "youtube": HORA_CHEIA,
        "instagram": datetime(2026, 12, 16, 13, 0, tzinfo=UTC),
        "tiktok": datetime(2026, 12, 16, 15, 0, tzinfo=UTC),
    }


def test_rn10_intervalo_zero_publica_em_todas_ao_mesmo_tempo(engine: Engine) -> None:
    redes = ["youtube", "instagram"]
    _regra(engine, redes, intervalo=0)
    item_id = _contas_e_item(engine, redes)

    assert aplica_modo_automatico(engine, item_id, AGORA) is True

    assert set(_horarios_por_rede(engine).values()) == {HORA_CHEIA}


def test_rf12_rede_sem_metadados_nao_recebe_publicacao(engine: Engine) -> None:
    redes = ["youtube", "instagram", "tiktok"]
    _regra(engine, redes, intervalo=60)
    item_id = _contas_e_item(engine, redes, sem_metadados=("tiktok",))

    # R12-43: com uma rede da regra sem texto, nada é agendado e o item fica para revisão.
    assert aplica_modo_automatico(engine, item_id, AGORA) is False

    with Session(engine) as session:
        assert session.scalars(select(Publication)).all() == []
        assert session.scalars(select(Item.state).where(Item.id == item_id)).one() == "transcrito"


def test_rf11_fc1_t24_horario_base_e_a_media_dos_picos_das_redes(engine: Engine) -> None:
    redes = ["youtube", "instagram", "tiktok"]
    # Quarta-feira em São Paulo: YouTube às 9 h (12:00 UTC), Instagram às 13 h (16:00 UTC).
    # O TikTok não tem pico cadastrado e fica fora da média.
    gravar_janelas(engine, "youtube", [Janela(dia=2, inicio=9, fim=10)])
    gravar_janelas(engine, "instagram", [Janela(dia=2, inicio=13, fim=14)])
    _regra(engine, redes, intervalo=0)
    item_id = _contas_e_item(engine, redes)

    assert aplica_modo_automatico(engine, item_id, AGORA) is True

    assert set(_horarios_por_rede(engine).values()) == {datetime(2026, 12, 16, 14, 0, tzinfo=UTC)}


def test_r12_2c_media_dos_picos_so_cede_a_primeira_rede_quando_ocupada(engine: Engine) -> None:
    redes = ["youtube", "instagram"]
    # Quarta-feira em São Paulo: YouTube às 9 h (12:00 UTC), Instagram às 13 h (16:00 UTC).
    gravar_janelas(engine, "youtube", [Janela(dia=2, inicio=9, fim=10)])
    gravar_janelas(engine, "instagram", [Janela(dia=2, inicio=13, fim=14)])
    _regra(engine, redes, intervalo=0)
    primeiro = _contas_e_item(engine, redes)
    with Session(engine) as session:
        contas = session.scalars(select(Account)).all()
        outros = [
            Item(source_path=f"/videos/{n}.mp4", file_hash=n, state="transcrito", created_at=AGORA)
            for n in ("b", "c")
        ]
        session.add_all(outros)
        session.flush()
        for item in outros:
            session.add(
                Transcript(
                    item_id=item.id, language="pt", text="texto", segments=[], created_at=AGORA
                )
            )
            for conta in contas:
                session.add(
                    ItemMetadata(
                        item_id=item.id,
                        network=conta.network,
                        title="Título",
                        description="Descrição",
                        hashtags=[],
                        tags=[],
                        adjusted=False,
                        created_at=AGORA,
                    )
                )
        session.commit()
        ids = [primeiro, *(item.id for item in outros)]

    for item_id in ids:
        assert aplica_modo_automatico(engine, item_id, AGORA) is True

    with Session(engine) as session:
        bases = [
            set(
                session.scalars(
                    select(Publication.scheduled_for).where(Publication.item_id == item_id)
                )
            )
            for item_id in ids
        ]
    assert bases == [
        {datetime(2026, 12, 16, 14, 0, tzinfo=UTC)},  # média livre: segue a média
        {datetime(2026, 12, 23, 12, 0, tzinfo=UTC)},  # média ocupada: pico da primeira rede
        {datetime(2026, 12, 30, 12, 0, tzinfo=UTC)},  # o seguinte, nunca 23/12 às 14:00
    ]


def _outro_item(engine: Engine, nome: str) -> int:
    with Session(engine) as session:
        item = Item(
            source_path=f"/videos/{nome}.mp4", file_hash=nome, state="transcrito", created_at=AGORA
        )
        session.add(item)
        session.flush()
        session.add(
            Transcript(item_id=item.id, language="pt", text="texto", segments=[], created_at=AGORA)
        )
        for conta in session.scalars(select(Account)).all():
            session.add(
                ItemMetadata(
                    item_id=item.id,
                    network=conta.network,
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


def test_r12_10_pico_da_primeira_rede_parte_da_media_e_nunca_antes_dela(engine: Engine) -> None:
    redes = ["youtube", "instagram"]
    # Quarta em São Paulo: YouTube às 9 h e 14 h (12:00 e 17:00 UTC), Instagram às 13 h
    # (16:00 UTC). A média dos próximos picos é 14:00 UTC.
    gravar_janelas(
        engine, "youtube", [Janela(dia=2, inicio=9, fim=10), Janela(dia=2, inicio=14, fim=15)]
    )
    gravar_janelas(engine, "instagram", [Janela(dia=2, inicio=13, fim=14)])
    _regra(engine, redes, intervalo=0)
    ids = [_contas_e_item(engine, redes), _outro_item(engine, "b"), _outro_item(engine, "c")]

    for item_id in ids:
        assert aplica_modo_automatico(engine, item_id, AGORA) is True

    with Session(engine) as session:
        bases = [
            set(
                session.scalars(
                    select(Publication.scheduled_for).where(Publication.item_id == item_id)
                )
            )
            for item_id in ids
        ]
    assert bases == [
        {datetime(2026, 12, 16, 14, 0, tzinfo=UTC)},  # média livre
        {datetime(2026, 12, 16, 17, 0, tzinfo=UTC)},  # primeiro pico do YouTube após a média
        {datetime(2026, 12, 23, 12, 0, tzinfo=UTC)},  # o seguinte
    ]
