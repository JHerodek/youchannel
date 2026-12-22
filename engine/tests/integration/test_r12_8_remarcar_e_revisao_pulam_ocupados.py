"""R12-8: "Remarcar para o próximo pico" e a sugestão da Revisão pulam picos ocupados (D5)."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from youchannel_engine.core.config import Settings
from youchannel_engine.db.migrate import migrate_database
from youchannel_engine.db.models import Account, CrosspostRule, Item, Publication
from youchannel_engine.main import create_app
from youchannel_engine.scheduler import peaks

TOKEN = "token-de-teste-da-sessao"
AUTH = {"Authorization": f"Bearer {TOKEN}"}
FUSO = "America/Sao_Paulo"
SEMANA = timedelta(weeks=1)


@pytest.fixture
def app(tmp_path: Path) -> Iterator[FastAPI]:
    migrate_database(tmp_path / "dados")
    aplicacao = create_app(Settings(port=8765, session_token=TOKEN, data_dir=tmp_path / "dados"))
    yield aplicacao
    aplicacao.state.engine.dispose()


def _proximo_domingo(app: FastAPI) -> datetime:
    """Único pico padrão do YouTube: domingo 10:00 no fuso padrão."""
    pico = peaks.proximo_pico(app.state.engine, "youtube", datetime.now(UTC), FUSO)
    assert pico is not None
    return pico


def _conta(app: FastAPI, rede: str = "youtube") -> int:
    with Session(app.state.engine) as session:
        conta = Account(
            network=rede, display_name=rede, external_id=f"id-{rede}", state="conectada"
        )
        session.add(conta)
        session.commit()
        return conta.id


def _publicacao(
    app: FastAPI, conta: int, estado: str, horario: datetime, rede: str = "youtube"
) -> int:
    with Session(app.state.engine) as session:
        indice = session.query(Item).count()
        item = Item(
            source_path=f"{indice}.mp4",
            file_hash=str(indice),
            state="aprovado",
            created_at=datetime.now(UTC),
        )
        session.add(item)
        session.flush()
        publicacao = Publication(
            item_id=item.id,
            account_id=conta,
            network=rede,
            state=estado,
            scheduled_for=horario,
            created_at=datetime.now(UTC),
            updated_at=datetime.now(UTC),
        )
        session.add(publicacao)
        session.commit()
        return publicacao.id


def _remarca(app: FastAPI, publicacao: int) -> datetime:
    resposta = TestClient(app).post(
        f"/api/v1/publications/{publicacao}/remarcar-proximo-pico", headers=AUTH
    )
    assert resposta.status_code == 200
    return _utc(resposta.json()["scheduled_for"])


def _sugestao(app: FastAPI, rede: str = "youtube") -> datetime:
    resposta = TestClient(app).get(f"/api/v1/peaks/{rede}/proximo", headers=AUTH)
    assert resposta.status_code == 200
    return _utc(resposta.json()["momento_utc"])


def _utc(texto: str) -> datetime:
    momento = datetime.fromisoformat(texto)
    return momento.replace(tzinfo=UTC) if momento.tzinfo is None else momento.astimezone(UTC)


def _atrasada() -> datetime:
    return datetime.now(UTC) - timedelta(days=1)


def test_r12_8_remarcar_nao_escolhe_pico_ocupado_da_conta(app: FastAPI) -> None:
    conta = _conta(app)
    domingo = _proximo_domingo(app)
    _publicacao(app, conta, "agendado", domingo)
    atrasada = _publicacao(app, conta, "atrasado", _atrasada())

    assert _remarca(app, atrasada) == domingo + SEMANA


def test_r12_8_atrasadas_remarcadas_juntas_nao_caem_no_mesmo_horario(app: FastAPI) -> None:
    conta = _conta(app)
    domingo = _proximo_domingo(app)
    atrasadas = [_publicacao(app, conta, "atrasado", _atrasada()) for _ in range(3)]

    assert [_remarca(app, p) for p in atrasadas] == [domingo + n * SEMANA for n in range(3)]


def test_r12_8_remarcar_nao_conta_a_propria_publicacao_como_ocupada(app: FastAPI) -> None:
    conta = _conta(app)
    domingo = _proximo_domingo(app)
    publicacao = _publicacao(app, conta, "agendado", domingo)

    assert _remarca(app, publicacao) == domingo


def test_r12_8_sugestao_da_revisao_nao_e_pico_ocupado(app: FastAPI) -> None:
    conta = _conta(app)
    domingo = _proximo_domingo(app)
    _publicacao(app, conta, "agendado", domingo)

    assert _sugestao(app) == domingo + SEMANA


def test_r12_8_sugestao_olha_as_outras_redes_da_regra_com_base_na_primeira(app: FastAPI) -> None:
    _conta(app)
    instagram = _conta(app, "instagram")
    domingo = _proximo_domingo(app)
    with Session(app.state.engine) as session:
        session.add(
            CrosspostRule(name="duas", networks=["youtube", "instagram"], interval_minutes=60)
        )
        session.commit()
    # Base da sugestão é a média dos picos das duas redes, como no modo automático (R12-11).
    reels = peaks.proximo_pico(app.state.engine, "instagram", datetime.now(UTC), FUSO)
    assert reels is not None
    media = domingo + (reels - domingo) / 2
    _publicacao(app, instagram, "agendado", media + timedelta(hours=1), "instagram")

    assert _sugestao(app) == peaks.proximo_pico(app.state.engine, "youtube", media, FUSO)


def test_r12_8_horario_explicito_do_usuario_continua_o_escolhido(app: FastAPI) -> None:
    conta = _conta(app)
    domingo = _proximo_domingo(app)
    _publicacao(app, conta, "agendado", domingo)
    outra = _publicacao(app, conta, "atrasado", _atrasada())

    resposta = TestClient(app).post(
        f"/api/v1/publications/{outra}/reagendar",
        json={"scheduled_for": domingo.isoformat()},
        headers=AUTH,
    )

    assert resposta.status_code == 200
    assert _utc(resposta.json()["scheduled_for"]) == domingo


def test_r12_8_horario_passado_continua_recusado(app: FastAPI) -> None:
    publicacao = _publicacao(app, _conta(app), "atrasado", _atrasada())

    resposta = TestClient(app).post(
        f"/api/v1/publications/{publicacao}/reagendar",
        json={"scheduled_for": _atrasada().isoformat()},
        headers=AUTH,
    )

    assert resposta.status_code == 422
    assert resposta.json()["detail"] == "o horário escolhido já passou"
