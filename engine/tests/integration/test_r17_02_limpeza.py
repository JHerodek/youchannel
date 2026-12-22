"""R17-02: edição pendente e bruto compartilhado não são apagados pela limpeza (RF-21, RN-05)."""

from __future__ import annotations

import time
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from youchannel_engine.core.config import Settings
from youchannel_engine.db.migrate import migrate_database
from youchannel_engine.db.models import (
    Account,
    Derivative,
    Item,
    Job,
    Publication,
    Setting,
    Transcript,
)
from youchannel_engine.jobs.cleanup import SETTING_RAW_TO_TRASH, limpar_se_concluido
from youchannel_engine.jobs.worker import Worker
from youchannel_engine.main import create_app, handlers_do_pipeline
from youchannel_engine.pipeline.edit import handler_legendas

TOKEN = "token-de-teste-da-sessao"
AUTH = {"Authorization": f"Bearer {TOKEN}"}
AGORA = datetime(2026, 12, 16, 12, 0, tzinfo=UTC)
ETAPAS_SO_LEGENDAS = {
    "corte": False,
    "reenquadramento": False,
    "legendas": True,
    "quadros": False,
}
PENDENTES = ("na_fila", "em_execucao", "aguardando_quota", "pausado")
KINDS = ("cortar_silencios", "reenquadrar", "legendar", "gerar_thumbnails")


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    migrate_database(tmp_path / "dados")
    return Settings(port=8765, session_token=TOKEN, data_dir=tmp_path / "dados")


@pytest.fixture
def app(settings: Settings) -> Iterator[FastAPI]:
    aplicacao = create_app(settings)
    yield aplicacao
    aplicacao.state.engine.dispose()


@pytest.fixture(autouse=True)
def legendas_sem_ffmpeg(monkeypatch: pytest.MonkeyPatch) -> list[Path]:
    gerados: list[Path] = []

    def falsa(_origem: Path, _blocos: Any, destino: Path, *_resto: Any) -> None:
        destino.write_bytes(b"legendado")
        gerados.append(destino)

    monkeypatch.setattr(handler_legendas, "queima_legendas", falsa)
    return gerados


def _item(app: FastAPI, bruto: Path, estado: str = "agendado") -> int:
    bruto.write_bytes(b"bruto")
    with Session(app.state.engine) as session:
        item = Item(source_path=str(bruto), file_hash="h", state=estado, created_at=AGORA)
        session.add(item)
        session.flush()
        palavras = [{"text": "olá", "start": 0.0, "end": 0.5}]
        session.add(
            Transcript(
                item_id=item.id,
                language="pt",
                text="olá",
                segments=[{"start": 0.0, "end": 0.5, "text": "olá", "words": palavras}],
            )
        )
        session.commit()
        return item.id


def _publicacao(app: FastAPI, item_id: int, rede: str, estado: str) -> int:
    with Session(app.state.engine) as session:
        conta = session.scalar(select(Account).where(Account.network == rede))
        if conta is None:
            conta = Account(
                network=rede,
                display_name=rede,
                external_id=f"ext-{rede}",
                state="conectada",
                created_at=AGORA,
            )
            session.add(conta)
            session.flush()
        quando = datetime.now(UTC) + timedelta(days=30)
        publicacao = Publication(
            item_id=item_id,
            account_id=conta.id,
            network=rede,
            state=estado,
            scheduled_for=quando,
            created_at=AGORA,
            updated_at=AGORA,
        )
        session.add(publicacao)
        session.commit()
        return publicacao.id


def _derivado(app: FastAPI, item_id: int, caminho: Path) -> None:
    caminho.write_bytes(b"corte")
    with Session(app.state.engine) as session:
        session.add(Derivative(item_id=item_id, kind="corte", path=str(caminho)))
        session.commit()


def _liga_lixeira(app: FastAPI) -> None:
    with Session(app.state.engine) as session:
        session.add(Setting(key=SETTING_RAW_TO_TRASH, value="1"))
        session.commit()


def _estado(app: FastAPI, item_id: int) -> str:
    with Session(app.state.engine) as session:
        item = session.get(Item, item_id)
        assert item is not None
        return item.state


