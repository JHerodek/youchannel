"""Job `coletar_comentarios`: coleta incremental, sem dados do autor e com prioridade da publicação
(RF-32, RN-18, RN-20, F6-2-T02). Banco SQLite real; API do YouTube falsa, com respostas gravadas.
"""

from __future__ import annotations

import json
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from youchannel_engine.comments.coleta import (
    KIND_COLETAR_COMENTARIOS,
    criar_handler_coletar_comentarios,
    enfileira_coleta_de_comentarios,
)
from youchannel_engine.comments.youtube import PaginaDeComentarios, interpreta_pagina
from youchannel_engine.db.models import Base, Comentario
from youchannel_engine.db.session import create_sqlite_engine
from youchannel_engine.jobs.errors import QuotaExceededError
from youchannel_engine.jobs.queue import JobQueue
from youchannel_engine.jobs.worker import Handler, JobContext
from youchannel_engine.scheduler.dispatch import KIND_PUBLICAR

AGORA = datetime(2026, 12, 17, 9, 0, tzinfo=UTC)
PASTA_GRAVADA = Path(__file__).parents[1] / "contract" / "youtube"
TOKEN = "ya29.token-de-teste-nao-pode-vazar"


def _pagina(nome: str) -> PaginaDeComentarios:
    corpo: dict[str, Any] = json.loads((PASTA_GRAVADA / nome).read_text(encoding="utf-8"))
    return interpreta_pagina(corpo)


class ColetorFalso:
    """Devolve páginas gravadas pelo `pageToken`; pode falhar com quota em uma página."""

    def __init__(self, paginas: dict[str | None, PaginaDeComentarios], quota_em: str | None = None):
        self._paginas = paginas
        self._quota_em = quota_em
        self.chamadas: list[str | None] = []

    def pagina(
        self, token: str, canal_id: str, pagina_token: str | None = None
    ) -> PaginaDeComentarios:
        assert token == TOKEN
        self.chamadas.append(pagina_token)
        if self._quota_em is not None and pagina_token == self._quota_em:
            raise QuotaExceededError("quota do YouTube esgotada")
        return self._paginas[pagina_token]


@pytest.fixture
def engine(tmp_path: Path) -> Iterator[Engine]:
    motor = create_sqlite_engine(tmp_path / "banco.sqlite")
    Base.metadata.create_all(motor)
    yield motor
    motor.dispose()


def _contexto(engine: Engine) -> JobContext:
    fila = JobQueue(engine)
    job_id = enfileira_coleta_de_comentarios(fila, AGORA)
    return JobContext(
        job_id=job_id,
        item_id=None,
        kind=KIND_COLETAR_COMENTARIOS,
        attempts=1,
        payload=None,
        _queue=fila,
    )


def _handler(engine: Engine, coletor: ColetorFalso) -> Handler:
    return criar_handler_coletar_comentarios(
        engine,
        coletor,
        token_de=lambda conta: TOKEN,
        canal_de=lambda: "UC-canal-de-teste",
        agora=lambda: AGORA,
    )


def _ja_guardado(engine: Engine, id_externo: str) -> None:
    with Session(engine) as session:
        session.add(
            Comentario(
                rede="youtube",
                id_externo=id_externo,
                id_video_externo="vid01",
                texto="já guardado",
                publicado_em=AGORA - timedelta(days=1),
                curtidas=0,
                coletado_em=AGORA - timedelta(days=1),
            )
        )
        session.commit()


def _todos(engine: Engine) -> list[Comentario]:
    with Session(engine) as session:
        return list(session.scalars(select(Comentario)).all())


def test_rf32_coleta_so_novos(engine: Engine) -> None:
    # Página gravada: 10 conversas, as 2 últimas já estão no banco.
    _ja_guardado(engine, "Ugx-conhecido-1")
    _ja_guardado(engine, "Ugx-conhecido-2")
    coletor = ColetorFalso({None: _pagina("comentarios_pagina_1.json")})
    contexto = _contexto(engine)

    _handler(engine, coletor)(contexto)

    guardados = {c.id_externo for c in _todos(engine)}
    assert len(guardados) == 10  # 8 novos + 2 já guardados
    assert {f"Ugx-novo-{n}" for n in range(1, 9)} <= guardados
    assert coletor.chamadas == [None]  # parou na primeira conversa já guardada

    # Segunda execução, sem novidades: não grava nada.
    antes = len(_todos(engine))
    coletor_outra_vez = ColetorFalso({None: _pagina("comentarios_pagina_1.json")})
    _handler(engine, coletor_outra_vez)(_contexto(engine))
    assert len(_todos(engine)) == antes


