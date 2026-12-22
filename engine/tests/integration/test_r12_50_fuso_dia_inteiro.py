"""R12-50: trocar o fuso das Configurações mantém a data dos compromissos de dia inteiro."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import event
from sqlalchemy.orm import Session

from youchannel_engine import settings_store
from youchannel_engine.core.config import Settings
from youchannel_engine.db.migrate import migrate_database
from youchannel_engine.db.models import Appointment
from youchannel_engine.main import create_app

TOKEN = "token-de-teste-da-sessao"


@pytest.fixture
def app(tmp_path: Path) -> Iterator[FastAPI]:
    migrate_database(tmp_path / "dados")
    aplicacao = create_app(Settings(port=8765, session_token=TOKEN, data_dir=tmp_path / "dados"))
    yield aplicacao
    aplicacao.state.engine.dispose()


def _cliente(app: FastAPI) -> TestClient:
    return TestClient(app, headers={"Authorization": f"Bearer {TOKEN}"})


def _criar(cliente: TestClient, inicio: str, fim: str, *, dia_inteiro: bool) -> int:
    resposta = cliente.post(
        "/api/v1/appointments",
        json={
            "kind": "prazo",
            "title": "Entrega",
            "all_day": dia_inteiro,
            "starts_at": inicio,
            "ends_at": fim,
        },
    )
    assert resposta.status_code == 201
    return int(resposta.json()["id"])


def _datas(app: FastAPI, ident: int) -> tuple[datetime, datetime]:
    with Session(app.state.engine) as session:
        compromisso = session.get(Appointment, ident)
        assert compromisso is not None
        return compromisso.starts_at, compromisso.ends_at


def _meia_noite(dia: int, fuso: str) -> datetime:
    return datetime(2027, 1, dia, tzinfo=ZoneInfo(fuso)).astimezone(UTC)


@pytest.mark.parametrize("novo", ["America/Los_Angeles", "Asia/Tokyo"])
def test_r12_50_dia_inteiro_mantem_a_data_no_fuso_novo(app: FastAPI, novo: str) -> None:
    cliente = _cliente(app)
    # Dias 14 e 15/01 inteiros em São Paulo (padrão).
    inteiro = _criar(cliente, "2027-01-14T03:00:00Z", "2027-01-16T03:00:00Z", dia_inteiro=True)
    com_hora = _criar(cliente, "2027-01-14T17:00:00Z", "2027-01-14T18:00:00Z", dia_inteiro=False)
    antes = _datas(app, com_hora)

    assert cliente.put("/api/v1/settings", json={"timezone": novo}).status_code == 200

    assert _datas(app, inteiro) == (_meia_noite(14, novo), _meia_noite(16, novo))
    assert _datas(app, com_hora) == antes


def test_r12_50_fuso_e_compromissos_na_mesma_transacao(app: FastAPI) -> None:
    cliente = _cliente(app)
    inteiro = _criar(cliente, "2027-01-14T03:00:00Z", "2027-01-15T03:00:00Z", dia_inteiro=True)
    antes = _datas(app, inteiro)

    def falhar(*_: object) -> None:
        raise RuntimeError("falha na gravação")

    event.listen(Appointment, "before_update", falhar)
    try:
        with pytest.raises(RuntimeError):
            settings_store.gravar(app.state.engine, {"timezone": "Asia/Tokyo"})
    finally:
        event.remove(Appointment, "before_update", falhar)

    assert settings_store.valor(app.state.engine, "timezone") == "America/Sao_Paulo"
    assert _datas(app, inteiro) == antes