def _derivados(app: FastAPI, item_id: int) -> list[str]:
    with Session(app.state.engine) as session:
        linhas = session.scalars(select(Derivative).where(Derivative.item_id == item_id))
        return [linha.kind for linha in linhas]


def _jobs_pendentes(app: FastAPI, item_id: int) -> list[Job]:
    with Session(app.state.engine) as session:
        return list(
            session.scalars(select(Job).where(Job.item_id == item_id, Job.state.in_(PENDENTES)))
        )


def _espera_a_cadeia(app: FastAPI, item_id: int) -> None:
    limite = time.monotonic() + 30
    while time.monotonic() < limite:
        if not _jobs_pendentes(app, item_id) and _estado(app, item_id) == "concluido":
            return
        time.sleep(0.1)


def _liga_legendas_e_cancela_o_tiktok(app: FastAPI, item_id: int) -> None:
    _publicacao(app, item_id, "youtube", "publicado")
    tiktok = _publicacao(app, item_id, "tiktok", "agendado")
    client = TestClient(app)
    resposta = client.put(
        f"/api/v1/videos/{item_id}/etapas",
        json={"etapas": ETAPAS_SO_LEGENDAS},
        headers=AUTH,
    )
    assert resposta.status_code == 200
    resposta = client.post(f"/api/v1/publications/{tiktok}/cancelar", headers=AUTH)
    assert resposta.status_code == 200


def test_rf21_limpeza_nao_roda_com_edicao_pendente(app: FastAPI, tmp_path: Path) -> None:
    item_id = _item(app, tmp_path / "bruto.mp4")
    corte = tmp_path / "corte.mp4"
    _derivado(app, item_id, corte)
    _liga_lixeira(app)

    _liga_legendas_e_cancela_o_tiktok(app, item_id)

    assert corte.exists()
    assert (tmp_path / "bruto.mp4").exists()
    assert _estado(app, item_id) == "agendado"


def test_rf21_fim_da_cadeia_limpa_sem_derivado_orfao(
    app: FastAPI, tmp_path: Path, legendas_sem_ffmpeg: list[Path]
) -> None:
    item_id = _item(app, tmp_path / "bruto.mp4")
    corte = tmp_path / "dados" / "derivados" / "corte.mp4"  # onde o motor grava (R18-03)
    corte.parent.mkdir(parents=True, exist_ok=True)
    _derivado(app, item_id, corte)
    _liga_legendas_e_cancela_o_tiktok(app, item_id)

    with TestClient(app):
        _espera_a_cadeia(app, item_id)

    assert legendas_sem_ffmpeg, "a edição rodou até o fim antes da limpeza"
    assert _estado(app, item_id) == "concluido"
    assert _derivados(app, item_id) == []
    assert not corte.exists()
    assert not legendas_sem_ffmpeg[0].exists()


def test_rf21_cancelar_o_ultimo_job_de_edicao_roda_a_limpeza(app: FastAPI, tmp_path: Path) -> None:
    item_id = _item(app, tmp_path / "bruto.mp4")
    corte = tmp_path / "corte.mp4"
    _derivado(app, item_id, corte)
    _liga_legendas_e_cancela_o_tiktok(app, item_id)
    (job,) = _jobs_pendentes(app, item_id)

    resposta = TestClient(app).post(f"/api/v1/jobs/{job.id}/cancelar", headers=AUTH)

    assert resposta.status_code == 200
    assert _estado(app, item_id) == "concluido"
    assert not corte.exists()


def test_rf21_descartado_com_edicao_pendente_limpa_no_fim(app: FastAPI, tmp_path: Path) -> None:
    item_id = _item(app, tmp_path / "bruto.mp4", estado="aprovado")
    corte = tmp_path / "corte.mp4"
    _derivado(app, item_id, corte)
    _publicacao(app, item_id, "youtube", "publicado")
    client = TestClient(app)
    client.put(
        f"/api/v1/videos/{item_id}/etapas", json={"etapas": ETAPAS_SO_LEGENDAS}, headers=AUTH
    )
    resposta = client.post(f"/api/v1/videos/{item_id}/descartar", headers=AUTH)
    assert resposta.status_code == 200
    assert corte.exists()

    with TestClient(app):
        limite = time.monotonic() + 30
        while time.monotonic() < limite and corte.exists():
            time.sleep(0.1)

    assert not corte.exists()
    assert _derivados(app, item_id) == []
    assert _estado(app, item_id) == "descartado"


