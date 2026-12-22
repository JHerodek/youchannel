"""Publicações agendadas na API (RF-13): listar com filtros, reagendar e cancelar."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from youchannel_engine.api.v1 import publicacoes
from youchannel_engine.core.config import Settings
from youchannel_engine.db.migrate import migrate_database
from youchannel_engine.db.models import (
    Account,
    Derivative,
    Item,
    ItemMetadata,
    Job,
    Publication,
    PublicationAttempt,
)
from youchannel_engine.jobs.queue import JobQueue
from youchannel_engine.jobs.worker import JobContext
from youchannel_engine.main import create_app
from youchannel_engine.publishers.base import ResultadoEnvio
from youchannel_engine.scheduler.dispatch import criar_handler_publicacao

TOKEN = "token-de-teste-da-sessao"
AUTH = {"Authorization": f"Bearer {TOKEN}"}
AMANHA = datetime(2026, 12, 17, 15, 0, tzinfo=UTC)


@pytest.fixture(autouse=True)
def _relogio_dos_cenarios(monkeypatch: pytest.MonkeyPatch) -> None:
    """R11-7: as datas fixas daqui são futuras em relação a este relógio."""
    monkeypatch.setattr(publicacoes, "_agora", lambda: datetime(2026, 12, 14, tzinfo=UTC))


@pytest.fixture
def app(tmp_path: Path) -> Iterator[FastAPI]:
    dados = tmp_path / "dados"
    migrate_database(dados)
    aplicacao = create_app(Settings(port=8765, session_token=TOKEN, data_dir=dados))
    yield aplicacao
    aplicacao.state.engine.dispose()


def _semeia(app: FastAPI, estados: list[tuple[str, str]]) -> list[int]:
    """Cria um item, uma conta por rede e uma publicação por (rede, estado)."""
    ids: list[int] = []
    with Session(app.state.engine) as session:
        item = Item(source_path="a.mp4", file_hash="abc", state="importado", created_at=AMANHA)
        session.add(item)
        session.flush()
        contas: dict[str, int] = {}
        for rede, _ in estados:
            if rede not in contas:
                conta = Account(
                    network=rede, display_name=rede, external_id=f"id-{rede}", state="conectada"
                )
                session.add(conta)
                session.flush()
                contas[rede] = conta.id
        for rede, estado in estados:
            publicacao = Publication(
                item_id=item.id,
                account_id=contas[rede],
                network=rede,
                state=estado,
                scheduled_for=AMANHA,
                created_at=AMANHA,
                updated_at=AMANHA,
            )
            session.add(publicacao)
            session.flush()
            ids.append(publicacao.id)
        session.commit()
    return ids


def test_rf13_lista_com_filtros(app: FastAPI) -> None:
    _semeia(app, [("youtube", "agendado"), ("instagram", "agendado"), ("youtube", "publicado")])
    cliente = TestClient(app)

    todas = cliente.get("/api/v1/publications", headers=AUTH).json()
    so_youtube = cliente.get("/api/v1/publications?network=youtube", headers=AUTH).json()
    agendadas = cliente.get("/api/v1/publications?state=agendado", headers=AUTH).json()

    assert todas["total"] == 3
    assert so_youtube["total"] == 2
    assert {p["network"] for p in so_youtube["items"]} == {"youtube"}
    assert agendadas["total"] == 2


def test_rf16_resumo_traz_nome_do_item(app: FastAPI) -> None:
    """RF-16: a notificação mostra o item; o resumo traz o nome do arquivo de origem."""
    _semeia(app, [("youtube", "falhou")])
    cliente = TestClient(app)

    corpo = cliente.get("/api/v1/publications", headers=AUTH).json()

    assert corpo["items"][0]["item_name"] == "a.mp4"


def test_rf13_reagenda_e_grava_em_utc(app: FastAPI) -> None:
    (publicacao_id,) = _semeia(app, [("tiktok", "agendado")])
    novo = datetime(2026, 12, 18, 14, 0, tzinfo=timezone(timedelta(hours=-3)))

    resposta = TestClient(app).post(
        f"/api/v1/publications/{publicacao_id}/reagendar",
        json={"scheduled_for": novo.isoformat()},
        headers=AUTH,
    )

    assert resposta.status_code == 200
    assert resposta.json()["scheduled_for"].startswith("2026-12-18T17:00:00")


def test_rf13_reagendar_sem_fuso_recusado(app: FastAPI) -> None:
    (publicacao_id,) = _semeia(app, [("tiktok", "agendado")])

    resposta = TestClient(app).post(
        f"/api/v1/publications/{publicacao_id}/reagendar",
        json={"scheduled_for": "2026-12-18T14:00:00"},
        headers=AUTH,
    )

    assert resposta.status_code == 422


def test_rf13_cancela_agendada_e_recusa_publicada(app: FastAPI) -> None:
    agendada, publicada = _semeia(app, [("youtube", "agendado"), ("youtube", "publicado")])
    cliente = TestClient(app)

    assert (
        cliente.post(f"/api/v1/publications/{agendada}/cancelar", headers=AUTH).json()["state"]
        == "cancelado"
    )
    recusada = cliente.post(f"/api/v1/publications/{publicada}/cancelar", headers=AUTH)
    assert recusada.status_code == 409


def test_rf13_reagendar_publicada_recusado_sem_mudar(app: FastAPI) -> None:
    (publicacao_id,) = _semeia(app, [("youtube", "publicado")])
    cliente = TestClient(app)

    resposta = cliente.post(
        f"/api/v1/publications/{publicacao_id}/reagendar",
        json={"scheduled_for": "2026-12-20T10:00:00Z"},
        headers=AUTH,
    )

    assert resposta.status_code == 409
    depois = cliente.get("/api/v1/publications?state=publicado", headers=AUTH).json()
    assert depois["items"][0]["scheduled_for"].startswith("2026-12-17T15:00:00")


def test_rf13_publicacao_inexistente_404(app: FastAPI) -> None:
    assert (
        TestClient(app).post("/api/v1/publications/999/cancelar", headers=AUTH).status_code == 404
    )


def test_rf14_historico_tentativas_na_api(app: FastAPI) -> None:
    """RF-14: o detalhe traz as tentativas em ordem e o job de envio da publicação."""
    (publicacao_id,) = _semeia(app, [("youtube", "falhou")])
    with Session(app.state.engine) as session:
        session.add_all(
            [
                PublicationAttempt(
                    publication_id=publicacao_id,
                    started_at=AMANHA,
                    finished_at=AMANHA,
                    result="aguardando_quota",
                    error_code="quota",
                    error_message="cota diária excedida",
                ),
                PublicationAttempt(
                    publication_id=publicacao_id,
                    started_at=AMANHA,
                    finished_at=None,
                    result="publicado",
                ),
                Job(
                    kind="publicar",
                    state="falhou",
                    payload={"publication_id": publicacao_id},
                    attempts=3,
                    error="rede recusou",
                    created_at=AMANHA,
                    updated_at=AMANHA,
                ),
                Job(
                    kind="publicar",
                    state="concluido",
                    payload={"publication_id": publicacao_id + 99},
                    attempts=1,
                    created_at=AMANHA,
                    updated_at=AMANHA,
                ),
            ]
        )
        session.commit()

    corpo = TestClient(app).get(f"/api/v1/publications/{publicacao_id}", headers=AUTH).json()

    assert corpo["account_name"] == "youtube"
    assert [t["result"] for t in corpo["attempts"]] == ["aguardando_quota", "publicado"]
    assert corpo["attempts"][0]["error_message"] == "cota diária excedida"
    assert corpo["jobs"] == [
        {"id": corpo["jobs"][0]["id"], "state": "falhou", "attempts": 3, "error": "rede recusou"}
    ]
    assert TestClient(app).get("/api/v1/publications/999", headers=AUTH).status_code == 404


class _AdaptadorEspiao:
    """Adaptador de teste: conta as chamadas; Instagram/TikTok não têm `schedule` (RF-15)."""

    def __init__(self, rede: str) -> None:
        self.rede = rede
        self.chamadas: list[str] = []

    def upload(self, token: str, pedido: object, arquivo: Path, retomada: object = None) -> object:
        self.chamadas.append("upload")
        return ResultadoEnvio("vid1")

    def schedule(
        self,
        token: str,
        pedido: object,
        arquivo: Path,
        publicar_em: datetime,
        retomada: object = None,
    ) -> object:
        self.chamadas.append("schedule")
        if self.rede != "youtube":
            raise NotImplementedError("agendamento nativo só no YouTube")
        return ResultadoEnvio("vid-nativo")


@pytest.mark.parametrize("rede", ["youtube", "instagram", "tiktok"])
def test_rf13_reagendar_em_quota_cancela_o_job_antigo(
    app: FastAPI, tmp_path: Path, rede: str
) -> None:
    """R1-L5: reagendar tira o job de quota antigo da fila; o envio só sai no novo horário."""
    [publicacao_id] = _semeia(app, [(rede, "aguardando_quota")])
    horario_antigo = datetime(2026, 12, 15, 10, 0, tzinfo=UTC)
    novo_horario = datetime(2026, 12, 20, 10, 0, tzinfo=UTC)
    engine = app.state.engine
    with Session(engine) as session:
        pub = session.get(Publication, publicacao_id)
        assert pub is not None
        arquivo = tmp_path / "v.mp4"
        arquivo.write_bytes(b"v")
        derivado = Derivative(
            item_id=pub.item_id, kind="9x16", path=str(arquivo), params=None, created_at=AMANHA
        )
        meta = ItemMetadata(
            item_id=pub.item_id,
            network=rede,
            title="t",
            description="d",
            hashtags=[],
            tags=[],
            adjusted=False,
            created_at=AMANHA,
        )
        session.add_all([derivado, meta])
        session.flush()
        pub.derivative_id = derivado.id
        pub.metadata_id = meta.id
        pub.scheduled_for = horario_antigo
        item_id = pub.item_id
        session.commit()
    fila = JobQueue(engine)
    job_antigo = fila.enqueue(
        item_id, "publicar", {"publication_id": publicacao_id, "atraso_s": 0}, now=horario_antigo
    )
    fila.claim_next(now=horario_antigo)
    fila.wait_quota(job_antigo, "quota", retry_at=horario_antigo, now=horario_antigo)

    resposta = TestClient(app).post(
        f"/api/v1/publications/{publicacao_id}/reagendar",
        headers=AUTH,
        json={"scheduled_for": novo_horario.isoformat()},
    )
    assert resposta.status_code == 200

    espiao = _AdaptadorEspiao(rede)
    handler = criar_handler_publicacao(engine, {rede: espiao}, lambda _rede: "token")  # type: ignore[dict-item]
    # O worker chega no horário antigo: não pode haver job para rodar.
    reservado = fila.claim_next(now=horario_antigo + timedelta(minutes=1))
    if reservado is not None:
        handler(
            JobContext(
                job_id=reservado.id,
                item_id=reservado.item_id,
                kind=reservado.kind,
                attempts=reservado.attempts,
                payload=reservado.payload,
                _queue=fila,
            )
        )
    assert espiao.chamadas == []
    with Session(engine) as session:
        antigo = session.get(Job, job_antigo)
        pub = session.get(Publication, publicacao_id)
        assert antigo is not None and antigo.state == "cancelado"
        assert pub is not None and pub.state == "agendado"


def test_fc1_t10_publicar_agora_agenda_para_agora(app: FastAPI) -> None:
    """R1-L10: "Publicar agora" deixa a publicação agendada para agora e o despacho cria o job."""
    from youchannel_engine.scheduler.dispatch import enfileira_vencidas

    [publicacao_id] = _semeia(app, [("instagram", "atrasado")])
    antes = datetime.now(UTC)

    resposta = TestClient(app).post(
        f"/api/v1/publications/{publicacao_id}/publicar-agora", headers=AUTH
    )

    assert resposta.status_code == 200
    corpo = resposta.json()
    assert corpo["state"] == "agendado"
    quando = datetime.fromisoformat(corpo["scheduled_for"]).replace(tzinfo=UTC)
    assert antes - timedelta(seconds=1) <= quando <= datetime.now(UTC) + timedelta(seconds=1)
    enfileiradas = enfileira_vencidas(
        app.state.engine, JobQueue(app.state.engine), datetime.now(UTC)
    )
    assert enfileiradas == [publicacao_id]
    with Session(app.state.engine) as session:
        jobs = session.query(Job).filter(Job.kind == "publicar").all()
        assert [(j.payload or {}).get("publication_id") for j in jobs] == [publicacao_id]


def test_fc1_t10_publicar_agora_em_quota_cancela_job_e_recusa_publicada(app: FastAPI) -> None:
    [em_quota, publicada] = _semeia(app, [("tiktok", "aguardando_quota"), ("youtube", "publicado")])
    with Session(app.state.engine) as session:
        pub = session.get(Publication, em_quota)
        assert pub is not None
        item_id = pub.item_id
    fila = JobQueue(app.state.engine)
    job = fila.enqueue(item_id, "publicar", {"publication_id": em_quota, "atraso_s": 0}, now=AMANHA)
    cliente = TestClient(app)

    assert (
        cliente.post(f"/api/v1/publications/{publicada}/publicar-agora", headers=AUTH).status_code
        == 409
    )
    assert (
        cliente.post(f"/api/v1/publications/{em_quota}/publicar-agora", headers=AUTH).status_code
        == 200
    )
    with Session(app.state.engine) as session:
        antigo = session.get(Job, job)
        assert antigo is not None and antigo.state == "cancelado"


def test_fc1_t10_publicar_agora_com_envio_em_andamento_409(app: FastAPI) -> None:
    [publicacao_id] = _semeia(app, [("tiktok", "agendado")])
    with Session(app.state.engine) as session:
        pub = session.get(Publication, publicacao_id)
        assert pub is not None
        item_id = pub.item_id
    fila = JobQueue(app.state.engine)
    fila.enqueue(item_id, "publicar", {"publication_id": publicacao_id}, now=AMANHA)
    fila.claim_next(now=AMANHA)

    resposta = TestClient(app).post(
        f"/api/v1/publications/{publicacao_id}/publicar-agora", headers=AUTH
    )

    assert resposta.status_code == 409


def test_fc1_t10_remarcar_usa_o_proximo_pico(app: FastAPI, monkeypatch: pytest.MonkeyPatch) -> None:
    """R1-L10: "Remarcar para o próximo pico" usa o cálculo de pico da rede da publicação."""
    from youchannel_engine.scheduler import peaks

    [publicacao_id] = _semeia(app, [("tiktok", "atrasado")])
    pico = datetime(2026, 12, 22, 21, 0, tzinfo=UTC)
    chamadas: list[str] = []

    def falso(engine: object, rede: str, agora: datetime, fuso: str) -> datetime:
        chamadas.append(rede)
        return pico

    monkeypatch.setattr(peaks, "proximo_pico", falso)

    resposta = TestClient(app).post(
        f"/api/v1/publications/{publicacao_id}/remarcar-proximo-pico", headers=AUTH
    )

    assert resposta.status_code == 200
    assert chamadas == ["tiktok"]
    assert resposta.json()["state"] == "agendado"
    assert resposta.json()["scheduled_for"].startswith("2026-12-22T21:00:00")


def test_fc1_t10_remarcar_sem_pico_409_sem_mudar(
    app: FastAPI, monkeypatch: pytest.MonkeyPatch
) -> None:
    from youchannel_engine.scheduler import peaks

    [publicacao_id] = _semeia(app, [("tiktok", "atrasado")])
    monkeypatch.setattr(peaks, "proximo_pico", lambda *_a, **_k: None)

    resposta = TestClient(app).post(
        f"/api/v1/publications/{publicacao_id}/remarcar-proximo-pico", headers=AUTH
    )

    assert resposta.status_code == 409
    with Session(app.state.engine) as session:
        pub = session.get(Publication, publicacao_id)
        assert pub is not None and pub.state == "atrasado"


@pytest.mark.parametrize("estado", ["agendado", "atrasado", "aguardando_quota"])
def test_fc1_t26_reagendar_com_job_em_execucao_devolve_409(app: FastAPI, estado: str) -> None:
    """R1-L5: job `publicar` em execução não é cancelado; reagendar dá 409 sem mudar nada."""
    [publicacao_id] = _semeia(app, [("youtube", estado)])
    engine = app.state.engine
    with Session(engine) as session:
        pub = session.get(Publication, publicacao_id)
        assert pub is not None
        item_id = pub.item_id
    fila = JobQueue(engine)
    job_id = fila.enqueue(
        item_id, "publicar", {"publication_id": publicacao_id, "atraso_s": 0}, now=AMANHA
    )
    assert fila.claim_next(now=AMANHA) is not None

    resposta = TestClient(app).post(
        f"/api/v1/publications/{publicacao_id}/reagendar",
        headers=AUTH,
        json={"scheduled_for": datetime(2026, 12, 20, 10, 0, tzinfo=UTC).isoformat()},
    )

    assert resposta.status_code == 409
    with Session(engine) as session:
        job = session.get(Job, job_id)
        pub = session.get(Publication, publicacao_id)
        assert job is not None and job.state == "em_execucao"
        assert pub is not None and pub.state == estado
        assert pub.scheduled_for is not None
        assert pub.scheduled_for.replace(tzinfo=UTC) == AMANHA


def test_fc2_t04_cancelar_a_ultima_pendente_limpa_e_conclui_o_item(
    app: FastAPI, tmp_path: Path
) -> None:
    """RF-21, RN-05: cancelar a última publicação pendente dispara a limpeza do item."""
    youtube_id, tiktok_id = _semeia(app, [("youtube", "publicado"), ("tiktok", "agendado")])
    derivado = tmp_path / "corte.mp4"
    derivado.write_bytes(b"corte")
    with Session(app.state.engine) as session:
        publicacao = session.get(Publication, youtube_id)
        assert publicacao is not None
        item_id = publicacao.item_id
        session.add(Derivative(item_id=item_id, kind="corte", path=str(derivado)))
        session.commit()

    resposta = TestClient(app).post(f"/api/v1/publications/{tiktok_id}/cancelar", headers=AUTH)

    assert resposta.status_code == 200
    assert not derivado.exists()
    with Session(app.state.engine) as session:
        item = session.get(Item, item_id)
        assert item is not None
        assert item.state == "concluido"


@pytest.mark.parametrize("rota", ["reagendar", "publicar-agora"])
def test_fc2_t03_publicacao_falhou_pode_ser_reagendada(app: FastAPI, rota: str) -> None:
    """R2-A3: `falhou` não é estado final; reagendar volta a publicação para `agendado`."""
    [publicacao_id] = _semeia(app, [("instagram", "falhou")])
    novo = datetime(2026, 12, 20, 10, 0, tzinfo=UTC)

    resposta = TestClient(app).post(
        f"/api/v1/publications/{publicacao_id}/{rota}",
        headers=AUTH,
        json={"scheduled_for": novo.isoformat()} if rota == "reagendar" else None,
    )

    assert resposta.status_code == 200
    assert resposta.json()["state"] == "agendado"


def test_fc2_t03_publicacao_falhou_pode_ser_cancelada(app: FastAPI) -> None:
    [publicacao_id] = _semeia(app, [("instagram", "falhou")])

    resposta = TestClient(app).post(f"/api/v1/publications/{publicacao_id}/cancelar", headers=AUTH)

    assert resposta.status_code == 200
    assert resposta.json()["state"] == "cancelado"


def test_fc2_t03_repetir_o_job_falho_publica_a_publicacao_falhou(
    app: FastAPI, tmp_path: Path
) -> None:
    """R2-A3: "Repetir" na Fila recoloca o job; o handler aceita a publicação em `falhou`."""
    [publicacao_id] = _semeia(app, [("tiktok", "falhou")])
    engine = app.state.engine
    arquivo = tmp_path / "v.mp4"
    arquivo.write_bytes(b"v")
    with Session(engine) as session:
        pub = session.get(Publication, publicacao_id)
        assert pub is not None
        derivado = Derivative(
            item_id=pub.item_id, kind="9x16", path=str(arquivo), params=None, created_at=AMANHA
        )
        meta = ItemMetadata(
            item_id=pub.item_id,
            network="tiktok",
            title="t",
            description="d",
            hashtags=[],
            tags=[],
            adjusted=False,
            created_at=AMANHA,
        )
        session.add_all([derivado, meta])
        session.flush()
        pub.derivative_id = derivado.id
        pub.metadata_id = meta.id
        pub.scheduled_for = datetime.now(UTC) - timedelta(minutes=5)  # dentro da RN-07
        item_id = pub.item_id
        session.commit()
    fila = JobQueue(engine)
    job_id = fila.enqueue(
        item_id, "publicar", {"publication_id": publicacao_id, "atraso_s": 0}, now=AMANHA
    )
    fila.claim_next(now=AMANHA)
    fila.fail_definitive(job_id, "erro", now=AMANHA)
    resposta = TestClient(app).post(f"/api/v1/jobs/{job_id}/repetir", headers=AUTH)
    assert resposta.status_code == 200

    espiao = _AdaptadorEspiao("tiktok")
    handler = criar_handler_publicacao(engine, {"tiktok": espiao}, lambda _rede: "token")  # type: ignore[dict-item]
    reservado = fila.claim_next(now=datetime.now(UTC) + timedelta(minutes=1))
    assert reservado is not None
    handler(
        JobContext(
            job_id=reservado.id,
            item_id=reservado.item_id,
            kind=reservado.kind,
            attempts=reservado.attempts,
            payload=reservado.payload,
            _queue=fila,
        )
    )

    assert espiao.chamadas == ["upload"]
    with Session(engine) as session:
        pub = session.get(Publication, publicacao_id)
        assert pub is not None and pub.state == "publicado"


def test_fc3_t01_repetir_job_antigo_nao_publica_antes_do_horario(
    app: FastAPI, tmp_path: Path
) -> None:
    """R3-A1: reagendar uma publicação `falhou` e repetir o job antigo não antecipa o envio."""
    [publicacao_id] = _semeia(app, [("tiktok", "falhou")])
    engine = app.state.engine
    arquivo = tmp_path / "v.mp4"
    arquivo.write_bytes(b"v")
    with Session(engine) as session:
        pub = session.get(Publication, publicacao_id)
        assert pub is not None
        derivado = Derivative(
            item_id=pub.item_id, kind="9x16", path=str(arquivo), params=None, created_at=AMANHA
        )
        meta = ItemMetadata(
            item_id=pub.item_id,
            network="tiktok",
            title="t",
            description="d",
            hashtags=[],
            tags=[],
            adjusted=False,
            created_at=AMANHA,
        )
        session.add_all([derivado, meta])
        session.flush()
        pub.derivative_id = derivado.id
        pub.metadata_id = meta.id
        item_id = pub.item_id
        session.commit()
    fila = JobQueue(engine)
    job_id = fila.enqueue(
        item_id, "publicar", {"publication_id": publicacao_id, "atraso_s": 0}, now=AMANHA
    )
    fila.claim_next(now=AMANHA)
    fila.fail_definitive(job_id, "erro", now=AMANHA)
    cliente = TestClient(app)
    novo = datetime.now(UTC) + timedelta(days=7)
    reagendou = cliente.post(
        f"/api/v1/publications/{publicacao_id}/reagendar",
        json={"scheduled_for": novo.isoformat()},
        headers=AUTH,
    )
    assert reagendou.status_code == 200
    assert cliente.post(f"/api/v1/jobs/{job_id}/repetir", headers=AUTH).status_code == 200

    espiao = _AdaptadorEspiao("tiktok")
    handler = criar_handler_publicacao(engine, {"tiktok": espiao}, lambda _rede: "token")  # type: ignore[dict-item]
    reservado = fila.claim_next(now=datetime.now(UTC) + timedelta(minutes=1))
    assert reservado is not None
    handler(
        JobContext(
            job_id=reservado.id,
            item_id=reservado.item_id,
            kind=reservado.kind,
            attempts=reservado.attempts,
            payload=reservado.payload,
            _queue=fila,
        )
    )

    assert espiao.chamadas == []
    with Session(engine) as session:
        pub = session.get(Publication, publicacao_id)
        assert pub is not None and pub.state == "agendado"


@pytest.mark.parametrize("estado", ["enfileirada", "aguardando_quota"])
def test_fc3_t07_cancelar_o_job_publicar_cancela_a_publicacao(app: FastAPI, estado: str) -> None:
    """R3-A2: cancelar o job `publicar` na Fila não deixa a publicação presa sem job."""
    [publicacao_id] = _semeia(app, [("tiktok", estado)])
    engine = app.state.engine
    with Session(engine) as session:
        item_id = session.get(Publication, publicacao_id).item_id  # type: ignore[union-attr]
    job_id = JobQueue(engine).enqueue(
        item_id, "publicar", {"publication_id": publicacao_id}, now=AMANHA
    )

    resposta = TestClient(app).post(f"/api/v1/jobs/{job_id}/cancelar", headers=AUTH)

    assert resposta.status_code == 200
    assert resposta.json()["state"] == "cancelado"
    with Session(engine) as session:
        publicacao = session.get(Publication, publicacao_id)
        assert publicacao is not None
        assert publicacao.state == "cancelado"


def test_fc4_t04_reagendar_descarta_a_sessao_de_upload_antiga(app: FastAPI) -> None:
    """R4-B4: a sessão retomável do YouTube carrega o `publishAt` antigo; reagendar a descarta."""
    (pid,) = _semeia(app, [("youtube", "falhou")])
    with Session(app.state.engine) as session:
        publicacao = session.get(Publication, pid)
        assert publicacao is not None
        publicacao.upload_url = "https://upload.example/sessao-antiga"
        session.commit()

    resposta = TestClient(app).post(
        f"/api/v1/publications/{pid}/reagendar",
        json={"scheduled_for": datetime(2026, 12, 20, 10, 0, tzinfo=UTC).isoformat()},
        headers=AUTH,
    )

    assert resposta.status_code == 200
    with Session(app.state.engine) as session:
        publicacao = session.get(Publication, pid)
        assert publicacao is not None
        assert publicacao.upload_url is None


def test_fc4_t10_cancelar_nao_sobrescreve_estado_que_mudou_no_meio(
    app: FastAPI, monkeypatch: pytest.MonkeyPatch
) -> None:
    """R4-B7: o tique move a publicação para `publicando` entre a leitura e o cancelar."""
    from youchannel_engine.api.v1 import publicacoes

    [publicacao_id] = _semeia(app, [("youtube", "agendado")])
    original = publicacoes._publicacao

    def le_e_perde_a_corrida(session: Session, identificador: int) -> Publication:
        lida = original(session, identificador)
        estado_lido = lida.state  # ainda `agendado` na sessão da rota
        with Session(app.state.engine) as outra:
            outra_pub = outra.get(Publication, identificador)
            assert outra_pub is not None
            outra_pub.state = "publicando"
            outra.commit()
        assert estado_lido == "agendado"
        return lida

    monkeypatch.setattr(publicacoes, "_publicacao", le_e_perde_a_corrida)

    resposta = TestClient(app).post(f"/api/v1/publications/{publicacao_id}/cancelar", headers=AUTH)

    assert resposta.status_code == 409
    with Session(app.state.engine) as session:
        publicacao = session.get(Publication, publicacao_id)
        assert publicacao is not None
        assert publicacao.state == "publicando"
