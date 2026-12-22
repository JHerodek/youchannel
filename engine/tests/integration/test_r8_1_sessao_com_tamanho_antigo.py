"""R8-1: reagendar e trocar as etapas não prende a publicação do YouTube em `falhou`."""

from __future__ import annotations

from collections.abc import Iterator, Mapping
from datetime import UTC, datetime, timedelta
from pathlib import Path
from unittest.mock import MagicMock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import update
from sqlalchemy.orm import Session

from youchannel_engine.core.config import Settings
from youchannel_engine.db.migrate import migrate_database
from youchannel_engine.db.models import (
    Account,
    Derivative,
    Item,
    ItemMetadata,
    Job,
    Publication,
    Transcript,
)
from youchannel_engine.jobs.errors import TemporaryJobError
from youchannel_engine.jobs.queue import JobState
from youchannel_engine.jobs.retry import MAX_RETRIES
from youchannel_engine.jobs.worker import JobContext
from youchannel_engine.main import create_app
from youchannel_engine.publishers.youtube import YouTubePublisher
from youchannel_engine.scheduler.dispatch import criar_handler_publicacao

TOKEN = "token-de-teste-da-sessao"
AUTH = {"Authorization": f"Bearer {TOKEN}"}
TAMANHO = 2000
TAMANHO_NOVO = 1000
CONFIRMADOS = 1500
SESSAO_1 = "https://upload.example/sessao-1"
SESSAO_2 = "https://upload.example/sessao-2"

Resposta = tuple[int, Mapping[str, str], bytes]


@pytest.fixture
def app(tmp_path: Path) -> Iterator[FastAPI]:
    dados = tmp_path / "dados"
    migrate_database(dados)
    aplicacao = create_app(Settings(port=8765, session_token=TOKEN, data_dir=dados))
    yield aplicacao
    aplicacao.state.engine.dispose()


class YouTubeFalso:
    """A primeira sessão cai depois de `CONFIRMADOS` bytes (ou perde a resposta final)."""

    def __init__(self, primeira_conclui: bool = False) -> None:
        self.primeira_conclui = primeira_conclui
        self.sessoes: list[str] = []
        self.consultas: list[tuple[str, str]] = []
        self.envios: list[tuple[str, str]] = []
        self.caiu = False

    def __call__(
        self, metodo: str, url: str, cabecalhos: dict[str, str], corpo: bytes, timeout: float
    ) -> Resposta:
        if metodo == "POST":
            sessao = f"https://upload.example/sessao-{len(self.sessoes) + 1}"
            self.sessoes.append(sessao)
            return 200, {"Location": sessao}, b""
        intervalo = cabecalhos["Content-Range"]
        if intervalo.startswith("bytes */"):
            self.consultas.append((url, intervalo))
            if url == SESSAO_1 and self.caiu:
                if self.primeira_conclui:
                    return 200, {}, b'{"id": "video000001"}'
                return 308, {"Range": f"bytes=0-{CONFIRMADOS - 1}"}, b""
            return 308, {}, b""
        self.envios.append((url, intervalo))
        if not self.caiu:
            self.caiu = True
            raise TemporaryJobError("timeout")
        return 200, {}, b'{"id": "video000002"}'


def _semeia(app: FastAPI, tmp_path: Path) -> tuple[int, int]:
    arquivo = tmp_path / "video.mp4"
    arquivo.write_bytes(b"x" * TAMANHO)
    with Session(app.state.engine) as session:
        item = Item(source_path=str(arquivo), file_hash="r81", state="importado")
        conta = Account(network="youtube", display_name="c", external_id="e", state="conectada")
        session.add_all([item, conta])
        session.flush()
        meta = ItemMetadata(
            item_id=item.id,
            network="youtube",
            title="Título",
            description="Descrição",
            hashtags=[],
            tags=[],
            adjusted=False,
        )
        session.add_all([meta, Transcript(item_id=item.id, language="pt", text="", segments=[])])
        session.flush()
        publicacao = Publication(
            item_id=item.id,
            account_id=conta.id,
            metadata_id=meta.id,
            network="youtube",
            state="enfileirada",
            scheduled_for=datetime.now(UTC) - timedelta(minutes=1),
        )
        session.add(publicacao)
        session.commit()
        return publicacao.id, item.id


