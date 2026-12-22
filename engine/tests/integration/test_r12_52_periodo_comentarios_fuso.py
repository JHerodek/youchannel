"""R12-52 (RN-09, RF-34): o período dos comentários é cortado no fuso das Configurações."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from youchannel_engine import settings_store
from youchannel_engine.core.config import Settings
from youchannel_engine.db.migrate import migrate_database
from youchannel_engine.db.models import ClassificacaoDoComentario, Comentario
from youchannel_engine.main import create_app

TOKEN = "token-de-teste-da-sessao"

# Horários em UTC ao redor do dia 21/12/2026.
COMENTARIOS = {
    "noite-de-20": datetime(2026, 12, 21, 2, 0, tzinfo=UTC),  # 20/12 23:00 em São Paulo
    "noite-de-21": datetime(2026, 12, 22, 1, 0, tzinfo=UTC),  # 21/12 22:00 em São Paulo
    "tarde-de-21": datetime(2026, 12, 21, 16, 0, tzinfo=UTC),  # 21/12 13:00 em São Paulo
}


@pytest.fixture
def app(tmp_path: Path) -> Iterator[FastAPI]:
    migrate_database(tmp_path / "dados")
    aplicacao = create_app(Settings(port=8765, session_token=TOKEN, data_dir=tmp_path / "dados"))
    with Session(aplicacao.state.engine) as session:
        for n, (texto, quando) in enumerate(COMENTARIOS.items(), start=1):
            comentario = Comentario(
                rede="youtube",
                id_externo=f"Ugx-{n}",
                id_video_externo="vid01",
                texto=texto,
                publicado_em=quando,
                curtidas=0,
                coletado_em=quando,
            )
            session.add(comentario)
            session.flush()
            session.add(
                ClassificacaoDoComentario(
                    comentario_id=comentario.id, categoria="elogio", analisado_em=quando
                )
            )
        session.commit()
    yield aplicacao
    aplicacao.state.engine.dispose()


def _textos(app: FastAPI, **periodo: str) -> set[str]:
    cliente = TestClient(app, headers={"Authorization": f"Bearer {TOKEN}"})
    corpo = cliente.get("/api/v1/comentarios/analise", params=periodo).json()
    return {t for v in corpo["videos"] for lista in v["exemplos"].values() for t in lista}


def test_r12_52_rn09_fim_inclui_o_dia_inteiro_no_fuso_padrao(app: FastAPI) -> None:
    assert _textos(app, inicio="2026-12-21", fim="2026-12-21") == {
        "noite-de-21",
        "tarde-de-21",
    }
    assert _textos(app, fim="2026-12-20") == {"noite-de-20"}
    assert _textos(app, inicio="2026-12-22") == set()


def test_r12_52_rn09_periodo_segue_o_fuso_das_configuracoes(app: FastAPI) -> None:
    settings_store.gravar(app.state.engine, {"timezone": "Asia/Tokyo"})

    # Em Tóquio: 11:00 de 21/12, 01:00 de 22/12 e 10:00 de 22/12.
    assert _textos(app, inicio="2026-12-21", fim="2026-12-21") == {"noite-de-20"}
    assert _textos(app, inicio="2026-12-22", fim="2026-12-22") == {
        "tarde-de-21",
        "noite-de-21",
    }
