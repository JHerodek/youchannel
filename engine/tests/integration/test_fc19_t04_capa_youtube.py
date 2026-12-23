"""FC19-T04 (R19-V6): a capa escolhida na Revisão vai ao YouTube na publicação (RF-20).

Sem rede: o adaptador real do YouTube com um transporte que devolve respostas gravadas.
"""

from __future__ import annotations

import logging
from collections.abc import Iterator, Mapping
from datetime import UTC, datetime
from pathlib import Path

import pytest
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from youchannel_engine.db.models import (
    Account,
    Base,
    Derivative,
    Item,
    ItemMetadata,
    Publication,
)
from youchannel_engine.db.session import create_sqlite_engine
from youchannel_engine.jobs.worker import JobContext
from youchannel_engine.pipeline.thumbnails.escolha import escolhe_miniatura
from youchannel_engine.publishers.youtube import YouTubePublisher
from youchannel_engine.scheduler.dispatch import (
    ENFILEIRADA,
    PUBLICADO,
    criar_handler_publicacao,
)

GRAVADAS = Path(__file__).parents[1] / "contract" / "youtube"
AGORA = datetime(2026, 12, 15, 12, 0, tzinfo=UTC)
VIDEO_ID = "c0ntr4tVid01"

Resposta = tuple[int, Mapping[str, str], bytes]


class _FilaFalsa:
    def mark_progress(self, job_id: int, progresso: int) -> None:
        return None

    def save_result(self, job_id: int, resultado: dict[str, object]) -> None:
        return None


class _Transporte:
    """Upload aceito de primeira; `thumbnails.set` responde o que o teste pedir."""

    def __init__(self, resposta_da_capa: Resposta | None = None) -> None:
        self.capas: list[tuple[str, bytes]] = []
        self._resposta_da_capa = resposta_da_capa or (
            200,
            {},
            (GRAVADAS / "capa_ok.json").read_bytes(),
        )

    def __call__(
        self, metodo: str, url: str, cabecalhos: dict[str, str], corpo: bytes, timeout: float
    ) -> Resposta:
        if metodo == "GET" and "processingDetails" in url:
            return 200, {}, (GRAVADAS / "status_video.json").read_bytes()
        if "thumbnails/set" in url:
            self.capas.append((url, bytes(corpo)))
            return self._resposta_da_capa
        if metodo == "POST":
            return 200, {"Location": "https://upload.example/sessao-1"}, b""
        if cabecalhos["Content-Range"].startswith("bytes */"):
            return 308, {}, b""
        return 200, {}, (GRAVADAS / "recurso_video.json").read_bytes()


@pytest.fixture
def banco(tmp_path: Path) -> Iterator[Engine]:
    engine = create_sqlite_engine(tmp_path / "d.db")
    Base.metadata.create_all(engine)
    yield engine
    engine.dispose()


def _cenario(engine: Engine, tmp_path: Path) -> tuple[int, int, int]:
    """Item com bruto, um quadro e a capa gerados. Devolve (publicação, item, id do quadro)."""
    bruto = tmp_path / "bruto.mp4"
    bruto.write_bytes(bytes(2048))
    (tmp_path / "quadro-1.jpg").write_bytes(b"\xff\xd8\xff-quadro")
    (tmp_path / "capa.jpg").write_bytes(b"\xff\xd8\xff-capa")
    with Session(engine) as session:
        conta = Account(
            network="youtube", display_name="Canal", external_id="UC1", state="conectada"
        )
        item = Item(
            source_path=str(bruto),
            file_hash="c" * 64,
            state="importado",
            warnings=[],
            created_at=AGORA,
        )
        session.add_all([conta, item])
        session.flush()
        quadro = Derivative(item_id=item.id, kind="thumbnail", path=str(tmp_path / "quadro-1.jpg"))
        capa = Derivative(item_id=item.id, kind="capa", path=str(tmp_path / "capa.jpg"))
        meta = ItemMetadata(
            item_id=item.id, network="youtube", title="t", description="d", hashtags=[], tags=[]
        )
        session.add_all([quadro, capa, meta])
        session.flush()
        publicacao = Publication(
            item_id=item.id,
            account_id=conta.id,
            network="youtube",
            metadata_id=meta.id,
            state=ENFILEIRADA,
        )
        session.add(publicacao)
        session.commit()
        return publicacao.id, item.id, quadro.id


def _escolhe(engine: Engine, item_id: int, derivado_id: int) -> None:
    with Session(engine) as session:
        escolhe_miniatura(session, item_id, derivado_id)


def _publica(engine: Engine, transporte: _Transporte, publicacao_id: int, item_id: int) -> None:
    handler = criar_handler_publicacao(
        engine, {"youtube": YouTubePublisher(transporte)}, lambda _conta: "token-de-teste"
    )
    payload = {"publication_id": publicacao_id}
    handler(JobContext(1, item_id, "publicar", 0, payload, _FilaFalsa()))  # type: ignore[arg-type]


def _estado(engine: Engine, publicacao_id: int) -> str:
    with Session(engine) as session:
        publicacao = session.get(Publication, publicacao_id)
        assert publicacao is not None
        return publicacao.state


def test_rf20_publicacao_envia_a_capa_escolhida(banco: Engine, tmp_path: Path) -> None:
    publicacao_id, item_id, quadro_id = _cenario(banco, tmp_path)
    _escolhe(banco, item_id, quadro_id)
    transporte = _Transporte()

    _publica(banco, transporte, publicacao_id, item_id)

    assert len(transporte.capas) == 1
    url, corpo = transporte.capas[0]
    assert f"videoId={VIDEO_ID}" in url
    assert corpo == b"\xff\xd8\xff-quadro"
    assert _estado(banco, publicacao_id) == PUBLICADO


def test_rf20_sem_escolha_nao_envia_capa(banco: Engine, tmp_path: Path) -> None:
    publicacao_id, item_id, _quadro_id = _cenario(banco, tmp_path)
    transporte = _Transporte()

    _publica(banco, transporte, publicacao_id, item_id)

    assert transporte.capas == []
    assert _estado(banco, publicacao_id) == PUBLICADO


def test_rf20_falha_na_capa_nao_derruba_a_publicacao(
    banco: Engine, tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    publicacao_id, item_id, quadro_id = _cenario(banco, tmp_path)
    _escolhe(banco, item_id, quadro_id)
    transporte = _Transporte((403, {}, (GRAVADAS / "erro_quota.json").read_bytes()))

    with caplog.at_level(logging.WARNING):
        _publica(banco, transporte, publicacao_id, item_id)

    assert len(transporte.capas) == 1
    assert _estado(banco, publicacao_id) == PUBLICADO
    assert "thumbnail not sent" in caplog.text
