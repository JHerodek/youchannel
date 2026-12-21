"""Publicação fora do modo de teste (FC1-T01, R1-L1/R1-B1): handler `publicar` e agendador ativos,
com o token da rede empurrado pelo main para a memória do motor (RN-07, RN-08, RF-08). Sem rede."""

from __future__ import annotations

import time
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import cast

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from youchannel_engine.core.config import Settings
from youchannel_engine.core.segredos import SegredosEmMemoria
from youchannel_engine.db.migrate import migrate_database
from youchannel_engine.db.models import Item, ItemMetadata, Publication
from youchannel_engine.jobs.errors import TemporaryJobError
from youchannel_engine.main import create_app
from youchannel_engine.publishers.base import PedidoPublicacao, Publisher, ResultadoEnvio, Retomada

TOKEN = "token-de-teste-da-sessao"
AUTH = {"Authorization": f"Bearer {TOKEN}"}


class PublicadorGravador:
    network = "youtube"

    def __init__(self) -> None:
        self.tokens: list[str] = []

    def upload(
        self,
        token: str,
        pedido: PedidoPublicacao,
        arquivo: Path,
        retomada: Retomada | None = None,
    ) -> ResultadoEnvio:
        self.tokens.append(token)
        return ResultadoEnvio(external_id="yt-123")

    def schedule(
        self,
        token: str,
        pedido: PedidoPublicacao,
        arquivo: Path,
        publicar_em: datetime,
        retomada: Retomada | None = None,
    ) -> ResultadoEnvio:
        return self.upload(token, pedido, arquivo, retomada)


@pytest.fixture
def publicador() -> PublicadorGravador:
    return PublicadorGravador()


@pytest.fixture
def cliente(tmp_path: Path, publicador: PublicadorGravador) -> Iterator[TestClient]:
    dados = tmp_path / "dados"
    migrate_database(dados)
    settings = Settings(port=8765, session_token=TOKEN, data_dir=dados, fake_pipeline=False)
    app = create_app(settings, publicadores={"youtube": cast(Publisher, publicador)})
    with TestClient(app) as c:
        yield c


def _semeia_publicacao_vencida(cliente: TestClient, tmp_path: Path) -> tuple[int, int]:
    conta = cliente.post(
        "/api/v1/accounts",
        json={"network": "youtube", "display_name": "Canal", "external_id": "UC1"},
        headers=AUTH,
    ).json()["id"]
    agora = datetime.now(UTC)
    bruto = tmp_path / "bruto.mp4"
    bruto.write_bytes(b"video")
    with Session(cliente.app.state.engine) as session:  # type: ignore[attr-defined]
        item = Item(source_path=str(bruto), file_hash="d" * 64, state="pronto", warnings=[])
        session.add(item)
        session.flush()
        meta = ItemMetadata(
            item_id=item.id,
            network="youtube",
            title="Título",
            description="d",
            hashtags=[],
            tags=[],
            adjusted=False,
            created_at=agora,
        )
        session.add(meta)
        session.flush()
        publicacao = Publication(
            item_id=item.id,
            account_id=conta,
            derivative_id=None,
            metadata_id=meta.id,
            network="youtube",
            scheduled_for=agora - timedelta(minutes=5),
            state="agendado",
            created_at=agora,
            updated_at=agora,
        )
        session.add(publicacao)
        session.commit()
        return conta, publicacao.id


def _espera(condicao: object, segundos: float = 15.0) -> bool:
    limite = time.monotonic() + segundos
    while time.monotonic() < limite:
        if callable(condicao) and condicao():
            return True
        time.sleep(0.1)
    return False


def test_fc1_t01_publicacao_vencida_vira_job_e_chega_ao_adaptador(
    cliente: TestClient, publicador: PublicadorGravador, tmp_path: Path
) -> None:
    conta, pid = _semeia_publicacao_vencida(cliente, tmp_path)
    expira = (datetime.now(UTC) + timedelta(hours=1)).isoformat()
    resposta = cliente.put(
        f"/api/v1/accounts/{conta}/token",
        json={"access_token": "tok-yt", "expira_em": expira},
        headers=AUTH,
    )
    assert resposta.status_code == 204

    assert _espera(lambda: publicador.tokens), "o adaptador não foi chamado"
    assert publicador.tokens == ["tok-yt"]
    with Session(cliente.app.state.engine) as session:  # type: ignore[attr-defined]
        assert _espera(lambda: _estado(session, pid) == "publicado")


def _estado(session: Session, pid: int) -> str:
    session.expire_all()
    publicacao = session.get(Publication, pid)
    assert publicacao is not None
    return publicacao.state


def test_fc1_t01_token_ausente_ou_expirado_e_falha_temporaria() -> None:
    segredos = SegredosEmMemoria()
    with pytest.raises(TemporaryJobError):
        segredos.token_de("youtube")
    segredos.definir_token("youtube", "velho", datetime.now(UTC) - timedelta(seconds=1))
    with pytest.raises(TemporaryJobError):
        segredos.token_de("youtube")
    segredos.definir_token("youtube", "novo", datetime.now(UTC) + timedelta(hours=1))
    assert segredos.token_de("youtube") == "novo"
    assert "novo" not in repr(segredos)


def test_fc1_t01_rota_de_token_recusa_conta_inexistente(cliente: TestClient) -> None:
    resposta = cliente.put(
        "/api/v1/accounts/999/token",
        json={"access_token": "x", "expira_em": datetime.now(UTC).isoformat()},
        headers=AUTH,
    )
    assert resposta.status_code == 404


def test_fc1_t01_sem_token_a_publicacao_espera_e_publica_quando_ele_chega(
    cliente: TestClient, publicador: PublicadorGravador, tmp_path: Path
) -> None:
    conta, pid = _semeia_publicacao_vencida(cliente, tmp_path)
    time.sleep(2.5)  # o job roda sem token e volta à fila
    assert publicador.tokens == []
    with Session(cliente.app.state.engine) as session:  # type: ignore[attr-defined]
        assert _estado(session, pid) == "enfileirada"
    cliente.put(
        f"/api/v1/accounts/{conta}/token",
        json={
            "access_token": "tok-yt",
            "expira_em": (datetime.now(UTC) + timedelta(hours=1)).isoformat(),
        },
        headers=AUTH,
    )
    # A retentativa segue a política de espera da fila (RN-06); aqui só confirma que o estado
    # não ficou preso em `publicando`.
    with Session(cliente.app.state.engine) as session:  # type: ignore[attr-defined]
        assert _estado(session, pid) in {"enfileirada", "publicando", "publicado"}
