"""Token por conta (FC2-T10, R2-B2): com duas contas da mesma rede, cada publicação usa o token
da própria conta (RN-08, RF-07). Sem rede."""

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
        self.usos: dict[str, str] = {}  # título -> token usado

    def upload(
        self,
        token: str,
        pedido: PedidoPublicacao,
        arquivo: Path,
        retomada: Retomada | None = None,
    ) -> ResultadoEnvio:
        self.usos[pedido.titulo] = token
        return ResultadoEnvio(external_id=f"yt-{pedido.titulo}")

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


def _conta(cliente: TestClient, externo: str) -> int:
    resposta = cliente.post(
        "/api/v1/accounts",
        json={"network": "youtube", "display_name": externo, "external_id": externo},
        headers=AUTH,
    )
    return int(resposta.json()["id"])


def _publicacao_vencida(cliente: TestClient, conta: int, titulo: str, tmp_path: Path) -> None:
    agora = datetime.now(UTC)
    bruto = tmp_path / f"{titulo}.mp4"
    bruto.write_bytes(b"video")
    with Session(cliente.app.state.engine) as session:  # type: ignore[attr-defined]
        item = Item(source_path=str(bruto), file_hash=titulo[-1] * 64, state="pronto", warnings=[])
        session.add(item)
        session.flush()
        meta = ItemMetadata(
            item_id=item.id,
            network="youtube",
            title=titulo,
            description="d",
            hashtags=[],
            tags=[],
            adjusted=False,
            created_at=agora,
        )
        session.add(meta)
        session.flush()
        session.add(
            Publication(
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
        )
        session.commit()


def _token(cliente: TestClient, conta: int, valor: str) -> None:
    resposta = cliente.put(
        f"/api/v1/accounts/{conta}/token",
        json={
            "access_token": valor,
            "expira_em": (datetime.now(UTC) + timedelta(hours=1)).isoformat(),
        },
        headers=AUTH,
    )
    assert resposta.status_code == 204


def test_fc2_t10_duas_contas_da_mesma_rede_cada_publicacao_usa_o_token_da_sua_conta(
    cliente: TestClient, publicador: PublicadorGravador, tmp_path: Path
) -> None:
    conta_a = _conta(cliente, "UC-a")
    conta_b = _conta(cliente, "UC-b")
    _publicacao_vencida(cliente, conta_a, "video-a", tmp_path)
    _publicacao_vencida(cliente, conta_b, "video-b", tmp_path)
    _token(cliente, conta_a, "tok-conta-a")
    _token(cliente, conta_b, "tok-conta-b")

    limite = time.monotonic() + 20
    while time.monotonic() < limite and len(publicador.usos) < 2:
        time.sleep(0.1)
    assert publicador.usos == {"video-a": "tok-conta-a", "video-b": "tok-conta-b"}


def test_fc2_t10_token_de_uma_conta_nao_serve_a_outra() -> None:
    segredos = SegredosEmMemoria()
    segredos.definir_token(1, "tok-1", datetime.now(UTC) + timedelta(hours=1))
    assert segredos.token_de(1) == "tok-1"
    with pytest.raises(TemporaryJobError):
        segredos.token_de(2)
    assert "tok-1" not in repr(segredos)
