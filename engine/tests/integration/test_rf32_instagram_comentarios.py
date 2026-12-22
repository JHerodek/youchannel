"""Coleta de comentários do Instagram no job `coletar_comentarios` (RF-32, RN-18, RN-20, F6-2-T02b).

Banco SQLite real; a Graph API é falsa, com as respostas gravadas em `tests/contract/instagram/`.
"""

from __future__ import annotations

import json
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlsplit

import pytest
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from youchannel_engine.comments.coleta import (
    FonteDoInstagram,
    criar_handler_coletar_comentarios,
    enfileira_coleta_de_comentarios,
)
from youchannel_engine.comments.instagram import ColetorDeComentariosInstagram
from youchannel_engine.comments.youtube import ErroDeComentarios
from youchannel_engine.db.models import Base, Comentario, Setting
from youchannel_engine.db.session import create_sqlite_engine
from youchannel_engine.jobs.errors import QuotaExceededError
from youchannel_engine.jobs.queue import JobQueue
from youchannel_engine.jobs.worker import JobContext

AGORA = datetime(2026, 12, 17, 9, 0, tzinfo=UTC)
PASTA = Path(__file__).parents[1] / "contract" / "instagram"
TOKEN = "IGQV-token-de-teste-nao-pode-vazar"


class SemYouTube:
    """Sem canal do YouTube conectado a coleta do YouTube nunca chama a API."""

    def pagina(self, *_args: Any) -> Any:
        raise AssertionError("YouTube não deveria ser chamado")


class GraphFalsa:
    def __init__(self, respostas: dict[str, tuple[int, bytes]]) -> None:
        self._respostas = respostas
        self.urls: list[str] = []

    def __call__(
        self, metodo: str, url: str, cabecalhos: dict[str, str], corpo: bytes, timeout: float
    ) -> tuple[int, dict[str, str], bytes]:
        self.urls.append(url)
        for trecho, (status, dados) in self._respostas.items():
            if trecho in url:
                return status, {}, dados
        raise AssertionError(f"URL sem resposta gravada: {url}")


def _graph(erro_no_m3: bool = False) -> GraphFalsa:
    m3 = (
        (400, (PASTA / "erro_limite_comentarios.json").read_bytes())
        if erro_no_m3
        else (
            200,
            (PASTA / "comentarios_m3.json").read_bytes(),
        )
    )
    return GraphFalsa(
        {
            "/ig-user-1/media": (200, (PASTA / "midias.json").read_bytes()),
            "/m1/comments": (200, (PASTA / "comentarios_m1.json").read_bytes()),
            "/m3/comments": m3,
        }
    )


@pytest.fixture
def engine(tmp_path: Path) -> Iterator[Engine]:
    motor = create_sqlite_engine(tmp_path / "banco.sqlite")
    Base.metadata.create_all(motor)
    yield motor
    motor.dispose()


def _handler(engine: Engine, graph: GraphFalsa):  # type: ignore[no-untyped-def]
    return criar_handler_coletar_comentarios(
        engine,
        SemYouTube(),
        token_de=lambda conta: TOKEN,
        canal_de=lambda: None,
        agora=lambda: AGORA,
        instagram=FonteDoInstagram(
            coletor=ColetorDeComentariosInstagram(graph),
            token_de=lambda conta: TOKEN,
            conta_de=lambda: "ig-user-1",
        ),
    )


def _contexto(engine: Engine) -> JobContext:
    fila = JobQueue(engine)
    job_id = enfileira_coleta_de_comentarios(fila, AGORA)
    return JobContext(
        job_id=job_id,
        item_id=None,
        kind="coletar_comentarios",
        attempts=1,
        payload=None,
        _queue=fila,
    )


def _instagram(engine: Engine) -> list[Comentario]:
    with Session(engine) as session:
        return list(session.scalars(select(Comentario).where(Comentario.rede == "instagram")).all())


def test_rf32_instagram_coleta_com_respostas(engine: Engine) -> None:
    _handler(engine, _graph())(_contexto(engine))

    guardados = _instagram(engine)
    assert len(guardados) == 5  # 2 vídeos, 4 comentários e 1 resposta
    assert {c.id_externo for c in guardados} == {"ig-c1", "ig-c2", "ig-c3", "ig-c4", "ig-r1"}
    resposta = next(c for c in guardados if c.id_externo == "ig-r1")
    assert resposta.id_pai == "ig-c1"
    assert {c.id_video_externo for c in guardados} == {"m1", "m3"}


def test_rn18_instagram_sem_username(engine: Engine) -> None:
    graph = _graph()
    _handler(engine, graph)(_contexto(engine))

    campos = [
        parse_qs(urlsplit(u).query).get("fields", [""])[0] for u in graph.urls if "/comments" in u
    ]
    assert campos and all("username" not in c and "from" not in c for c in campos)
    colunas = set(Comentario.__table__.columns.keys())
    assert not any("username" in c or "autor" in c or "author" in c for c in colunas)
    assert "Pode fazer um vídeo" in " ".join(c.texto for c in _instagram(engine))


def test_rn20_instagram_para_no_erro_de_quota(engine: Engine) -> None:
    with pytest.raises(QuotaExceededError):
        _handler(engine, _graph(erro_no_m3=True))(_contexto(engine))

    # O vídeo m1 (3 comentários) já foi lido e gravado antes da quota no m3.
    assert len(_instagram(engine)) == 3


PROXIMA_M1 = "https://graph.facebook.com/v27.0/m1/comments?after=PAG2"


