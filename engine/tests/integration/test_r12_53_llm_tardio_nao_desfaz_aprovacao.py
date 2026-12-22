"""R12-53: o LLM que termina depois da aprovação só a desfaz se mudar um texto agendado."""

from __future__ import annotations

import json
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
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
from youchannel_engine.jobs.queue import PAYLOAD_REPETIDO, JobQueue
from youchannel_engine.jobs.worker import Worker
from youchannel_engine.pipeline.automatico import agenda_na_revisao
from youchannel_engine.pipeline.metadata.types import NetworkMetadata

AGORA = datetime.now(UTC)
HORARIO = AGORA + timedelta(days=3)


class LLM:
    """`antes` simula o que o usuário faz enquanto a chamada ao LLM está em andamento."""

    def __init__(self) -> None:
        self.antes: Any = None
        self.titulo = "Do LLM"

    def complete(self, system: str, user: str) -> str:
        if self.antes is not None:
            antes, self.antes = self.antes, None
            antes()
        return json.dumps(
            {"title": self.titulo, "description": "Descrição", "hashtags": ["#llm"], "tags": ["l"]}
        )


@pytest.fixture
def engine(tmp_path: Path) -> Iterator[Engine]:
    migrate_database(tmp_path / "dados")
    banco = create_sqlite_engine(database_path(tmp_path / "dados"))
    settings_store.gravar(banco, {"review_mode": "revisao", "timezone": "America/Sao_Paulo"})
    with Session(banco) as session:
        for rede in main.REDES_DOS_METADADOS:
            session.add(
                Account(
                    network=rede,
                    display_name=rede,
                    external_id=rede,
                    state="conectada",
                    created_at=AGORA,
                )
            )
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


def _regra(engine: Engine, redes: list[str]) -> None:
    with Session(engine) as session:
        session.add(CrosspostRule(name="r", networks=redes, interval_minutes=0))
        session.commit()


def _item_id(engine: Engine) -> int:
    with Session(engine) as session:
        return session.scalars(select(Item.id)).one()


def _escreve(engine: Engine, rede: str) -> None:
    novo = NetworkMetadata(
        title=f"Manual {rede}", description="Minha", hashtags=["#eu"], tags=["eu"]
    )
    with Session(engine) as session:
        review.edita_metadados(session, _item_id(engine), rede, novo)


def _aprova(engine: Engine) -> None:
    with Session(engine) as session:
        review.aprova(session, _item_id(engine), HORARIO)
        agenda_na_revisao(session, _item_id(engine), HORARIO, AGORA)


def _roda_o_job(tmp_path: Path, engine: Engine, *, repetido: bool = False) -> None:
    """Job como o de produção: gera os textos das três redes. `repetido` é o "Repetir"."""
    fila = JobQueue(engine)
    settings = Settings(port=8765, session_token="t", data_dir=tmp_path / "dados")
    handler = main.handlers_do_pipeline(settings, engine, fila)["metadados"]
    payload = {"networks": main.REDES_DOS_METADADOS, PAYLOAD_REPETIDO: repetido}
    fila.enqueue(_item_id(engine), "metadados", payload)
    assert Worker(fila, {"metadados": handler}, kinds=["metadados"]).process_next()


def _estado(engine: Engine) -> str:
    with Session(engine) as session:
        return session.scalars(select(Item.state)).one()


def _publicacoes(engine: Engine) -> list[tuple[str, str]]:
    with Session(engine) as session:
        return sorted((p.network, p.state) for p in session.scalars(select(Publication)))


def _titulos(engine: Engine) -> dict[str, str]:
    with Session(engine) as session:
        return {m.network: m.title for m in session.scalars(select(ItemMetadata))}


