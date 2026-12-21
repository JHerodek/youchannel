"""R7-1: reagendar ou "Publicar agora" depois de resposta perdida não publica duas vezes."""

from __future__ import annotations

from collections.abc import Iterator, Mapping
from datetime import UTC, datetime, timedelta
from pathlib import Path
from unittest.mock import MagicMock
from urllib.parse import parse_qs

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from youchannel_engine.core.config import Settings
from youchannel_engine.db.migrate import migrate_database
from youchannel_engine.db.models import Account, Item, ItemMetadata, Publication
from youchannel_engine.jobs.errors import TemporaryJobError
from youchannel_engine.jobs.retry import MAX_RETRIES
from youchannel_engine.jobs.worker import JobContext
from youchannel_engine.main import create_app
from youchannel_engine.publishers.base import Publisher
from youchannel_engine.publishers.instagram import InstagramPublisher
from youchannel_engine.publishers.youtube import YouTubePublisher
from youchannel_engine.scheduler.dispatch import criar_handler_publicacao

TOKEN = "token-de-teste-da-sessao"
AUTH = {"Authorization": f"Bearer {TOKEN}"}
TAMANHO = 2048

Resposta = tuple[int, Mapping[str, str], bytes]


@pytest.fixture
def app(tmp_path: Path) -> Iterator[FastAPI]:
    dados = tmp_path / "dados"
    migrate_database(dados)
    aplicacao = create_app(Settings(port=8765, session_token=TOKEN, data_dir=dados))
    yield aplicacao
    aplicacao.state.engine.dispose()


class YouTubeFalso:
    """Recebe o arquivo inteiro e perde a resposta final da primeira sessão."""

    def __init__(self, perde_resposta: bool = True) -> None:
        self.sessoes: list[str] = []
        self.concluidas: list[str] = []
        self.perde_resposta = perde_resposta

    def __call__(
        self, metodo: str, url: str, cabecalhos: dict[str, str], corpo: bytes, timeout: float
    ) -> Resposta:
        if metodo == "POST":
            sessao = f"https://upload.example/sessao-{len(self.sessoes) + 1}"
            self.sessoes.append(sessao)
            return 200, {"Location": sessao}, b""
        if cabecalhos["Content-Range"].startswith("bytes */"):
            if url in self.concluidas:
                return 200, {}, b'{"id": "video000001"}'
            return 308, {}, b""
        self.concluidas.append(url)
        if self.perde_resposta:
            self.perde_resposta = False
            raise TemporaryJobError("timeout")
        return 200, {}, b'{"id": "video000002"}'


class InstagramFalso:
    """Publica o contêiner e perde a resposta do primeiro `media_publish`."""

    def __init__(self) -> None:
        self.conteineres: list[str] = []
        self.publicados: list[str] = []

    def __call__(
        self, metodo: str, url: str, cabecalhos: dict[str, str], corpo: bytes, timeout: float
    ) -> Resposta:
        if "/me/accounts" in url:
            return 200, {}, b'{"data": [{"instagram_business_account": {"id": "1"}}]}'
        if "content_publishing_limit" in url:
            return 200, {}, b'{"data": []}'
        if url.endswith("/media?upload_type=resumable"):
            conteiner = str(100 + len(self.conteineres))
            self.conteineres.append(conteiner)
            return 200, {}, f'{{"id": "{conteiner}"}}'.encode()
        if "rupload" in url:
            return 200, {}, b"{}"
        if url.endswith("/media_publish"):
            self.publicados.append(parse_qs(corpo.decode())["creation_id"][0])
            if len(self.publicados) == 1:
                raise TemporaryJobError("timeout")
            return 200, {}, b'{"id": "900"}'
        if url.endswith("fields=status_code"):
            conteiner = url.split("/")[-1].split("?")[0]
            estado = "PUBLISHED" if conteiner in self.publicados else "FINISHED"
            return 200, {}, f'{{"status_code": "{estado}"}}'.encode()
        return 200, {}, b'{"id": "900"}'


def _semeia(app: FastAPI, tmp_path: Path, rede: str) -> int:
    arquivo = tmp_path / "video.mp4"
    arquivo.write_bytes(b"x" * TAMANHO)
    horario = datetime.now(UTC) - timedelta(minutes=1)
    with Session(app.state.engine) as session:
        item = Item(source_path=str(arquivo), file_hash="r71", state="importado")
        conta = Account(network=rede, display_name=rede, external_id="e", state="conectada")
        session.add_all([item, conta])
        session.flush()
        meta = ItemMetadata(
            item_id=item.id,
            network=rede,
            title="Título",
            description="Descrição",
            hashtags=[],
            tags=[],
            adjusted=False,
        )
        session.add(meta)
        session.flush()
        publicacao = Publication(
            item_id=item.id,
            account_id=conta.id,
            metadata_id=meta.id,
            network=rede,
            state="enfileirada",
            scheduled_for=horario,
        )
        session.add(publicacao)
        session.commit()
        return publicacao.id


def _envia(app: FastAPI, publicacao_id: int, adaptador: Publisher, tentativas: int = 0) -> None:
    handler = criar_handler_publicacao(
        app.state.engine, {adaptador.network: adaptador}, lambda _conta: "token"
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


def _publicar_agora(app: FastAPI, publicacao_id: int) -> None:
    resposta = TestClient(app).post(
        f"/api/v1/publications/{publicacao_id}/publicar-agora", headers=AUTH
    )
    assert resposta.status_code == 200


def _resultado(app: FastAPI, publicacao_id: int) -> tuple[str, str | None]:
    with Session(app.state.engine) as session:
        publicacao = session.get(Publication, publicacao_id)
        assert publicacao is not None
        return publicacao.state, publicacao.external_id


def test_r7_1_youtube_publicar_agora_nao_envia_de_novo(app: FastAPI, tmp_path: Path) -> None:
    rede = YouTubeFalso()
    adaptador = YouTubePublisher(rede)
    pid = _semeia(app, tmp_path, "youtube")
    with pytest.raises(TemporaryJobError):
        _envia(app, pid, adaptador, MAX_RETRIES)  # última tentativa: vai a `falhou`

    _publicar_agora(app, pid)
    _publicar_agora(app, pid)  # reagendar duas vezes não perde a sessão antiga
    _envia(app, pid, adaptador)

    assert rede.sessoes == ["https://upload.example/sessao-1"]
    assert len(rede.concluidas) == 1
    assert _resultado(app, pid) == ("publicado", "video000001")


def test_r7_1_instagram_publicar_agora_nao_publica_de_novo(app: FastAPI, tmp_path: Path) -> None:
    rede = InstagramFalso()
    adaptador = InstagramPublisher(rede, espera=lambda _s: None)
    pid = _semeia(app, tmp_path, "instagram")
    with pytest.raises(TemporaryJobError):
        _envia(app, pid, adaptador, MAX_RETRIES)  # última tentativa: vai a `falhou`

    _publicar_agora(app, pid)
    _envia(app, pid, adaptador)

    assert rede.conteineres == ["100"]
    assert rede.publicados == ["100"]
    assert _resultado(app, pid) == ("publicado", "900")
