"""Rotas de revisão `/api/v1/videos/{id}/...` (F2-4-T03b, RF-05, RN-03, RN-04)."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from youchannel_engine.core.config import Settings
from youchannel_engine.db.migrate import migrate_database
from youchannel_engine.db.models import (
    Account,
    CrosspostRule,
    Derivative,
    Item,
    ItemMetadata,
    Job,
    Publication,
    Transcript,
)
from youchannel_engine.main import create_app
from youchannel_engine.scheduler.dispatch import enfileira_vencidas

TOKEN = "token-de-teste-da-sessao"
AUTH = {"Authorization": f"Bearer {TOKEN}"}
T0 = datetime(2026, 12, 15, 12, 0, tzinfo=UTC)


@pytest.fixture
def app(tmp_path: Path) -> Iterator[FastAPI]:
    migrate_database(tmp_path / "dados")
    aplicacao = create_app(Settings(port=8765, session_token=TOKEN, data_dir=tmp_path / "dados"))
    yield aplicacao
    aplicacao.state.engine.dispose()


@pytest.fixture
def client(app: FastAPI) -> TestClient:
    # Sem `with`: sem workers, nada muda o banco durante o teste.
    return TestClient(app)


def _item_em_revisao(app: FastAPI, *, com_metadados: bool = True) -> int:
    with Session(app.state.engine) as session:
        item = Item(
            source_path="/videos/aula.mp4", file_hash="h", state="transcrito", created_at=T0
        )
        session.add(item)
        session.flush()
        session.add(
            Transcript(
                item_id=item.id, language="pt", text="texto da aula", segments=[], created_at=T0
            )
        )
        if com_metadados:
            session.add(
                ItemMetadata(
                    item_id=item.id,
                    network="youtube",
                    title="Título original",
                    description="Descrição original",
                    hashtags=["#aula"],
                    tags=["aula"],
                    adjusted=False,
                    created_at=T0,
                )
            )
        session.commit()
        return item.id


def _corpo(titulo: str = "Título editado") -> dict[str, object]:
    return {
        "title": titulo,
        "description": "Descrição editada",
        "hashtags": ["#aula"],
        "tags": ["aula", "dica"],
    }


def _em_uma_hora() -> str:
    return (datetime.now(UTC) + timedelta(hours=1)).isoformat()


def test_rf05_revisao_devolve_transcricao_metadados_e_limites(
    client: TestClient, app: FastAPI
) -> None:
    video = _item_em_revisao(app)
    resposta = client.get(f"/api/v1/videos/{video}/revisao", headers=AUTH)
    assert resposta.status_code == 200
    corpo = resposta.json()
    assert corpo["transcript"] == {"language": "pt", "text": "texto da aula"}
    [youtube] = corpo["metadata"]
    assert (youtube["network"], youtube["title"]) == ("youtube", "Título original")
    assert youtube["limits"]["title_max"] == 100
    assert corpo["item"]["state"] == "transcrito"


def test_rf05_revisao_de_item_inexistente_responde_404(client: TestClient) -> None:
    assert client.get("/api/v1/videos/999/revisao", headers=AUTH).status_code == 404


def test_rf05_editar_e_aprovar_grava_titulo_e_horario(client: TestClient, app: FastAPI) -> None:
    video = _item_em_revisao(app)
    editado = client.put(f"/api/v1/videos/{video}/metadados/youtube", json=_corpo(), headers=AUTH)
    assert editado.status_code == 200
    assert editado.json()["metadata"][0]["title"] == "Título editado"

    horario = _em_uma_hora()
    aprovado = client.post(
        f"/api/v1/videos/{video}/aprovar", json={"scheduled_for": horario}, headers=AUTH
    )
    assert aprovado.status_code == 200
    item = aprovado.json()["item"]
    assert item["state"] == "aprovado"
    assert item["approved_at"] is not None
    assert datetime.fromisoformat(item["scheduled_for"]) == datetime.fromisoformat(horario)
    with Session(app.state.engine) as session:
        titulo = session.scalars(select(ItemMetadata.title)).one()
    assert titulo == "Título editado"


def test_fc2_t07_revisao_expoe_limite_de_hashtags_e_medida_utf16(
    client: TestClient, app: FastAPI
) -> None:
    video = _item_em_revisao(app)
    [youtube] = client.get(f"/api/v1/videos/{video}/revisao", headers=AUTH).json()["metadata"]
    assert youtube["limits"]["hashtags_max"] == 60
    assert youtube["limits"]["description_utf16"] is False


def test_fc3_t03_revisao_expoe_as_redes_da_regra_na_ordem_da_regra(
    client: TestClient, app: FastAPI
) -> None:
    video = _item_em_revisao(app)
    corpo = client.get(f"/api/v1/videos/{video}/revisao", headers=AUTH).json()
    assert corpo["rule_networks"] == ["youtube"]


def test_rn04_edicao_acima_do_limite_e_recusada(client: TestClient, app: FastAPI) -> None:
    video = _item_em_revisao(app)
    resposta = client.put(
        f"/api/v1/videos/{video}/metadados/youtube", json=_corpo("x" * 101), headers=AUTH
    )
    assert resposta.status_code == 422
    assert "100" in resposta.json()["detail"]
    with Session(app.state.engine) as session:
        assert session.scalars(select(ItemMetadata.title)).one() == "Título original"


def test_rn03_sem_aprovacao_nao_agenda(client: TestClient, app: FastAPI) -> None:
    video = _item_em_revisao(app)
    client.put(f"/api/v1/videos/{video}/metadados/youtube", json=_corpo(), headers=AUTH)
    depois = datetime.now(UTC) + timedelta(days=30)
    assert enfileira_vencidas(app.state.engine, app.state.queue, depois) == []
    with Session(app.state.engine) as session:
        assert session.scalar(select(func.count()).select_from(Publication)) == 0
        assert session.scalars(select(Job).where(Job.kind == "publicar")).first() is None
        assert session.get(Item, video).state == "transcrito"  # type: ignore[union-attr]


def test_rn03_aprovar_sem_conta_nao_cria_publicacao(client: TestClient, app: FastAPI) -> None:
    video = _item_em_revisao(app)
    client.post(
        f"/api/v1/videos/{video}/aprovar", json={"scheduled_for": _em_uma_hora()}, headers=AUTH
    )
    with Session(app.state.engine) as session:
        assert session.scalar(select(func.count()).select_from(Publication)) == 0


def test_fc1_t25_aprovar_sem_conta_avisa_a_rede(client: TestClient, app: FastAPI) -> None:
    video = _item_em_revisao(app)
    resposta = client.post(
        f"/api/v1/videos/{video}/aprovar", json={"scheduled_for": _em_uma_hora()}, headers=AUTH
    )
    assert resposta.status_code == 200
    corpo = resposta.json()
    assert corpo["item"]["state"] == "aprovado"
    assert corpo["networks_without_account"] == ["youtube"]
    with Session(app.state.engine) as session:
        assert session.scalar(select(func.count()).select_from(Publication)) == 0


def test_fc1_t25_aprovar_com_conta_nao_avisa(client: TestClient, app: FastAPI) -> None:
    video = _item_em_revisao(app)
    with Session(app.state.engine) as session:
        session.add(
            Account(
                network="youtube",
                display_name="Canal",
                external_id="c1",
                state="conectada",
                created_at=T0,
            )
        )
        session.commit()
    resposta = client.post(
        f"/api/v1/videos/{video}/aprovar", json={"scheduled_for": _em_uma_hora()}, headers=AUTH
    )
    assert resposta.json()["networks_without_account"] == []


def test_aprovar_com_horario_passado_responde_422(client: TestClient, app: FastAPI) -> None:
    video = _item_em_revisao(app)
    passado = (datetime.now(UTC) - timedelta(hours=1)).isoformat()
    resposta = client.post(
        f"/api/v1/videos/{video}/aprovar", json={"scheduled_for": passado}, headers=AUTH
    )
    assert resposta.status_code == 422


def test_aprovar_horario_sem_fuso_responde_422(client: TestClient, app: FastAPI) -> None:
    video = _item_em_revisao(app)
    resposta = client.post(
        f"/api/v1/videos/{video}/aprovar",
        json={"scheduled_for": "2030-01-01T10:00:00"},
        headers=AUTH,
    )
    assert resposta.status_code == 422


def test_aprovar_sem_metadados_responde_409(client: TestClient, app: FastAPI) -> None:
    video = _item_em_revisao(app, com_metadados=False)
    resposta = client.post(
        f"/api/v1/videos/{video}/aprovar", json={"scheduled_for": _em_uma_hora()}, headers=AUTH
    )
    assert resposta.status_code == 409


def test_aprovar_duas_vezes_e_editar_depois_respondem_409(client: TestClient, app: FastAPI) -> None:
    video = _item_em_revisao(app)
    corpo = {"scheduled_for": _em_uma_hora()}
    assert (
        client.post(f"/api/v1/videos/{video}/aprovar", json=corpo, headers=AUTH).status_code == 200
    )
    assert (
        client.post(f"/api/v1/videos/{video}/aprovar", json=corpo, headers=AUTH).status_code == 409
    )
    editar = client.put(f"/api/v1/videos/{video}/metadados/youtube", json=_corpo(), headers=AUTH)
    assert editar.status_code == 409


def test_descartar_limpa_a_aprovacao(client: TestClient, app: FastAPI) -> None:
    video = _item_em_revisao(app)
    client.post(
        f"/api/v1/videos/{video}/aprovar", json={"scheduled_for": _em_uma_hora()}, headers=AUTH
    )
    resposta = client.post(f"/api/v1/videos/{video}/descartar", headers=AUTH)
    assert resposta.status_code == 200
    item = resposta.json()["item"]
    assert (item["state"], item["approved_at"], item["scheduled_for"]) == (
        "descartado",
        None,
        None,
    )
    assert client.post(f"/api/v1/videos/{video}/descartar", headers=AUTH).status_code == 409


def test_rede_desconhecida_e_item_inexistente_respondem_404(
    client: TestClient, app: FastAPI
) -> None:
    video = _item_em_revisao(app)
    assert (
        client.put(
            f"/api/v1/videos/{video}/metadados/orkut", json=_corpo(), headers=AUTH
        ).status_code
        == 404
    )
    # Rede válida, mas sem metadados gerados para ela.
    assert (
        client.put(
            f"/api/v1/videos/{video}/metadados/tiktok", json=_corpo(), headers=AUTH
        ).status_code
        == 404
    )
    assert (
        client.put("/api/v1/videos/999/metadados/youtube", json=_corpo(), headers=AUTH).status_code
        == 404
    )
    assert client.post("/api/v1/videos/999/descartar", headers=AUTH).status_code == 404


def test_rf05_aprovar_com_conta_conectada_agenda_a_publicacao_com_titulo_editado(
    client: TestClient, app: FastAPI
) -> None:
    item_id = _item_em_revisao(app)
    with Session(app.state.engine) as session:
        conta = Account(
            network="youtube",
            display_name="Canal",
            external_id="UC1",
            state="conectada",
            created_at=T0,
        )
        session.add(conta)
        session.commit()
        conta_id = conta.id
    assert (
        client.put(
            f"/api/v1/videos/{item_id}/metadados/youtube", headers=AUTH, json=_corpo()
        ).status_code
        == 200
    )
    quando = datetime.now(UTC) + timedelta(hours=1)
    resposta = client.post(
        f"/api/v1/videos/{item_id}/aprovar",
        headers=AUTH,
        json={"scheduled_for": quando.isoformat()},
    )
    assert resposta.status_code == 200
    with Session(app.state.engine) as session:
        pubs = session.scalars(select(Publication)).all()
        assert len(pubs) == 1
        pub = pubs[0]
        assert (pub.item_id, pub.account_id, pub.network, pub.state) == (
            item_id,
            conta_id,
            "youtube",
            "agendado",
        )
        item = session.get(Item, item_id)
        assert item is not None
        assert pub.scheduled_for == item.scheduled_for
        meta = session.get(ItemMetadata, pub.metadata_id)
        assert meta is not None
        assert meta.title == "Título editado"
        assert meta.description == "Descrição editada"


def _publicacao(app: FastAPI, video: int, estado: str) -> int:
    with Session(app.state.engine) as session:
        conta = Account(
            network="youtube",
            display_name="Canal",
            external_id=f"canal-{estado}",
            state="conectada",
            created_at=T0,
        )
        session.add(conta)
        session.flush()
        publicacao = Publication(
            item_id=video,
            account_id=conta.id,
            network="youtube",
            scheduled_for=T0 + timedelta(days=30),
            state=estado,
        )
        session.add(publicacao)
        session.commit()
        return publicacao.id


def _estado_publicacao(app: FastAPI, publicacao_id: int) -> str:
    with Session(app.state.engine) as session:
        return session.get(Publication, publicacao_id).state  # type: ignore[union-attr]


@pytest.mark.parametrize(
    "estado", ["agendado", "enfileirada", "aguardando_quota", "atrasado", "falhou"]
)
def test_fc2_t02_descartar_cancela_publicacoes_nao_enviadas(
    client: TestClient, app: FastAPI, estado: str
) -> None:
    video = _item_em_revisao(app)
    client.post(
        f"/api/v1/videos/{video}/aprovar", json={"scheduled_for": _em_uma_hora()}, headers=AUTH
    )
    publicacao = _publicacao(app, video, estado)
    resposta = client.post(f"/api/v1/videos/{video}/descartar", headers=AUTH)
    assert resposta.status_code == 200
    assert _estado_publicacao(app, publicacao) == "cancelado"


def test_fc2_t02_descartar_com_envio_em_andamento_responde_409(
    client: TestClient, app: FastAPI
) -> None:
    video = _item_em_revisao(app)
    client.post(
        f"/api/v1/videos/{video}/aprovar", json={"scheduled_for": _em_uma_hora()}, headers=AUTH
    )
    agendada = _publicacao(app, video, "agendado")
    enviando = _publicacao(app, video, "publicando")
    resposta = client.post(f"/api/v1/videos/{video}/descartar", headers=AUTH)
    assert resposta.status_code == 409
    assert _estado_publicacao(app, enviando) == "publicando"
    assert _estado_publicacao(app, agendada) == "agendado"
    with Session(app.state.engine) as session:
        assert session.get(Item, video).state == "aprovado"  # type: ignore[union-attr]


def test_fc3_t02_descartar_com_rede_publicada_limpa_os_derivados(
    client: TestClient, app: FastAPI, tmp_path: Path
) -> None:
    """R3-A3, RF-21: descartar cancela a rede pendente e apaga os derivados do item."""
    video = _item_em_revisao(app)
    client.post(
        f"/api/v1/videos/{video}/aprovar", json={"scheduled_for": _em_uma_hora()}, headers=AUTH
    )
    youtube = _publicacao(app, video, "publicado")
    tiktok = _publicacao(app, video, "agendado")
    derivado = tmp_path / "legendado.mp4"
    derivado.write_bytes(b"legendado")
    with Session(app.state.engine) as session:
        session.add(Derivative(item_id=video, kind="legendado", path=str(derivado)))
        session.commit()

    resposta = client.post(f"/api/v1/videos/{video}/descartar", headers=AUTH)

    assert resposta.status_code == 200
    assert _estado_publicacao(app, tiktok) == "cancelado"
    assert _estado_publicacao(app, youtube) == "publicado"
    assert not derivado.exists()
    with Session(app.state.engine) as session:
        assert session.scalars(select(Derivative).where(Derivative.item_id == video)).all() == []


def _regra_youtube_e_instagram(app: FastAPI) -> None:
    with Session(app.state.engine) as session:
        session.add(CrosspostRule(name="r", networks=["youtube", "instagram"], interval_minutes=0))
        session.commit()


def _conta(app: FastAPI, rede: str) -> None:
    with Session(app.state.engine) as session:
        session.add(
            Account(
                network=rede,
                display_name=rede,
                external_id=f"{rede}-1",
                state="conectada",
                created_at=T0,
            )
        )
        session.commit()


def _metadados_instagram(app: FastAPI, video: int) -> None:
    with Session(app.state.engine) as session:
        session.add(
            ItemMetadata(
                item_id=video,
                network="instagram",
                title="Título IG",
                description="Descrição IG",
                hashtags=[],
                tags=[],
                adjusted=False,
                created_at=T0,
            )
        )
        session.commit()


def test_fc4_t06_agenda_nas_redes_que_faltam_com_os_metadados_aprovados(
    client: TestClient, app: FastAPI
) -> None:
    _regra_youtube_e_instagram(app)
    video = _item_em_revisao(app)
    _metadados_instagram(app, video)
    _conta(app, "youtube")
    aprovada = client.post(
        f"/api/v1/videos/{video}/aprovar", json={"scheduled_for": _em_uma_hora()}, headers=AUTH
    ).json()
    assert aprovada["networks_without_account"] == ["instagram"]
    assert aprovada["networks_to_schedule"] == []

    _conta(app, "instagram")
    antes = client.get(f"/api/v1/videos/{video}/revisao", headers=AUTH).json()
    assert antes["networks_to_schedule"] == ["instagram"]

    resposta = client.post(
        f"/api/v1/videos/{video}/agendar-redes-faltantes",
        json={"scheduled_for": _em_uma_hora()},
        headers=AUTH,
    )
    assert resposta.status_code == 200
    assert resposta.json()["networks_to_schedule"] == []
    with Session(app.state.engine) as session:
        publicacoes = session.scalars(select(Publication).order_by(Publication.network)).all()
        assert [(p.network, p.state) for p in publicacoes] == [
            ("instagram", "agendado"),
            ("youtube", "agendado"),
        ]
        instagram = publicacoes[0]
        metadados = session.get(ItemMetadata, instagram.metadata_id)
        assert metadados is not None and metadados.title == "Título IG"

    # Repetir não duplica nada.
    client.post(
        f"/api/v1/videos/{video}/agendar-redes-faltantes",
        json={"scheduled_for": _em_uma_hora()},
        headers=AUTH,
    )
    with Session(app.state.engine) as session:
        assert session.scalar(select(func.count()).select_from(Publication)) == 2


def test_fc4_t06_item_em_revisao_nao_agenda_redes_faltantes(
    client: TestClient, app: FastAPI
) -> None:
    video = _item_em_revisao(app)
    resposta = client.post(
        f"/api/v1/videos/{video}/agendar-redes-faltantes",
        json={"scheduled_for": _em_uma_hora()},
        headers=AUTH,
    )
    assert resposta.status_code == 409


def test_r5_a4_revisao_expoe_o_limite_de_mencoes(client: TestClient, app: FastAPI) -> None:
    video = _item_em_revisao(app)
    _metadados_instagram(app, video)
    redes = client.get(f"/api/v1/videos/{video}/revisao", headers=AUTH).json()["metadata"]
    por_rede = {linha["network"]: linha["limits"] for linha in redes}
    assert por_rede["youtube"]["mentions_max"] is None
    assert por_rede["instagram"]["mentions_max"] == 20
