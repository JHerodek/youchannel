"""Sugestões de pico a partir das métricas do canal (RF-28, F5-T07)."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from youchannel_engine import settings_store
from youchannel_engine.core.config import Settings
from youchannel_engine.db.migrate import migrate_database
from youchannel_engine.db.models import (
    Account,
    Item,
    ItemMetadata,
    MetricaDaPublicacao,
    Publication,
)
from youchannel_engine.main import create_app
from youchannel_engine.scheduler import peaks, sugestoes

TOKEN = "token-de-teste-da-sessao"
ANTIGA = datetime(2026, 12, 15, 9, 0, tzinfo=UTC)
QUINTA_18H = (3, 18)  # quinta-feira, 18:00 (0 = segunda)


@pytest.fixture
def app(tmp_path: Path) -> Iterator[FastAPI]:
    migrate_database(tmp_path / "dados")
    aplicacao = create_app(Settings(port=8765, session_token=TOKEN, data_dir=tmp_path / "dados"))
    yield aplicacao
    aplicacao.state.engine.dispose()


def _fuso(engine: Engine) -> ZoneInfo:
    return ZoneInfo(settings_store.valor(engine, "timezone") or "UTC")


def _semear(engine: Engine, indice: int, dia: int, hora: int, views: float) -> None:
    """Uma publicação do YouTube publicada no dia e hora locais, com uma coleta de métricas."""
    base = datetime(2026, 12, 14, 0, 0, tzinfo=ZoneInfo("UTC"))  # segunda-feira
    dia_local = base.replace(day=14 + dia, hour=hora, tzinfo=_fuso(engine))
    with Session(engine) as session:
        item = Item(
            source_path=f"v{indice}.mp4",
            file_hash=f"hash{indice}".ljust(64, "0"),
            state="pronto",
            warnings=[],
            created_at=ANTIGA,
        )
        session.add(item)
        session.flush()
        conta = Account(
            network="youtube",
            display_name="Conta",
            external_id=f"ext-{indice}",
            state="conectada",
            created_at=ANTIGA,
        )
        session.add(conta)
        session.flush()
        meta = ItemMetadata(
            item_id=item.id,
            network="youtube",
            title=f"Vídeo {indice}",
            description="d",
            hashtags=[],
            tags=[],
            adjusted=False,
            created_at=ANTIGA,
        )
        session.add(meta)
        session.flush()
        publicacao = Publication(
            item_id=item.id,
            account_id=conta.id,
            network="youtube",
            state="publicado",
            external_id=f"vid{indice:08d}",
            metadata_id=meta.id,
            scheduled_for=dia_local.astimezone(UTC),
            created_at=ANTIGA,
            updated_at=ANTIGA,
        )
        session.add(publicacao)
        session.flush()
        session.add(
            MetricaDaPublicacao(
                publication_id=publicacao.id,
                inicio=date(2026, 12, 1),
                fim=date(2026, 12, 14),
                coletado_em=ANTIGA,
                valores={"views": views},
            )
        )
        session.commit()


def _semear_canal(engine: Engine) -> None:
    """Quinta 18h com média de 1000; outros horários com média de 100. Média do canal: 400."""
    indice = 0
    for _ in range(3):
        indice += 1
        _semear(engine, indice, dia=3, hora=18, views=1000)
    for dia in (0, 1):
        for _ in range(3):
            indice += 1
            _semear(engine, indice, dia=dia, hora=9, views=100)


def test_rf28_sugere_pico(app: FastAPI) -> None:
    engine = app.state.engine
    _semear_canal(engine)
    cliente = TestClient(app, headers={"Authorization": f"Bearer {TOKEN}"})

    resposta = cliente.get("/api/v1/sugestoes-pico")

    assert resposta.status_code == 200
    itens = resposta.json()["itens"]
    assert len(itens) == 1
    assert (itens[0]["dia"], itens[0]["hora"]) == QUINTA_18H
    assert itens[0]["amostras"] == 3
    assert itens[0]["media_slot"] == pytest.approx(1000)
    assert itens[0]["media_canal"] == pytest.approx(400)
    # RF-28: sugerir não muda a tabela de picos.
    assert QUINTA_18H not in peaks.janelas_para_horas(peaks.ler_janelas(engine, "youtube"))


def test_rf28_aceitar_grava_o_pico(app: FastAPI) -> None:
    engine = app.state.engine
    _semear_canal(engine)
    cliente = TestClient(app, headers={"Authorization": f"Bearer {TOKEN}"})
    sugestao_id = cliente.get("/api/v1/sugestoes-pico").json()["itens"][0]["id"]

    resposta = cliente.post(f"/api/v1/sugestoes-pico/{sugestao_id}/aceitar")

    assert resposta.status_code == 200
    assert QUINTA_18H in peaks.janelas_para_horas(peaks.ler_janelas(engine, "youtube"))
    assert cliente.get("/api/v1/sugestoes-pico").json()["itens"] == []
    # Uma decisão não muda depois.
    assert cliente.post(f"/api/v1/sugestoes-pico/{sugestao_id}/recusar").status_code == 409


def test_rf28_recusar_nao_mexe_na_tabela_e_nao_volta(app: FastAPI) -> None:
    engine = app.state.engine
    _semear_canal(engine)
    cliente = TestClient(app, headers={"Authorization": f"Bearer {TOKEN}"})
    sugestao_id = cliente.get("/api/v1/sugestoes-pico").json()["itens"][0]["id"]

    resposta = cliente.post(f"/api/v1/sugestoes-pico/{sugestao_id}/recusar")

    assert resposta.status_code == 200
    assert QUINTA_18H not in peaks.janelas_para_horas(peaks.ler_janelas(engine, "youtube"))
    assert cliente.get("/api/v1/sugestoes-pico").json()["itens"] == []


def test_rf28_sugestao_inexistente_devolve_404(app: FastAPI) -> None:
    cliente = TestClient(app, headers={"Authorization": f"Bearer {TOKEN}"})
    assert cliente.post("/api/v1/sugestoes-pico/999/aceitar").status_code == 404


def test_rf28_sem_amostras_suficientes_nao_sugere(app: FastAPI) -> None:
    engine = app.state.engine
    _semear(engine, 1, dia=3, hora=18, views=1000)
    _semear(engine, 2, dia=3, hora=18, views=1000)  # só duas amostras no horário
    _semear(engine, 3, dia=0, hora=9, views=10)
    cliente = TestClient(app, headers={"Authorization": f"Bearer {TOKEN}"})
    assert cliente.get("/api/v1/sugestoes-pico").json()["itens"] == []


def test_rf28_criterio_puro_exige_o_dobro_da_media_do_canal() -> None:
    # 3 amostras a 790 e 9 a 100: média do canal = (2370 + 900) / 12 = 272,5; 790 >= 2 × 272,5
    amostras = [sugestoes.Amostra(dia=3, hora=18, visualizacoes=790) for _ in range(3)]
    amostras += [sugestoes.Amostra(dia=0, hora=9, visualizacoes=100) for _ in range(9)]
    assert [(s.dia, s.hora) for s in sugestoes.sugerir(amostras)] == [(3, 18)]
    # 3 amostras a 290: média do canal = (870 + 900) / 12 = 147,5; 290 < 2 × 147,5 = 295
    fracas = [sugestoes.Amostra(dia=3, hora=18, visualizacoes=290) for _ in range(3)]
    fracas += [sugestoes.Amostra(dia=0, hora=9, visualizacoes=100) for _ in range(9)]
    assert sugestoes.sugerir(fracas) == []