@pytest.mark.parametrize(
    "regra",
    [None, ["youtube", "instagram"], ["youtube", "instagram", "tiktok"]],
    ids=["regra_padrao", "duas_redes", "tres_redes"],
)
def test_r12_53_aprovado_durante_o_llm_com_texto_manual_continua_agendado(
    tmp_path: Path, engine: Engine, llm: LLM, regra: list[str] | None
) -> None:
    if regra:
        _regra(engine, regra)
    redes = regra or ["youtube"]

    def escreve_e_aprova() -> None:
        for rede in redes:
            _escreve(engine, rede)
        _aprova(engine)

    llm.antes = escreve_e_aprova

    _roda_o_job(tmp_path, engine)

    assert _estado(engine) == "aprovado"
    assert _publicacoes(engine) == sorted((rede, "agendado") for rede in redes)
    fora = {rede: "Do LLM" for rede in main.REDES_DOS_METADADOS if rede not in redes}
    assert _titulos(engine) == {**{rede: f"Manual {rede}" for rede in redes}, **fora}


def test_r12_53_rede_da_regra_sem_publicacao_nao_desfaz_e_mantem_o_texto_aprovado(
    tmp_path: Path, engine: Engine, llm: LLM
) -> None:
    _regra(engine, ["youtube", "instagram"])
    with Session(engine) as session:
        conta = session.scalars(select(Account).where(Account.network == "instagram")).one()
        conta.state = "desconectada"
        session.commit()
    _roda_o_job(tmp_path, engine)
    _escreve(engine, "youtube")
    _aprova(engine)
    llm.titulo = "Outro"

    _roda_o_job(tmp_path, engine, repetido=True)

    assert _estado(engine) == "aprovado"
    assert _publicacoes(engine) == [("youtube", "agendado")]
    # O texto aprovado não muda sem nova aprovação (RN-03); o de fora da regra muda.
    assert _titulos(engine) == {
        "youtube": "Manual youtube",
        "instagram": "Do LLM",
        "tiktok": "Outro",
    }


def test_r12_53_texto_igual_ao_aprovado_nao_desfaz(
    tmp_path: Path, engine: Engine, llm: LLM
) -> None:
    _roda_o_job(tmp_path, engine)
    _aprova(engine)

    _roda_o_job(tmp_path, engine, repetido=True)

    assert _estado(engine) == "aprovado"
    assert _publicacoes(engine) == [("youtube", "agendado")]


def test_r12_53_rede_ja_publicada_nao_cancela_a_agendada_de_texto_manual(
    tmp_path: Path, engine: Engine, llm: LLM
) -> None:
    _regra(engine, ["youtube", "instagram"])
    _roda_o_job(tmp_path, engine)
    _escreve(engine, "youtube")
    _aprova(engine)
    with Session(engine) as session:
        publicacao = session.scalars(
            select(Publication).where(Publication.network == "instagram")
        ).one()
        publicacao.state = "publicado"
        session.commit()
    llm.titulo = "Outro"

    _roda_o_job(tmp_path, engine, repetido=True)

    assert _estado(engine) == "aprovado"
    assert _publicacoes(engine) == [("instagram", "publicado"), ("youtube", "agendado")]
    assert _titulos(engine)["instagram"] == "Do LLM"


def test_r12_53_texto_agendado_que_muda_volta_a_revisao(
    tmp_path: Path, engine: Engine, llm: LLM
) -> None:
    _roda_o_job(tmp_path, engine)
    _aprova(engine)
    llm.titulo = "Outro"

    _roda_o_job(tmp_path, engine, repetido=True)

    assert _estado(engine) == "transcrito"
    assert _publicacoes(engine) == [("youtube", "cancelado")]
    assert _titulos(engine)["youtube"] == "Outro"


def test_r12_53_rede_agendada_que_saiu_da_regra_nao_troca_de_texto_sem_aprovacao(
    tmp_path: Path, engine: Engine, llm: LLM
) -> None:
    _regra(engine, ["youtube", "instagram"])
    _roda_o_job(tmp_path, engine)
    _escreve(engine, "youtube")
    _aprova(engine)
    with Session(engine) as session:
        session.delete(session.scalars(select(CrosspostRule)).one())
        session.commit()
    llm.titulo = "Outro"

    _roda_o_job(tmp_path, engine, repetido=True)

    assert _estado(engine) == "transcrito"
    assert _publicacoes(engine) == [("instagram", "cancelado"), ("youtube", "cancelado")]
