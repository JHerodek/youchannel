"""Coleta de comentários do Instagram no job `coletar_comentarios` (RF-32, RN-18, RN-20, F6-2-T02b).

Banco SQLite real; a Graph API é falsa, com as respostas gravadas em `tests/contract/instagram/`.
"""

from __future__ import annotations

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
from youchannel_engine.db.models import Base, Comentario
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
