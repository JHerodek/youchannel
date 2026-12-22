"""R9-3: TikTok recusa o publish_id guardado: avisa o usuário, sem reenviar sozinho."""

from __future__ import annotations

import json
from collections.abc import Iterator, Mapping
from datetime import UTC, datetime, timedelta
from pathlib import Path
from unittest.mock import MagicMock

import pytest
from fastapi import FastAPI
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
from youchannel_engine.jobs.worker import JobContext
from youchannel_engine.main import create_app
from youchannel_engine.publishers.tiktok import ULTIMA_PARTE_ENVIADA, TikTokPublisher
from youchannel_engine.publishers.youtube import PublisherRejectedError
from youchannel_engine.scheduler.dispatch import criar_handler_publicacao

PUBLISH_ID = "v_pub_file_antigo"
Resposta = tuple[int, Mapping[str, str], bytes]


@pytest.fixture
def app(tmp_path: Path) -> Iterator[FastAPI]:
    dados = tmp_path / "dados"
    migrate_database(dados)
    aplicacao = create_app(Settings(port=8765, session_token="t", data_dir=dados))
    yield aplicacao
    aplicacao.state.engine.dispose()


class TikTokFalso:
    """Responde à consulta com `resposta`; um init novo é sempre aceito e publicado."""

    def __init__(self, resposta: Resposta) -> None:
        self.resposta = resposta
        self.rotas: list[str] = []

    def __call__(
        self, metodo: str, url: str, cabecalhos: dict[str, str], corpo: bytes, timeout: float
    ) -> Resposta:
        if metodo == "PUT":
            self.rotas.append("PUT")
            return 201, {}, b""
        rota = url.split("/publish/")[1]
        self.rotas.append(rota)
        if rota == "video/init/":
            dados = {"publish_id": "v_pub_file_novo", "upload_url": "https://upload.example/u"}
        elif json.loads(corpo)["publish_id"] == PUBLISH_ID:
            return self.resposta
        else:
            dados = {"status": "PUBLISH_COMPLETE"}
        return 200, {}, json.dumps({"data": dados, "error": {"code": "ok"}}).encode()


def _erro(status: int, codigo: str) -> Resposta:
    return status, {}, json.dumps({"error": {"code": codigo}}).encode()


def _semeia(app: FastAPI, tmp_path: Path, **marca: str) -> int:
    arquivo = tmp_path / "video.mp4"
    arquivo.write_bytes(b"x" * 100)
    with Session(app.state.engine) as session:
        item = Item(source_path=str(arquivo), file_hash="r93", state="importado")
        conta = Account(network="tiktok", display_name="c", external_id="e", state="conectada")
        session.add_all([item, conta])
        session.flush()
        meta = ItemMetadata(
            item_id=item.id,
            network="tiktok",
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
            network="tiktok",
            state="enfileirada",
            scheduled_for=datetime.now(UTC) - timedelta(minutes=1),
            **marca,
        )
        session.add(publicacao)
        session.commit()
        return publicacao.id


def _envia(app: FastAPI, publicacao_id: int, rede: TikTokFalso) -> None:
    handler = criar_handler_publicacao(
        app.state.engine,
        {"tiktok": TikTokPublisher(rede, espera=lambda _s: None)},
        lambda _conta: "token",
    )
    handler(
        JobContext(
            job_id=1,
            item_id=1,
            kind="publicar",
            attempts=0,
            payload={"publication_id": publicacao_id},
            _queue=MagicMock(),
        )
    )


def _publicacao(app: FastAPI, pid: int) -> tuple[Publication, list[PublicationAttempt]]:
    with Session(app.state.engine) as session:
        publicacao = session.get(Publication, pid)
        assert publicacao is not None
        return publicacao, list(session.query(PublicationAttempt).order_by(PublicationAttempt.id))


MARCAS = [
    {"upload_url": f"{ULTIMA_PARTE_ENVIADA}{PUBLISH_ID}"},
    {"external_id": PUBLISH_ID},
]


@pytest.mark.parametrize("marca", MARCAS)
@pytest.mark.parametrize(
    "resposta",
    [
        _erro(400, "invalid_publish_id"),
        _erro(403, "token_not_authorized_for_specified_publish_id"),
        _erro(200, "invalid_publish_id"),
        _erro(404, ""),
    ],
)
def test_r9_3_publish_id_recusado_avisa_e_nao_reenvia_sozinho(
    app: FastAPI, tmp_path: Path, marca: dict[str, str], resposta: Resposta
) -> None:
    pid = _semeia(app, tmp_path, **marca)
    rede = TikTokFalso(resposta)

    with pytest.raises(PublisherRejectedError):
        _envia(app, pid, rede)

    assert rede.rotas == ["status/fetch/"]
    publicacao, tentativas = _publicacao(app, pid)
    assert publicacao.state == "falhou"
    assert tentativas[-1].error_code == "publish_id_desconhecido"
    mensagem = tentativas[-1].error_message or ""
    assert "não foi confirmado" in mensagem
    assert "Confira no TikTok antes de tentar de novo" in mensagem

    # "Repetir" é a decisão do usuário depois de conferir: não fica preso no ID recusado.
    _envia(app, pid, rede)

    assert rede.rotas[1:] == ["video/init/", "PUT", "status/fetch/"]
    assert _publicacao(app, pid)[0].state == "publicado"


@pytest.mark.parametrize("marca", MARCAS)
@pytest.mark.parametrize(
    "resposta",
    [
        _erro(500, ""),
        _erro(429, "rate_limit_exceeded"),
        _erro(401, "access_token_invalid"),
    ],
)
def test_r9_3_erro_temporario_mantem_o_publish_id(
    app: FastAPI, tmp_path: Path, marca: dict[str, str], resposta: Resposta
) -> None:
    pid = _semeia(app, tmp_path, **marca)

    with pytest.raises(TemporaryJobError):
        _envia(app, pid, TikTokFalso(resposta))

    publicacao, _ = _publicacao(app, pid)
    assert publicacao.state == "enfileirada"
    assert {nome: getattr(publicacao, nome) for nome in marca} == marca


@pytest.mark.parametrize("marca", MARCAS)
def test_r9_3_recusa_de_permissao_mantem_o_publish_id(
    app: FastAPI, tmp_path: Path, marca: dict[str, str]
) -> None:
    """Falta de permissão é da conta, não do ID: reconectar resolve e a marca evita duplicar."""
    pid = _semeia(app, tmp_path, **marca)

    with pytest.raises(PublisherRejectedError):
        _envia(app, pid, TikTokFalso(_erro(401, "scope_not_authorized")))

    publicacao, tentativas = _publicacao(app, pid)
    assert tentativas[-1].error_code == "rejeitado"
    assert {nome: getattr(publicacao, nome) for nome in marca} == marca