def _corpo(*ids: str, proxima: str | None = None) -> bytes:
    corpo: dict[str, Any] = {
        "data": [{"id": i, "text": i, "timestamp": "2026-12-16T10:00:00+0000"} for i in ids]
    }
    if proxima:
        corpo["paging"] = {"next": proxima}
    return json.dumps(corpo).encode()


def _graph_paginado(pagina_2: tuple[int, bytes]) -> GraphFalsa:
    # A ordem importa: a URL da página 2 é casada antes da URL da primeira página.
    proxima = f"{PROXIMA_M1}&access_token={TOKEN}"
    return GraphFalsa(
        {
            "/ig-user-1/media": (200, (PASTA / "midias.json").read_bytes()),
            "after=PAG2": pagina_2,
            "/m1/comments": (200, _corpo("ig-novo-2", "ig-novo-1", proxima=proxima)),
            "/m3/comments": (200, _corpo("ig-m3")),
        }
    )


def _limite() -> tuple[int, bytes]:
    return 400, (PASTA / "erro_limite_comentarios.json").read_bytes()


def _ids(engine: Engine) -> set[str]:
    return {c.id_externo for c in _instagram(engine)}


def test_r6_3_instagram_retoma_na_pagina_que_falhou(engine: Engine) -> None:
    with pytest.raises(QuotaExceededError):
        _handler(engine, _graph_paginado(_limite()))(_contexto(engine))
    assert _ids(engine) == {"ig-novo-2", "ig-novo-1"}
    with Session(engine) as session:
        guardado = " ".join(s.value for s in session.scalars(select(Setting)).all())
    assert "after=PAG2" in guardado
    assert TOKEN not in guardado  # o `paging.next` da Meta pode trazer o token

    graph = _graph_paginado((200, _corpo("ig-antigo")))
    _handler(engine, graph)(_contexto(engine))
    assert _ids(engine) == {"ig-novo-2", "ig-novo-1", "ig-antigo", "ig-m3"}

    # Em dia: sem pendência, a coleta seguinte só olha o topo de cada vídeo.
    em_dia = _graph_paginado((200, _corpo("ig-antigo")))
    _handler(engine, em_dia)(_contexto(engine))
    assert not any("after=PAG2" in u for u in em_dia.urls)


def test_r6_3_instagram_pendencia_recusada_de_vez_nao_trava_a_coleta(engine: Engine) -> None:
    with pytest.raises(QuotaExceededError):
        _handler(engine, _graph_paginado(_limite()))(_contexto(engine))

    _handler(engine, _graph_paginado((400, b'{"error": {"code": 100}}')))(_contexto(engine))
    assert "ig-m3" in _ids(engine)
    with Session(engine) as session:
        assert not session.scalars(select(Setting)).all()


class Morte(BaseException):
    """O processo morre no meio da coleta: nenhum `except Exception` é executado."""


def test_r10_1_instagram_midia_recusada_nao_impede_as_seguintes(engine: Engine) -> None:
    graph = GraphFalsa(
        {
            "/ig-user-1/media": (200, (PASTA / "midias.json").read_bytes()),
            "/m1/comments": (400, b'{"error": {"code": 100}}'),
            "/m3/comments": (200, _corpo("ig-m3")),
        }
    )

    _handler(engine, graph)(_contexto(engine))

    assert _ids(engine) == {"ig-m3"}


def test_r10_1_instagram_morte_entre_paginas_retoma_da_pagina_certa(engine: Engine) -> None:
    graph = _graph_paginado((200, _corpo("ig-antigo")))

    def morre_na_pagina_2(
        metodo: str, url: str, cabecalhos: dict[str, str], corpo: bytes, timeout: float
    ) -> tuple[int, dict[str, str], bytes]:
        if "after=PAG2" in url:
            raise Morte
        return graph(metodo, url, cabecalhos, corpo, timeout)

    with pytest.raises(Morte):
        _handler(engine, morre_na_pagina_2)(_contexto(engine))  # type: ignore[arg-type]
    assert _ids(engine) == {"ig-novo-2", "ig-novo-1"}
    with Session(engine) as session:
        guardado = " ".join(s.value for s in session.scalars(select(Setting)).all())
    assert "after=PAG2" in guardado
    assert TOKEN not in guardado

    _handler(engine, _graph_paginado((200, _corpo("ig-antigo"))))(_contexto(engine))
    assert _ids(engine) == {"ig-novo-2", "ig-novo-1", "ig-antigo", "ig-m3"}
    with Session(engine) as session:
        assert not session.scalars(select(Setting)).all()


def test_r10_14_instagram_todas_as_midias_recusadas_falha_o_job(engine: Engine) -> None:
    recusa = (400, b'{"error": {"code": 10}}')
    graph = GraphFalsa(
        {
            "/ig-user-1/media": (200, (PASTA / "midias.json").read_bytes()),
            "/m1/comments": recusa,
            "/m3/comments": recusa,
        }
    )

    with pytest.raises(ErroDeComentarios, match="coleta do Instagram foi recusada pela API"):
        _handler(engine, graph)(_contexto(engine))

    assert any("/m3/comments" in u for u in graph.urls)


def test_r10_14_instagram_recusa_parcial_nao_falha_o_job(engine: Engine) -> None:
    graph = GraphFalsa(
        {
            "/ig-user-1/media": (200, (PASTA / "midias.json").read_bytes()),
            "/m1/comments": (200, _corpo("ig-m1")),
            "/m3/comments": (400, b'{"error": {"code": 10}}'),
        }
    )

    _handler(engine, graph)(_contexto(engine))

    assert _ids(engine) == {"ig-m1"}
