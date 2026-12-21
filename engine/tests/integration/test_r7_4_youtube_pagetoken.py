"""R7-4: `pageToken` do YouTube recusado (400) não pode travar a coleta de comentários.

Banco SQLite real; transporte HTTP falso no coletor do YouTube (sem rede).
"""

from __future__ import annotations

import json
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import pytest
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from youchannel_engine.comments.coleta import (
    CHAVE_PENDENTES_YOUTUBE,
    KIND_COLETAR_COMENTARIOS,
    FonteDoInstagram,
    criar_handler_coletar_comentarios,
    enfileira_coleta_de_comentarios,
)
from youchannel_engine.comments.instagram import ColetorDeComentariosInstagram
from youchannel_engine.comments.youtube import ColetorDeComentariosYouTube, ErroDeComentarios
from youchannel_engine.db.models import Base, Setting
from youchannel_engine.db.session import create_sqlite_engine
from youchannel_engine.jobs.errors import QuotaExceededError
from youchannel_engine.jobs.queue import JobQueue
from youchannel_engine.jobs.worker import Handler, JobContext

AGORA = datetime(2026, 12, 21, 9, 0, tzinfo=UTC)
CANAL = "UC-canal-novo"
CHAVE_DO_CANAL = f"{CHAVE_PENDENTES_YOUTUBE}:{CANAL}"


class YouTubeFalso:
    """Topo sem novidades; recusa (400) os tokens listados."""

    def __init__(self, recusados: tuple[str, ...] = (), topo_status: int = 200) -> None:
        self.recusados = recusados
        self.topo_status = topo_status
        self.tokens: list[str | None] = []

    def __call__(
        self, metodo: str, url: str, cabecalhos: dict[str, str], corpo: bytes, timeout: float
    ) -> tuple[int, dict[str, str], bytes]:
        token = parse_qs(urlsplit(url).query).get("pageToken", [None])[0]
        self.tokens.append(token)
        if token is None and self.topo_status != 200:
            return self.topo_status, {}, _erro("quotaExceeded")
        if token in self.recusados:
            return 400, {}, _erro("invalidPageToken")
        return 200, {}, json.dumps({"items": []}).encode()


class InstagramFalso:
    def __init__(self) -> None:
        self.chamadas = 0

    def __call__(
        self, metodo: str, url: str, cabecalhos: dict[str, str], corpo: bytes, timeout: float
    ) -> tuple[int, dict[str, str], bytes]:
        self.chamadas += 1
        return 200, {}, json.dumps({"data": []}).encode()


def _erro(motivo: str) -> bytes:
    return json.dumps({"error": {"errors": [{"reason": motivo}]}}).encode()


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


def _handler(engine: Engine, youtube: YouTubeFalso, instagram: InstagramFalso) -> Handler:
    return criar_handler_coletar_comentarios(
        engine,
        ColetorDeComentariosYouTube(youtube),
        token_de=lambda conta: "token",
        canal_de=lambda: CANAL,
        agora=lambda: AGORA,
        instagram=FonteDoInstagram(
            ColetorDeComentariosInstagram(instagram),
            token_de=lambda conta: "token-ig",
            conta_de=lambda: "ig-user",
        ),
    )


def _guardar(engine: Engine, chave: str, tokens: list[str]) -> None:
    with Session(engine) as session:
        session.add(Setting(key=chave, value=json.dumps(tokens)))
        session.commit()


def _pendencias(engine: Engine) -> dict[str, list[str]]:
    with Session(engine) as session:
        linhas = session.scalars(select(Setting)).all()
        return {
            s.key: json.loads(s.value) for s in linhas if s.key.startswith(CHAVE_PENDENTES_YOUTUBE)
        }


def test_r7_4_pagetoken_recusado_e_descartado(engine: Engine) -> None:
    _guardar(engine, CHAVE_DO_CANAL, ["VELHO", "BOM"])
    youtube = YouTubeFalso(recusados=("VELHO",))
    instagram = InstagramFalso()

    _handler(engine, youtube, instagram)(_contexto(engine))

    assert youtube.tokens == [None, "VELHO", "BOM"]
    assert _pendencias(engine) == {}
    assert instagram.chamadas == 1


def test_r7_4_pendencia_de_outro_canal_nao_e_reaproveitada(engine: Engine) -> None:
    outra = f"{CHAVE_PENDENTES_YOUTUBE}:UC-canal-antigo"
    _guardar(engine, outra, ["DO-CANAL-ANTIGO"])
    youtube = YouTubeFalso()

    _handler(engine, youtube, InstagramFalso())(_contexto(engine))

    assert youtube.tokens == [None]
    assert _pendencias(engine) == {outra: ["DO-CANAL-ANTIGO"]}


def test_r7_4_pendencia_na_chave_antiga_e_migrada(engine: Engine) -> None:
    _guardar(engine, CHAVE_PENDENTES_YOUTUBE, ["ANTIGO"])
    youtube = YouTubeFalso()

    _handler(engine, youtube, InstagramFalso())(_contexto(engine))

    assert youtube.tokens == [None, "ANTIGO"]
    assert _pendencias(engine) == {}


def test_r7_4_migracao_junta_chave_antiga_e_nova_sem_perda(engine: Engine) -> None:
    _guardar(engine, CHAVE_PENDENTES_YOUTUBE, ["ANTIGO", "REPETIDO"])
    _guardar(engine, CHAVE_DO_CANAL, ["REPETIDO", "NOVO"])
    youtube = YouTubeFalso()

    _handler(engine, youtube, InstagramFalso())(_contexto(engine))

    assert youtube.tokens == [None, "REPETIDO", "NOVO", "ANTIGO"]
    assert _pendencias(engine) == {}


@pytest.mark.parametrize(("status", "erro"), [(403, QuotaExceededError), (404, ErroDeComentarios)])
def test_r7_4_falha_do_youtube_nao_bloqueia_o_instagram(
    engine: Engine, status: int, erro: type[Exception]
) -> None:
    instagram = InstagramFalso()

    with pytest.raises(erro):
        _handler(engine, YouTubeFalso(topo_status=status), instagram)(_contexto(engine))

    assert instagram.chamadas == 1


def test_r7_4_falha_das_duas_redes_propaga_a_do_youtube(engine: Engine) -> None:
    def instagram_quebrado(*_args: object) -> tuple[int, dict[str, str], bytes]:
        return 400, {}, b"{}"

    handler = criar_handler_coletar_comentarios(
        engine,
        ColetorDeComentariosYouTube(YouTubeFalso(topo_status=403)),
        token_de=lambda conta: "token",
        canal_de=lambda: CANAL,
        agora=lambda: AGORA,
        instagram=FonteDoInstagram(
            ColetorDeComentariosInstagram(instagram_quebrado),
            token_de=lambda conta: "token-ig",
            conta_de=lambda: "ig-user",
        ),
    )

    with pytest.raises(QuotaExceededError):
        handler(_contexto(engine))