def _envia(app: FastAPI, publicacao_id: int, rede: YouTubeFalso, tentativas: int = 0) -> None:
    handler = criar_handler_publicacao(
        app.state.engine, {"youtube": YouTubePublisher(rede)}, lambda _conta: "token"
    )
    with Session(app.state.engine) as session:
        item_id = session.get(Publication, publicacao_id).item_id  # type: ignore[union-attr]
    handler(
        JobContext(
            job_id=1,
            item_id=item_id,
            kind="publicar",
            attempts=tentativas,
            payload={"publication_id": publicacao_id},
            _queue=MagicMock(),
        )
    )


def _reagenda_e_liga_o_corte(app: FastAPI, tmp_path: Path, pid: int, item_id: int) -> None:
    cliente = TestClient(app)
    resposta = cliente.post(f"/api/v1/publications/{pid}/publicar-agora", headers=AUTH)
    assert resposta.status_code == 200
    # `publicar-agora` deixa a publicação agendada: a troca de etapas é aceita.
    resposta = cliente.put(
        f"/api/v1/videos/{item_id}/etapas", json={"etapas": {"corte": True}}, headers=AUTH
    )
    assert resposta.status_code == 200
    derivado = tmp_path / "corte.mp4"
    derivado.write_bytes(b"y" * TAMANHO_NOVO)
    with Session(app.state.engine) as session:
        session.add(Derivative(item_id=item_id, kind="corte", path=str(derivado)))
        session.execute(update(Job).values(state=JobState.CONCLUIDO))  # a edição terminou
        session.commit()


def _publicacao(app: FastAPI, pid: int) -> Publication:
    with Session(app.state.engine) as session:
        publicacao = session.get(Publication, pid)
        assert publicacao is not None
        return publicacao


def test_r8_1_sessao_incompleta_de_outro_tamanho_e_descartada(app: FastAPI, tmp_path: Path) -> None:
    rede = YouTubeFalso()
    pid, item_id = _semeia(app, tmp_path)
    with pytest.raises(TemporaryJobError):
        _envia(app, pid, rede, MAX_RETRIES)  # última tentativa: vai a `falhou`
    _reagenda_e_liga_o_corte(app, tmp_path, pid, item_id)

    _envia(app, pid, rede)

    # A sessão antiga é consultada com o tamanho dela, não com o do derivado novo.
    assert (SESSAO_1, f"bytes */{TAMANHO}") == rede.consultas[1]
    assert rede.sessoes == [SESSAO_1, SESSAO_2]
    assert rede.envios[-1] == (SESSAO_2, f"bytes 0-{TAMANHO_NOVO - 1}/{TAMANHO_NOVO}")
    publicacao = _publicacao(app, pid)
    assert (publicacao.state, publicacao.external_id) == ("publicado", "video000002")
    assert publicacao.previous_upload_url is None


def test_r8_1_sessao_concluida_de_outro_tamanho_nao_envia_de_novo(
    app: FastAPI, tmp_path: Path
) -> None:
    rede = YouTubeFalso(primeira_conclui=True)
    pid, item_id = _semeia(app, tmp_path)
    with pytest.raises(TemporaryJobError):
        _envia(app, pid, rede, MAX_RETRIES)
    _reagenda_e_liga_o_corte(app, tmp_path, pid, item_id)

    _envia(app, pid, rede)

    assert rede.consultas[1] == (SESSAO_1, f"bytes */{TAMANHO}")
    assert rede.sessoes == [SESSAO_1]
    assert _publicacao(app, pid).external_id == "video000001"
