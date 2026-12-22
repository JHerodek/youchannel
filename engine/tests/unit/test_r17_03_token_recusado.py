"""R17-03: 401 do YouTube ou do TikTok avisa o main, e o token recusado não é reenviado.

Sem o aviso, o main reenviava o mesmo token do cofre até perto do vencimento: as tentativas se
esgotavam, a publicação virava `falhou` e a conta seguia `conectada` (FL-01, RF-07).
"""

from __future__ import annotations

import random
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from youchannel_engine.core.config import Settings
from youchannel_engine.db.migrate import migrate_database
from youchannel_engine.db.models import (
    Account,
    Item,
    ItemMetadata,
    Publication,
    PublicationAttempt,
)
from youchannel_engine.jobs.errors import TemporaryJobError
from youchannel_engine.jobs.queue import JobQueue
from youchannel_engine.jobs.worker import Worker
from youchannel_engine.main import create_app
from youchannel_engine.publishers.base import Publisher
from youchannel_engine.publishers.tiktok import TikTokPublisher
from youchannel_engine.publishers.youtube import YouTubePublisher
from youchannel_engine.scheduler.dispatch import KIND_PUBLICAR, criar_handler_publicacao

AUTH = {"Authorization": "Bearer t"}


class Recusa401:
    def __init__(self) -> None:
        self.tokens: list[str] = []

    def __call__(
        self, metodo: str, url: str, cabecalhos: dict[str, str], corpo: bytes, timeout: float
    ) -> tuple[int, dict[str, str], bytes]:
        self.tokens.append(cabecalhos.get("Authorization", ""))
        return 401, {}, b"{}"


@pytest.fixture
def app(tmp_path: Path) -> Iterator[FastAPI]:
    dados = tmp_path / "dados"
    migrate_database(dados)
    aplicacao = create_app(Settings(port=8765, session_token="t", data_dir=dados))
    yield aplicacao
    aplicacao.state.engine.dispose()


def _cria(app: FastAPI, rede: str, arquivo: Path) -> tuple[int, int]:
    agora = datetime.now(UTC)
    with Session(app.state.engine) as session:
        conta = Account(
            network=rede,
            display_name="Conta",
            external_id="1",
            state="conectada",
            created_at=agora,
        )
        item = Item(source_path=str(arquivo), file_hash="h", state="pronto")
        session.add_all([conta, item])
        session.flush()
        meta = ItemMetadata(
            item_id=item.id,
            network=rede,
            title="T",
            description="D",
            hashtags=[],
            tags=[],
            created_at=agora,
        )
        session.add(meta)
        session.flush()
        publicacao = Publication(
            item_id=item.id,
            metadata_id=meta.id,
            account_id=conta.id,
            network=rede,
            state="enfileirada",
            scheduled_for=agora,
            created_at=agora,
            updated_at=agora,
        )
        session.add(publicacao)
        session.commit()
        return conta.id, publicacao.id


def _entrega(cliente: TestClient, conta: int, token: str, **extra: object) -> None:
    expira = (datetime.now(UTC) + timedelta(hours=1)).isoformat()
    resposta = cliente.put(
        f"/api/v1/accounts/{conta}/token",
        json={"access_token": token, "expira_em": expira, **extra},
        headers=AUTH,
    )
    assert resposta.status_code == 204


def _recusado(cliente: TestClient) -> bool:
    return bool(cliente.get("/api/v1/accounts", headers=AUTH).json()["items"][0]["renovar_acesso"])


@pytest.mark.parametrize("rede", ["youtube", "tiktok"])
def test_r17_03_401_sinaliza_o_token_recusado_e_nao_o_reusa(
    app: FastAPI, tmp_path: Path, rede: str
) -> None:
    arquivo = tmp_path / "v.mp4"
    arquivo.write_bytes(b"abcd")
    conta, publicacao = _cria(app, rede, arquivo)
    transporte = Recusa401()
    adaptador: Publisher = (
        YouTubePublisher(transporte) if rede == "youtube" else TikTokPublisher(transporte)
    )
    segredos = app.state.segredos
    fila = JobQueue(app.state.engine)
    fila.enqueue(None, KIND_PUBLICAR, {"publication_id": publicacao})
    handler = criar_handler_publicacao(
        app.state.engine,
        {rede: adaptador},
        segredos.token_de,
        recusa_token=segredos.recusar_token,
    )
    worker = Worker(fila, {KIND_PUBLICAR: handler}, rng=random.Random(0))
    cliente = TestClient(app)
    _entrega(cliente, conta, "tok-velho")
    assert not _recusado(cliente)

    assert worker.process_next()

    assert _recusado(cliente)
    with Session(app.state.engine) as session:
        tentativa = session.scalars(select(PublicationAttempt)).one()
        assert tentativa.error_code == "token_recusado"
        assert session.get_one(Publication, publicacao).state == "enfileirada"

    # O main reenviando o mesmo token do cofre não o faz voltar à rede.
    _entrega(cliente, conta, "tok-velho")
    assert _recusado(cliente)
    pedidos = len(transporte.tokens)
    assert worker.process_next(datetime.now(UTC) + timedelta(minutes=5))
    assert len(transporte.tokens) == pedidos

    _entrega(cliente, conta, "tok-novo")
    assert not _recusado(cliente)
    assert segredos.token_de(conta) == "tok-novo"


def test_r17_03_token_renovado_igual_ao_recusado_volta_a_valer(
    app: FastAPI, tmp_path: Path
) -> None:
    """A rede pode devolver o mesmo access token na renovação forçada: não pode ficar preso."""
    conta, _ = _cria(app, "tiktok", tmp_path / "v.mp4")
    cliente = TestClient(app)
    _entrega(cliente, conta, "tok")
    app.state.segredos.recusar_token(conta, "tok")
    with pytest.raises(TemporaryJobError, match="recusado"):
        app.state.segredos.token_de(conta)

    _entrega(cliente, conta, "tok", renovado=True)

    assert app.state.segredos.token_de(conta) == "tok"
    assert not _recusado(cliente)


def test_r17_03_producao_liga_o_aviso_ao_handler(
    app: FastAPI, monkeypatch: pytest.MonkeyPatch
) -> None:
    recebidos: dict[str, object] = {}
    original = criar_handler_publicacao

    def espiao(*args: object, **kwargs: object) -> object:
        recebidos.update(kwargs)
        return original(*args, **kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr("youchannel_engine.main.criar_handler_publicacao", espiao)
    outra = create_app(app.state.settings)
    try:
        with TestClient(outra):
            assert recebidos["recusa_token"] == outra.state.segredos.recusar_token
    finally:
        outra.state.engine.dispose()
