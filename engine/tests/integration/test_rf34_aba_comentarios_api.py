"""Rotas da aba Comentários (RF-34, F6-2-T04): análise do canal e por vídeo, e "Analisar agora".

Banco SQLite real. Sem chamada à rede; a análise é enfileirada e não roda aqui.
"""

from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from youchannel_engine.comments.analysis.job import KIND_ANALISAR_COMENTARIOS
from youchannel_engine.core.config import Settings
from youchannel_engine.db.migrate import migrate_database
from youchannel_engine.db.models import ClassificacaoDoComentario, Comentario, Job, TemaSugerido
from youchannel_engine.main import create_app

TOKEN = "token-de-teste-da-sessao"


@pytest.fixture
def app(tmp_path: Path) -> Iterator[FastAPI]:
    migrate_database(tmp_path / "dados")
    aplicacao = create_app(Settings(port=8765, session_token=TOKEN, data_dir=tmp_path / "dados"))
    with Session(aplicacao.state.engine) as session:
        textos = [
            (
                "vid01",
                "Pode fazer edição no celular?",
                "pedido_de_tema",
                datetime(2026, 12, 10, tzinfo=UTC),
            ),
            ("vid01", "Ficou ótimo", "elogio", datetime(2026, 12, 11, tzinfo=UTC)),
            ("vid01", "Muito chato o início", "critica", datetime(2026, 12, 12, tzinfo=UTC)),
            ("vid01", "Tem uma crítica sim", "critica", datetime(2026, 12, 13, tzinfo=UTC)),
            ("vid01", "Outra crítica", "critica", datetime(2026, 12, 14, tzinfo=UTC)),
            ("vid02", "Qual câmera?", "pergunta", datetime(2026, 11, 1, tzinfo=UTC)),
        ]
        for n, (video, texto, categoria, quando) in enumerate(textos, start=1):
            comentario = Comentario(
                rede="youtube",
                id_externo=f"Ugx-{n}",
                id_video_externo=video,
                texto=texto,
                publicado_em=quando,
                curtidas=0,
                coletado_em=datetime(2026, 12, 15, tzinfo=UTC),
            )
            session.add(comentario)
            session.flush()
            session.add(
                ClassificacaoDoComentario(
                    comentario_id=comentario.id, categoria=categoria, analisado_em=quando
                )
            )
        session.add(
            TemaSugerido(
                tema="edição no celular",
                mencoes=1,
                exemplos=["Pode fazer edição no celular?"],
                analisado_em=datetime(2026, 12, 16, tzinfo=UTC),
            )
        )
        session.commit()
    yield aplicacao
    aplicacao.state.engine.dispose()


def _cliente(app: FastAPI) -> TestClient:
    return TestClient(app, headers={"Authorization": f"Bearer {TOKEN}"})


def test_rf34_analise_do_canal_com_contagens_e_temas(app: FastAPI) -> None:
    corpo = _cliente(app).get("/api/v1/comentarios/analise").json()

    assert corpo["categorias"] == {"pedido_de_tema": 1, "elogio": 1, "critica": 3, "pergunta": 1}
    assert corpo["temas"][0]["tema"] == "edição no celular"
    assert corpo["ultima_coleta"] is not None
    assert corpo["ultima_analise"] is not None
    assert corpo["analise_semanal"] is True


def test_rf34_por_video_com_ate_tres_exemplos(app: FastAPI) -> None:
    corpo = _cliente(app).get("/api/v1/comentarios/analise").json()
    video = next(v for v in corpo["videos"] if v["video_id"] == "vid01")

    assert video["categorias"]["critica"] == 3
    assert len(video["exemplos"]["critica"]) == 3
    assert "Pode fazer edição no celular?" in video["exemplos"]["pedido_de_tema"]


def test_rf34_periodo_filtra_pela_data_de_publicacao(app: FastAPI) -> None:
    corpo = (
        _cliente(app)
        .get("/api/v1/comentarios/analise", params={"inicio": "2026-12-01", "fim": "2026-12-31"})
        .json()
    )

    assert corpo["categorias"] == {"pedido_de_tema": 1, "elogio": 1, "critica": 3}
    assert all(v["video_id"] != "vid02" for v in corpo["videos"])


def test_rf34_periodo_invertido_e_corrigido(app: FastAPI) -> None:
    corpo = (
        _cliente(app)
        .get("/api/v1/comentarios/analise", params={"inicio": "2026-12-31", "fim": "2026-12-01"})
        .json()
    )
    assert (corpo["inicio"], corpo["fim"]) == ("2026-12-01", "2026-12-31")


def test_rf34_analisar_agora_enfileira_a_analise(app: FastAPI) -> None:
    resposta = _cliente(app).post("/api/v1/comentarios/analisar")

    assert resposta.status_code == 202
    with Session(app.state.engine) as session:
        job = session.scalar(select(Job).where(Job.id == resposta.json()["job_id"]))
        assert job is not None
        assert job.kind == KIND_ANALISAR_COMENTARIOS


def test_rn18_resposta_sem_dados_do_autor(app: FastAPI) -> None:
    texto = _cliente(app).get("/api/v1/comentarios/analise").text
    assert "autor" not in texto and "author" not in texto and "username" not in texto
    assert "Ugx-" not in texto  # IDs externos dos comentários não saem do app
