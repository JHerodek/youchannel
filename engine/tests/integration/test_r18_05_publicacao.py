"""R18-05: descarte durante a transcrição, 308 sem avanço, teto do Instagram e tentativa sem token.

Sem rede: transportes e adaptadores falsos.
"""

from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import Engine, select, update
from sqlalchemy.orm import Session

from youchannel_engine.db.models import (
    Account,
    Base,
    Item,
    ItemMetadata,
    Publication,
    PublicationAttempt,
)
from youchannel_engine.db.session import create_sqlite_engine
from youchannel_engine.jobs.errors import TemporaryJobError
from youchannel_engine.jobs.worker import JobContext
from youchannel_engine.pipeline.transcribe.handler import criar_handler_transcrever
from youchannel_engine.pipeline.transcribe.types import Segment, TranscriptResult
from youchannel_engine.publishers.base import PedidoPublicacao, Retomada
from youchannel_engine.publishers.instagram import InstagramPublisher
from youchannel_engine.publishers.youtube import YouTubePublisher
from youchannel_engine.scheduler.dispatch import (
    ENFILEIRADA,
    FALHOU,
    criar_handler_publicacao,
)

AGORA = datetime(2026, 12, 15, 12, 0, tzinfo=UTC)
PEDIDO = PedidoPublicacao(titulo="t", descricao="d", tags=(), privacidade="private")


class _FilaFalsa:
    def mark_progress(self, job_id: int, progresso: int) -> None:
        return None

    def save_result(self, job_id: int, resultado: dict[str, object]) -> None:
        return None


@pytest.fixture
def banco(tmp_path: Path) -> Iterator[Engine]:
    engine = create_sqlite_engine(tmp_path / "d.db")
    Base.metadata.create_all(engine)
    yield engine
    engine.dispose()


def _item(engine: Engine, tmp_path: Path) -> int:
    with Session(engine) as session:
        item = Item(
            source_path=str(tmp_path / "bruto.mp4"),
            file_hash="c" * 64,
            state="importado",
            warnings=[],
            created_at=AGORA,
        )
        session.add(item)
        session.commit()
        return item.id


def test_r18_05_descarte_durante_a_transcricao_permanece(banco: Engine, tmp_path: Path) -> None:
    item_id = _item(banco, tmp_path)

    def transcritor(video: Path, language: str | None) -> TranscriptResult:
        with Session(banco) as session:
            session.execute(update(Item).where(Item.id == item_id).values(state="descartado"))
            session.commit()
        return TranscriptResult("pt", [Segment(0.0, 1.0, "oi", [])])

    ctx = JobContext(1, item_id, "transcrever", 0, None, _FilaFalsa())  # type: ignore[arg-type]
    criar_handler_transcrever(banco, transcritor)(ctx)

    with Session(banco) as session:
        item = session.get(Item, item_id)
        assert item is not None
        assert item.state == "descartado"


def test_r18_05_rn06_youtube_308_sem_avanco_nao_reenvia_sem_fim(tmp_path: Path) -> None:
    arquivo = tmp_path / "v.mp4"
    arquivo.write_bytes(b"0123456789")
    pedidos: list[str] = []

    def transporte(
        metodo: str, url: str, cabecalhos: dict[str, str], corpo: bytes, timeout: float
    ) -> tuple[int, dict[str, str], bytes]:
        pedidos.append(metodo)
        assert len(pedidos) < 20, "o mesmo bloco está sendo reenviado sem fim"
        if metodo == "POST":
            return 200, {"Location": "https://upload.invalid/sessao"}, b""
        return 308, {"Range": "bytes=0-3"}, b""

    with pytest.raises(TemporaryJobError):
        YouTubePublisher(transporte, chunk_bytes=4).upload("tok", PEDIDO, arquivo)
    assert len(pedidos) == 3  # abre a sessão, consulta e envia o bloco uma vez


def test_r18_05_rn06_reel_publicado_nao_espera_o_teto(tmp_path: Path) -> None:
    arquivo = tmp_path / "reel.mp4"
    arquivo.write_bytes(b"video")

    def transporte(
        metodo: str, url: str, cabecalhos: dict[str, str], corpo: bytes, timeout: float
    ) -> tuple[int, dict[str, str], bytes]:
        assert metodo == "GET", "nada deve ser reenviado nem republicado"
        if "me/accounts" in url:
            return 200, {}, b'{"data":[{"instagram_business_account":{"id":"1"}}]}'
        if "content_publishing_limit" in url:
            return 200, {}, b'{"data":[{"quota_usage":50,"config":{"quota_total":50}}]}'
        if "status_code" in url:
            return 200, {}, b'{"status_code":"PUBLISHED"}'
        return 200, {}, b'{"id":"999"}'

    for retomada in (Retomada(sessao="555"), Retomada(sessao_anterior="555")):
        resultado = InstagramPublisher(transporte).upload("tok", PEDIDO, arquivo, retomada)
        assert resultado.external_id == "999"


def _publicacao(engine: Engine, tmp_path: Path) -> int:
    item_id = _item(engine, tmp_path)
    with Session(engine) as session:
        conta = Account(
            network="tiktok", external_id="x", display_name="c", state="conectada", created_at=AGORA
        )
        meta = ItemMetadata(
            item_id=item_id,
            network="tiktok",
            title="t",
            description="d",
            hashtags=[],
            tags=[],
            adjusted=False,
            created_at=AGORA,
        )
        session.add_all([conta, meta])
        session.flush()
        publicacao = Publication(
            item_id=item_id,
            account_id=conta.id,
            metadata_id=meta.id,
            network="tiktok",
            state=ENFILEIRADA,
            created_at=AGORA,
            updated_at=AGORA,
        )
        session.add(publicacao)
        session.commit()
        return publicacao.id


@pytest.mark.parametrize(
    ("erro", "estado", "resultado", "codigo"),
    [
        (TemporaryJobError("sem token"), ENFILEIRADA, "erro_temporario", "sem_token"),
        (RuntimeError("cofre indisponível"), FALHOU, "erro", "RuntimeError"),
    ],
)
def test_r18_05_rf14_falha_ao_obter_o_token_registra_a_tentativa(
    banco: Engine, tmp_path: Path, erro: Exception, estado: str, resultado: str, codigo: str
) -> None:
    pid = _publicacao(banco, tmp_path)

    def token_de(conta: int) -> Any:
        raise erro

    ctx = JobContext(1, None, "publicar", 0, {"publication_id": pid}, _FilaFalsa())  # type: ignore[arg-type]
    with pytest.raises(type(erro)):
        criar_handler_publicacao(banco, {"tiktok": InstagramPublisher()}, token_de)(ctx)

    with Session(banco) as session:
        publicacao = session.get(Publication, pid)
        assert publicacao is not None and publicacao.state == estado
        tentativas = session.scalars(select(PublicationAttempt)).all()
        assert [(t.result, t.error_code, t.error_message) for t in tentativas] == [
            (resultado, codigo, str(erro))
        ]
