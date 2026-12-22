"""R12-30: no modo revisão, "Repetir" num item aprovado devolve o item à Revisão."""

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
    Job,
    Publication,
    Transcript,
)
from youchannel_engine.db.session import create_sqlite_engine, database_path
from youchannel_engine.jobs.cleanup import limpar_se_concluido
from youchannel_engine.jobs.queue import JobQueue
from youchannel_engine.jobs.worker import Worker
from youchannel_engine.pipeline.automatico import agenda_na_revisao

AGORA = datetime.now(UTC)
HORARIO = AGORA + timedelta(days=3)
NOVO_HORARIO = AGORA + timedelta(days=5)
REDES = ["youtube", "instagram"]


class LLM:
    """Cada chamada devolve um título diferente; `antes` simula o que ocorre durante ela."""

    def __init__(self) -> None:
        self.chamadas = 0
        self.falha = False
        self.antes: Any = None

    def complete(self, system: str, user: str) -> str:
        self.chamadas += 1
        if self.antes is not None:
            self.antes()
        if self.falha:
            raise OSError("LLM fora do ar")
        texto = {
            # Uma chamada por rede: o título diz a rodada de geração.
            "title": f"Título {(self.chamadas + 1) // 2}",
            "description": "Descrição",
            "hashtags": ["#teste"],
            "tags": ["teste"],
        }
        return json.dumps(texto)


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
        item = Item(
            source_path="/videos/aula.mp4", file_hash="h", state="transcrito", created_at=AGORA
        )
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


class Cenario:
    def __init__(self, tmp_path: Path, engine: Engine) -> None:
        self.engine = engine
        self.fila = JobQueue(engine)
        settings = Settings(port=8765, session_token="t", data_dir=tmp_path / "dados")
        handler = main.handlers_do_pipeline(settings, engine, self.fila)["metadados"]
        self.worker = Worker(self.fila, {"metadados": handler}, kinds=["metadados"])
        with Session(engine) as session:
            self.item_id = session.scalars(select(Item.id)).one()
        self.job_id = self.fila.enqueue(self.item_id, "metadados", {"networks": REDES})
        assert self.worker.process_next()

    def aprova(self, horario: datetime = HORARIO) -> None:
        with Session(self.engine) as session:
            review.aprova(session, self.item_id, horario)
            agenda_na_revisao(session, self.item_id, horario, AGORA)

    def marca(self, rede: str, estado: str, external_id: str | None = None) -> None:
        with Session(self.engine) as session:
            linha = session.scalars(select(Publication).where(Publication.network == rede)).one()
            linha.state = estado
            linha.external_id = external_id
            session.commit()

    def repete(self) -> None:
        """Como o usuário: o job de metadados falhou e ele manda repetir."""
        self.fila.fail_definitive(self.job_id, "falhou")
        self.fila.retry(self.job_id)
        assert self.worker.process_next()

    def publicacoes(self) -> list[tuple[str, str]]:
        with Session(self.engine) as session:
            linhas = session.scalars(
                select(Publication).order_by(Publication.network.desc(), Publication.id)
            )
            return [(p.network, p.state) for p in linhas]

    def item(self) -> str:
        with Session(self.engine) as session:
            return session.get_one(Item, self.item_id).state

    def titulos(self) -> dict[str, str]:
        with Session(self.engine) as session:
            return {m.network: m.title for m in session.scalars(select(ItemMetadata))}

    def job(self) -> str:
        with Session(self.engine) as session:
            return session.get_one(Job, self.job_id).state


@pytest.fixture
def cenario(tmp_path: Path, engine: Engine, llm: LLM) -> Cenario:
    return Cenario(tmp_path, engine)


def test_r12_30_repetir_aprovado_volta_a_revisao_e_cancela_o_agendado(cenario: Cenario) -> None:
    cenario.aprova()

    cenario.repete()

    assert cenario.item() == "transcrito"
    assert cenario.publicacoes() == [("youtube", "cancelado"), ("instagram", "cancelado")]
    assert set(cenario.titulos().values()) == {"Título 2"}
    with Session(cenario.engine) as session:
        item = session.get_one(Item, cenario.item_id)
        assert item.approved_at is None
        assert item.scheduled_for is None

    cenario.aprova(NOVO_HORARIO)

    with Session(cenario.engine) as session:
        novas = session.scalars(select(Publication).where(Publication.state == "agendado")).all()
        assert sorted(p.network for p in novas) == sorted(REDES)
        assert {p.scheduled_for for p in novas} == {NOVO_HORARIO}


@pytest.mark.parametrize("estado", ["publicado", "agendado"])
def test_r12_30_reaprovacao_so_cria_para_contas_sem_publicacao_ativa(
    cenario: Cenario, estado: str
) -> None:
    """Já publicada, ou já recebida pela rede (tem ID): fica intacta e não se duplica."""
    cenario.aprova()
    cenario.marca("youtube", estado, "video-1")

    cenario.repete()

    assert cenario.publicacoes() == [("youtube", estado), ("instagram", "cancelado")]
    cenario.aprova(NOVO_HORARIO)
    assert cenario.publicacoes() == [
        ("youtube", estado),
        ("instagram", "cancelado"),
        ("instagram", "agendado"),
    ]
    if estado == "agendado":
        # Ainda pode reler o texto: o da rede que já recebeu o vídeo não muda.
        assert cenario.titulos() == {"youtube": "Título 1", "instagram": "Título 2"}


