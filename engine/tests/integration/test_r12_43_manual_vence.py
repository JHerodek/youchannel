"""R12-43: texto escrito à mão vence o LLM, e só se aprova com texto em todas as redes da regra."""

from __future__ import annotations

import json
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from youchannel_engine import main, review, settings_store
from youchannel_engine.core.config import Settings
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
from youchannel_engine.jobs.queue import JobQueue
from youchannel_engine.jobs.worker import Worker
from youchannel_engine.pipeline.automatico import agenda_na_revisao, aplica_modo_automatico
from youchannel_engine.pipeline.metadata.types import NetworkMetadata

AGORA = datetime.now(UTC)
HORARIO = AGORA + timedelta(days=3)
REDES = ["youtube", "instagram"]


class LLM:
    """`antes` simula o que o usuário faz enquanto a chamada ao LLM está em andamento."""

    def __init__(self) -> None:
        self.antes: Any = None

    def complete(self, system: str, user: str) -> str:
        if self.antes is not None:
            antes, self.antes = self.antes, None
            antes()
        return json.dumps(
            {
                "title": "Do LLM",
                "description": "Descrição do LLM",
                "hashtags": ["#llm"],
                "tags": ["llm"],
            }
        )


@pytest.fixture
def engine(tmp_path: Path) -> Iterator[Engine]:
    migrate_database(tmp_path / "dados")
    banco = create_sqlite_engine(database_path(tmp_path / "dados"))
    settings_store.gravar(banco, {"review_mode": "revisao", "timezone": "America/Sao_Paulo"})
    with Session(banco) as session:
        for rede in REDES:
            session.add(
                Account(
                    network=rede,
                    display_name=rede,
                    external_id=rede,
                    state="conectada",
                    created_at=AGORA,
                )
            )
        session.add(CrosspostRule(name="duas", networks=REDES, interval_minutes=0))
        item = Item(source_path="/v/a.mp4", file_hash="h", state="transcrito", created_at=AGORA)
        session.add(item)
        session.flush()
        session.add(
            Transcript(item_id=item.id, language="pt", text="texto", segments=[], created_at=AGORA)
        )
        session.commit()
    yield banco
    banco.dispose()


@pytest.fixture
def llm(monkeypatch: pytest.MonkeyPatch) -> LLM:
    falso = LLM()
    monkeypatch.setattr(main, "_cliente_do_llm", lambda _engine, _segredos: lambda: falso)
    return falso


def _item_id(engine: Engine) -> int:
    with Session(engine) as session:
        return session.scalars(select(Item.id)).one()


def _escreve(engine: Engine, rede: str) -> None:
    novo = NetworkMetadata(
        title=f"Manual {rede}", description="Minha", hashtags=["#eu"], tags=["eu"]
    )
    with Session(engine) as session:
        review.edita_metadados(session, _item_id(engine), rede, novo)


def _roda_o_job(tmp_path: Path, engine: Engine) -> None:
    fila = JobQueue(engine)
    settings = Settings(port=8765, session_token="t", data_dir=tmp_path / "dados")
    handler = main.handlers_do_pipeline(settings, engine, fila)["metadados"]
    fila.enqueue(_item_id(engine), "metadados", {"networks": REDES})
    assert Worker(fila, {"metadados": handler}, kinds=["metadados"]).process_next()


def _titulos(engine: Engine) -> dict[str, str]:
    with Session(engine) as session:
        return {m.network: m.title for m in session.scalars(select(ItemMetadata))}


def _publicacoes(engine: Engine) -> list[tuple[str, str]]:
    with Session(engine) as session:
        return sorted((p.network, p.state) for p in session.scalars(select(Publication)))


@pytest.mark.parametrize("modo", ["revisao", "automatico"])
def test_r12_43_llm_que_termina_depois_nao_sobrescreve_o_texto_manual(
    tmp_path: Path, engine: Engine, llm: LLM, modo: str
) -> None:
    settings_store.gravar(engine, {"review_mode": modo})
    llm.antes = lambda: _escreve(engine, "youtube")

    _roda_o_job(tmp_path, engine)

    assert _titulos(engine) == {"youtube": "Manual youtube", "instagram": "Do LLM"}


def test_r12_43_edicao_do_texto_gerado_tambem_vence_uma_nova_geracao(
    tmp_path: Path, engine: Engine, llm: LLM
) -> None:
    _roda_o_job(tmp_path, engine)
    _escreve(engine, "youtube")

    _roda_o_job(tmp_path, engine)

    assert _titulos(engine) == {"youtube": "Manual youtube", "instagram": "Do LLM"}


def test_r12_43_llm_sem_nada_a_trocar_nao_desfaz_a_aprovacao(
    tmp_path: Path, engine: Engine, llm: LLM
) -> None:

    def escreve_e_aprova() -> None:
        for rede in REDES:
            _escreve(engine, rede)
        with Session(engine) as session:
            review.aprova(session, _item_id(engine), HORARIO)
            agenda_na_revisao(session, _item_id(engine), HORARIO, AGORA)

    llm.antes = escreve_e_aprova

    _roda_o_job(tmp_path, engine)

    with Session(engine) as session:
        assert session.scalars(select(Item.state)).one() == "aprovado"
    assert _publicacoes(engine) == [("instagram", "agendado"), ("youtube", "agendado")]
    assert set(_titulos(engine).values()) == {"Manual youtube", "Manual instagram"}


def test_r12_43_aprovar_com_rede_sem_texto_e_recusado_e_nada_e_agendado(
    tmp_path: Path, engine: Engine
) -> None:
    _escreve(engine, "youtube")
    token = "t" * 32
    settings = Settings(port=8765, session_token=token, data_dir=tmp_path / "dados")
    app = main.create_app(settings)
    client = TestClient(app, headers={"Authorization": f"Bearer {token}"})

    resposta = client.post(
        f"/api/v1/videos/{_item_id(engine)}/aprovar",
        json={"scheduled_for": HORARIO.isoformat()},
    )
    app.state.engine.dispose()

    assert resposta.status_code == 409, resposta.text
    assert "instagram" in resposta.json()["detail"]
    assert "youtube" not in resposta.json()["detail"]
    assert _publicacoes(engine) == []
    with Session(engine) as session:
        assert session.scalars(select(Item.state)).one() == "transcrito"


def test_r12_43_modo_automatico_nao_agenda_parte_da_regra(engine: Engine) -> None:
    _escreve(engine, "youtube")
    settings_store.gravar(engine, {"review_mode": "automatico"})

    assert aplica_modo_automatico(engine, _item_id(engine), AGORA) is False

    assert _publicacoes(engine) == []