@pytest.mark.parametrize("estado", ["concluido", "descartado"])
@pytest.mark.parametrize(
    "kind", ["cortar_silencios", "reenquadrar", "legendar", "gerar_thumbnails"]
)
def test_rf21_handler_de_edicao_nao_gera_nada_em_item_encerrado(
    app: FastAPI, settings: Settings, tmp_path: Path, estado: str, kind: str
) -> None:
    item_id = _item(app, tmp_path / "bruto.mp4", estado=estado)
    with Session(app.state.engine) as session:
        item = session.get(Item, item_id)
        assert item is not None
        item.etapas = {"corte": True, "reenquadramento": True, "legendas": True, "quadros": True}
        session.commit()
    fila = app.state.queue
    job_id = fila.enqueue(item_id, kind)
    tipos = handlers_do_pipeline(settings, app.state.engine, fila)

    Worker(fila, tipos, kinds=(kind,)).process_next()

    with Session(app.state.engine) as session:
        job = session.get(Job, job_id)
        assert job is not None
        assert job.state == "concluido"
        assert job.result is not None
        assert job.result["motivo"] == "item encerrado"
    assert _derivados(app, item_id) == []


@pytest.mark.parametrize("estado", ["concluido", "descartado"])
def test_rf21_repetir_edicao_de_item_encerrado_e_recusado(
    app: FastAPI, tmp_path: Path, estado: str
) -> None:
    item_id = _item(app, tmp_path / "bruto.mp4", estado=estado)
    fila = app.state.queue
    job_id = fila.enqueue(item_id, "legendar")
    fila.cancel(job_id)

    resposta = TestClient(app).post(f"/api/v1/jobs/{job_id}/repetir", headers=AUTH)

    assert resposta.status_code == 409
    assert estado in resposta.json()["detail"]
    with Session(app.state.engine) as session:
        job = session.get(Job, job_id)
        assert job is not None
        assert job.state == "cancelado"


def test_rn05_bruto_compartilhado_nao_vai_para_a_lixeira(app: FastAPI, tmp_path: Path) -> None:
    bruto = tmp_path / "bruto.mp4"
    item_a = _item(app, bruto)
    item_b = _item(app, bruto)
    _publicacao(app, item_a, "youtube", "publicado")
    publicacao_b = _publicacao(app, item_b, "youtube", "agendado")
    _liga_lixeira(app)
    lixeira: list[Path] = []

    assert limpar_se_concluido(app.state.engine, item_a, lixeira=lixeira.append) is True

    assert lixeira == []
    assert _estado(app, item_a) == "concluido"

    # O último item que usa o bruto é quem o manda para a Lixeira.
    with Session(app.state.engine) as session:
        publicacao = session.get(Publication, publicacao_b)
        assert publicacao is not None
        publicacao.state = "publicado"
        session.commit()

    assert limpar_se_concluido(app.state.engine, item_b, lixeira=lixeira.append) is True

    assert lixeira == [bruto]


@pytest.mark.parametrize(("estado_do_job", "limpa"), [("em_execucao", False), ("na_fila", True)])
def test_rf21_quadros_so_seguram_a_limpeza_em_execucao(
    app: FastAPI, tmp_path: Path, estado_do_job: str, limpa: bool
) -> None:
    item_id = _item(app, tmp_path / "bruto.mp4")
    _publicacao(app, item_id, "youtube", "publicado")
    fila = app.state.queue
    fila.enqueue(item_id, "gerar_thumbnails")
    if estado_do_job == "em_execucao":
        assert fila.claim_next() is not None

    assert limpar_se_concluido(app.state.engine, item_id) is limpa