def test_r12_30_reaprovacao_com_tudo_publicado_conclui_o_item(cenario: Cenario) -> None:
    cenario.aprova()
    cenario.marca("youtube", "publicado", "video-1")
    cenario.marca("instagram", "publicado", "video-2")
    cenario.repete()
    assert cenario.item() == "transcrito"

    cenario.aprova(NOVO_HORARIO)

    assert [estado for _, estado in cenario.publicacoes()] == ["publicado", "publicado"]


def test_r12_30_item_em_revisao_nao_e_concluido_pela_limpeza(cenario: Cenario) -> None:
    cenario.aprova()
    cenario.marca("youtube", "publicado", "video-1")
    cenario.repete()

    assert not limpar_se_concluido(cenario.engine, cenario.item_id)
    assert cenario.item() == "transcrito"


@pytest.mark.parametrize("quando", ["antes", "durante_o_llm"])
def test_r12_30_envio_em_andamento_nao_troca_o_texto(
    cenario: Cenario, llm: LLM, quando: str
) -> None:
    cenario.aprova()
    if quando == "antes":
        cenario.marca("youtube", "publicando")
    else:
        llm.antes = lambda: cenario.marca("youtube", "publicando")

    cenario.repete()

    assert cenario.job() == "aguardando_quota"
    assert llm.chamadas == (2 if quando == "antes" else 4)
    assert set(cenario.titulos().values()) == {"Título 1"}
    assert cenario.item() == "aprovado"
    assert cenario.publicacoes() == [("youtube", "publicando"), ("instagram", "agendado")]


def test_r12_30_falha_do_llm_nao_muda_nada(cenario: Cenario, llm: LLM) -> None:
    cenario.aprova()
    llm.falha = True

    cenario.repete()

    assert cenario.item() == "aprovado"
    assert set(cenario.titulos().values()) == {"Título 1"}
    assert cenario.publicacoes() == [("youtube", "agendado"), ("instagram", "agendado")]


def test_r12_30_modo_automatico_continua_como_antes(cenario: Cenario) -> None:
    cenario.aprova()
    settings_store.gravar(cenario.engine, {"review_mode": "automatico"})

    cenario.repete()

    assert cenario.item() == "aprovado"
    assert set(cenario.titulos().values()) == {"Título 2"}
    assert cenario.publicacoes() == [("youtube", "agendado"), ("instagram", "agendado")]


def test_r12_30_item_nao_aprovado_continua_regenerando(cenario: Cenario) -> None:
    cenario.repete()

    assert cenario.item() == "transcrito"
    assert set(cenario.titulos().values()) == {"Título 2"}
    assert cenario.publicacoes() == []


def test_r12_30_retomada_apos_queda_continua_sem_regenerar(cenario: Cenario, llm: LLM) -> None:
    cenario.aprova()
    cenario.fila.enqueue(cenario.item_id, "metadados", {"networks": REDES})

    assert cenario.worker.process_next()

    assert llm.chamadas == 2
    assert cenario.item() == "aprovado"
    assert cenario.publicacoes() == [("youtube", "agendado"), ("instagram", "agendado")]


@pytest.mark.parametrize("limpeza", [False, True], ids=["item_aprovado", "item_concluido"])
def test_r12_42_repetir_mantem_texto_das_redes_todas_publicadas(
    cenario: Cenario, limpeza: bool
) -> None:
    cenario.aprova()
    cenario.marca("youtube", "publicado", "video-1")
    cenario.marca("instagram", "publicado", "video-2")
    if limpeza:
        assert limpar_se_concluido(cenario.engine, cenario.item_id)

    cenario.repete()

    assert cenario.titulos() == {"youtube": "Título 1", "instagram": "Título 1"}


def test_r12_42_repetir_duas_vezes_so_troca_o_texto_da_rede_que_falta(cenario: Cenario) -> None:
    cenario.aprova()
    cenario.marca("youtube", "publicado", "video-1")

    cenario.repete()

    assert cenario.titulos() == {"youtube": "Título 1", "instagram": "Título 2"}

    # O item já voltou à Revisão: o texto publicado continua o mesmo.
    cenario.repete()

    assert cenario.titulos() == {"youtube": "Título 1", "instagram": "Título 3"}


@pytest.mark.parametrize("segunda", ["sem_publicacao", "agendada"])
def test_r12_42_rede_com_conta_sem_publicacao_recebe_texto_novo(
    cenario: Cenario, segunda: str
) -> None:
    def conecta_segunda_conta() -> None:
        with Session(cenario.engine) as session:
            session.add(
                Account(
                    network="youtube",
                    display_name="outra",
                    external_id="outra",
                    state="conectada",
                    created_at=AGORA,
                )
            )
            session.commit()

    if segunda == "agendada":
        conecta_segunda_conta()
    cenario.aprova()
    with Session(cenario.engine) as session:
        primeira = session.scalars(
            select(Publication)
            .where(Publication.network == "youtube")
            .order_by(Publication.account_id)
        ).first()
        assert primeira is not None
        primeira.state = "publicado"
        primeira.external_id = "video-1"
        session.commit()
    if segunda == "sem_publicacao":
        conecta_segunda_conta()

    cenario.repete()

    assert cenario.titulos()["youtube"] == "Título 2"


def test_r12_42_modo_automatico_continua_trocando_o_texto(cenario: Cenario) -> None:
    cenario.aprova()
    cenario.marca("youtube", "publicado", "video-1")
    settings_store.gravar(cenario.engine, {"review_mode": "automatico"})

    cenario.repete()

    assert set(cenario.titulos().values()) == {"Título 2"}
