"""Aceite da fase 6 (F6-2-T05): FL-04 e FL-05 de ponta a ponta, sem rede.

FL-04: compromisso e publicação agendada chegam à agenda "YouChannel" (`AgendaFalsaDoGoogle`).
FL-05: a coleta grava comentários (página gravada da API), o job de análise classifica e
agrupa temas (LLM roteirizado) e a aba Comentários lê o resultado pela API.
Nada chama API real: Google, YouTube e LLM são falsos ou gravados. O e2e de Electron e o
build Windows ficam para o CI, como nas fases anteriores.
"""

from __future__ import annotations

import json
import re
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from youchannel_engine.comments.analysis.job import (
    KIND_ANALISAR_COMENTARIOS,
    criar_handler_analisar_comentarios,
)
from youchannel_engine.comments.coleta import (
    KIND_COLETAR_COMENTARIOS,
    criar_handler_coletar_comentarios,
    enfileira_coleta_de_comentarios,
)
from youchannel_engine.comments.youtube import PaginaDeComentarios, interpreta_pagina
from youchannel_engine.core.config import Settings
from youchannel_engine.db.migrate import migrate_database
from youchannel_engine.db.models import Account, Appointment, Item, Publication
from youchannel_engine.jobs.queue import JobQueue
from youchannel_engine.jobs.worker import JobContext
from youchannel_engine.main import create_app
from youchannel_engine.scheduler.calendar_sync.fake import AgendaFalsaDoGoogle
from youchannel_engine.scheduler.calendar_sync.sync import sincronizar

TOKEN = "token-de-teste-da-sessao"
TOKEN_DO_YOUTUBE = "ya29.token-do-youtube-nao-pode-vazar"
AGORA = datetime(2026, 12, 17, 12, 0, tzinfo=UTC)
PASTA_GRAVADA = Path(__file__).parents[1] / "contract" / "youtube"


@pytest.fixture
def app(tmp_path: Path) -> Iterator[FastAPI]:
    migrate_database(tmp_path / "dados")
    aplicacao = create_app(Settings(port=8765, session_token=TOKEN, data_dir=tmp_path / "dados"))
    yield aplicacao
    aplicacao.state.engine.dispose()


# ---------- FL-04: agenda ----------


def test_fase6_fl04_compromisso_e_publicacao_vao_para_a_agenda(app: FastAPI) -> None:
    engine = app.state.engine
    with Session(engine) as session:
        session.add(
            Appointment(
                kind="reuniao",
                title="Gravação com o cliente",
                starts_at=datetime(2026, 12, 18, 14, 0, tzinfo=UTC),
                ends_at=datetime(2026, 12, 18, 15, 0, tzinfo=UTC),
                state="ativo",
                created_at=AGORA,
                updated_at=AGORA,
            )
        )
        item = Item(source_path="/videos/corte.mp4", file_hash="b" * 64, state="pronto")
        conta = Account(
            network="youtube",
            display_name="Canal de aceite",
            external_id="UC-aceite",
            state="conectada",
        )
        session.add_all([item, conta])
        session.flush()
        session.add(
            Publication(
                item_id=item.id,
                account_id=conta.id,
                network="youtube",
                scheduled_for=AGORA + timedelta(days=1),
                state="agendado",
                updated_at=AGORA,
            )
        )
        session.commit()

    google = AgendaFalsaDoGoogle(AGORA)
    with Session(engine) as session:
        resultado = sincronizar(session, google, AGORA, "tudo")

    assert resultado.enviados == 2
    chaves = {
        evento.get("extendedProperties", {}).get("private", {}).get("youchannel_id")
        for evento in google.eventos_ativos().values()
    }
    assert len(chaves) == 2
    assert {c.split(":")[0] for c in chaves} == {"compromisso", "publicacao"}


# ---------- FL-05: comentários ----------


class ColetorGravado:
    """Devolve a página gravada da API do YouTube e confere o token enviado."""

    def pagina(
        self, token: str, canal_id: str, pagina_token: str | None = None
    ) -> PaginaDeComentarios:
        assert token == TOKEN_DO_YOUTUBE
        corpo: dict[str, Any] = json.loads(
            (PASTA_GRAVADA / "comentarios_pagina_1.json").read_text(encoding="utf-8")
        )
        return interpreta_pagina(corpo)


class LLMRoteirizado:
    """Primeira chamada de cada lote classifica; a segunda agrupa temas."""

    def __init__(self) -> None:
        self.chamadas = 0
        self.textos_enviados: list[str] = []

    def complete(self, system: str, user: str) -> str:
        self.chamadas += 1
        self.textos_enviados.append(user)
        numeros = [int(n) for n in re.findall(r"^(\d+)[.)]", user, re.MULTILINE)]
        if self.chamadas % 2 == 1:
            # Os quatro primeiros são pedidos de tema; os outros se dividem entre as demais.
            outras = ["critica", "sugestao", "pergunta", "elogio", "outro"]
            return json.dumps(
                {
                    "classificacoes": [
                        {
                            "n": n,
                            "categoria": "pedido_de_tema"
                            if n <= 4
                            else outras[(n - 5) % len(outras)],
                        }
                        for n in numeros
                    ]
                }
            )
        return json.dumps({"temas": [{"tema": "edição no celular", "n": numeros[:3]}]})


def _contexto(fila: JobQueue, job_id: int, kind: str) -> JobContext:
    return JobContext(job_id=job_id, item_id=None, kind=kind, attempts=1, payload=None, _queue=fila)


def test_fase6_fl05_coleta_analisa_e_aparece_na_aba(app: FastAPI) -> None:
    engine = app.state.engine
    fila = JobQueue(engine)
    cliente = TestClient(app, headers={"Authorization": f"Bearer {TOKEN}"})

    # 1. A coleta grava os comentários da página, sem dados do autor.
    job_coleta = enfileira_coleta_de_comentarios(fila, AGORA)
    criar_handler_coletar_comentarios(
        engine,
        ColetorGravado(),
        token_de=lambda conta: TOKEN_DO_YOUTUBE,
        canal_de=lambda: "UC-canal-de-teste",
        agora=lambda: AGORA,
    )(_contexto(fila, job_coleta, KIND_COLETAR_COMENTARIOS))

    # 2. A análise classifica e agrupa temas com o LLM roteirizado.
    llm = LLMRoteirizado()
    job_analise = fila.enqueue(None, KIND_ANALISAR_COMENTARIOS, None, now=AGORA)
    criar_handler_analisar_comentarios(engine, lambda: llm, agora=lambda: AGORA)(
        _contexto(fila, job_analise, KIND_ANALISAR_COMENTARIOS)
    )
    assert llm.chamadas >= 2
    # RN-18: o LLM recebe só o texto dos comentários, nunca nome ou canal do autor.
    assert all("autor" not in envio.lower() for envio in llm.textos_enviados)

    # 3. A aba lê a análise pela API.
    resposta = cliente.get("/api/v1/comentarios/analise")
    assert resposta.status_code == 200
    corpo = resposta.json()
    total = sum(corpo["categorias"].values())
    assert total == 10  # a página gravada tem 10 conversas
    assert corpo["temas"][0]["tema"] == "edição no celular"
    assert (
        corpo["temas"][0]["mencoes"] == 3
    )  # o LLM roteirizado cita 3 pedidos (o limite de exemplos fica no job)
    assert corpo["ultima_coleta"] is not None
    assert corpo["ultima_analise"] is not None
    assert "author" not in json.dumps(corpo).lower()