def test_rn18_sem_dados_do_autor(engine: Engine) -> None:
    coletor = ColetorFalso(
        {
            None: _pagina("comentarios_pagina_1.json"),
            "PAGINA2": _pagina("comentarios_pagina_2.json"),
        }
    )
    _handler(engine, coletor)(_contexto(engine))

    colunas = set(Comentario.__table__.columns.keys())
    assert not any(
        marca in coluna
        for coluna in colunas
        for marca in ("autor", "author", "username", "channel", "canal", "foto", "profile", "url")
    )
    gravados = " ".join(c.texto + c.id_externo for c in _todos(engine))
    assert "Pessoa Exemplo" not in gravados
    assert "UC-autora" not in gravados


def test_rf32_respostas_apontam_o_pai(engine: Engine) -> None:
    coletor = ColetorFalso({None: _pagina("comentarios_com_resposta.json")})
    _handler(engine, coletor)(_contexto(engine))

    resposta = next(c for c in _todos(engine) if c.id_externo == "Ugx-resposta-1")
    assert resposta.id_pai == "Ugx-novo-1"
    pai = next(c for c in _todos(engine) if c.id_externo == "Ugx-novo-1")
    assert pai.id_pai is None


def test_rn20_quota_prioriza_publicacao(engine: Engine) -> None:
    # Com uma publicação pronta na fila, a coleta não gasta quota: volta depois, sem chamar a API.
    fila = JobQueue(engine)
    fila.enqueue(None, KIND_PUBLICAR, None, now=AGORA)
    coletor = ColetorFalso({None: _pagina("comentarios_pagina_1.json")})
    handler = _handler(engine, coletor)

    with pytest.raises(QuotaExceededError) as erro:
        handler(_contexto(engine))

    assert coletor.chamadas == []
    assert erro.value.retry_at == AGORA + timedelta(hours=1)


def test_rn20_quota_no_meio_guarda_o_que_ja_foi_lido(engine: Engine) -> None:
    # A primeira página é gravada; a quota na segunda para a coleta sem perder nada.
    coletor = ColetorFalso({None: _pagina("comentarios_pagina_1.json")}, quota_em="PAGINA2")
    contexto = _contexto(engine)

    with pytest.raises(QuotaExceededError):
        _handler(engine, coletor)(contexto)

    # Nada guardado antes: as 10 conversas da página 1 são novas, e a página 2 bate na quota.
    assert len(_todos(engine)) == 10
    assert coletor.chamadas == [None, "PAGINA2"]


def test_r5_b3_coleta_retoma_na_pagina_que_falhou(engine: Engine) -> None:
    # Coleta 1: página 1 gravada, quota na página 2. Coleta 2 (com a página 1 já conhecida no
    # topo) deve retomar a página 2 em vez de parar no primeiro comentário conhecido.
    paginas = {
        None: _pagina("comentarios_pagina_1.json"),
        "PAGINA2": _pagina("comentarios_pagina_2.json"),
    }
    with pytest.raises(QuotaExceededError):
        _handler(engine, ColetorFalso(paginas, quota_em="PAGINA2"))(_contexto(engine))
    antes = len(_todos(engine))
    assert antes == 10

    coletor = ColetorFalso(paginas)
    _handler(engine, coletor)(_contexto(engine))

    assert coletor.chamadas == [None, "PAGINA2"]  # topo (para no conhecido) e depois a pendente
    assert len(_todos(engine)) > antes

    # Em dia: sem pendência, a coleta seguinte só olha o topo.
    em_dia = ColetorFalso(paginas)
    _handler(engine, em_dia)(_contexto(engine))
    assert em_dia.chamadas == [None]


class Morte(BaseException):
    """O processo morre no meio da coleta: nenhum `except Exception` é executado."""


def test_r10_1_youtube_morte_entre_paginas_retoma_da_pagina_certa(engine: Engine) -> None:
    def pagina(identificador: str, proxima: str | None) -> PaginaDeComentarios:
        return interpreta_pagina(
            {
                "items": [
                    {
                        "snippet": {
                            "videoId": "vid01",
                            "topLevelComment": {
                                "id": identificador,
                                "snippet": {"publishedAt": "2026-12-16T10:00:00Z"},
                            },
                        }
                    }
                ],
                "nextPageToken": proxima,
            }
        )

    paginas = {
        None: pagina("c3", "PAGINA2"),
        "PAGINA2": pagina("c2", "PAGINA3"),
        "PAGINA3": pagina("c1", None),
    }

    class ColetorQueMorre(ColetorFalso):
        def pagina(
            self, token: str, canal_id: str, pagina_token: str | None = None
        ) -> PaginaDeComentarios:
            if pagina_token == "PAGINA3":
                raise Morte
            return super().pagina(token, canal_id, pagina_token)

    with pytest.raises(Morte):
        _handler(engine, ColetorQueMorre(paginas))(_contexto(engine))
    assert {c.id_externo for c in _todos(engine)} == {"c3", "c2"}

    retomada = ColetorFalso(paginas)
    _handler(engine, retomada)(_contexto(engine))
    assert retomada.chamadas == [None, "PAGINA3"]
    assert {c.id_externo for c in _todos(engine)} == {"c3", "c2", "c1"}
