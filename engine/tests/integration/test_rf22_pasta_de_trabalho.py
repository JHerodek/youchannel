"""RF-22: a pasta de trabalho das Configurações recebe os derivados novos (R19-V3).

Os derivados antigos ficam onde estão, e nada que o app não criou é apagado na pasta do usuário.
"""

from __future__ import annotations

import subprocess
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, delete, select
from sqlalchemy.orm import Session

from youchannel_engine import settings_store
from youchannel_engine.core.config import Settings
from youchannel_engine.db.migrate import migrate_database
from youchannel_engine.db.models import Derivative, Item, ItemMetadata, Job
from youchannel_engine.db.session import create_sqlite_engine, database_path
from youchannel_engine.jobs.queue import JobQueue, JobState
from youchannel_engine.jobs.worker import Handler, Worker
from youchannel_engine.main import create_app, handlers_do_pipeline

T0 = datetime(2026, 12, 23, 12, 0, tzinfo=UTC)
TOKEN = "t" * 32
AUTH = {"Authorization": f"Bearer {TOKEN}"}


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    migrate_database(tmp_path / "dados")
    return Settings(port=8765, session_token=TOKEN, data_dir=tmp_path / "dados")


@pytest.fixture
def banco(settings: Settings) -> Iterator[Engine]:
    engine = create_sqlite_engine(database_path(settings.data_dir))
    yield engine
    engine.dispose()


def _video_com_silencio(caminho: Path) -> Path:
    subprocess.run(
        [
            "ffmpeg", "-y", "-v", "error",
            "-f", "lavfi", "-i", "testsrc=size=160x120:rate=10:duration=7",
            "-f", "lavfi", "-i", "sine=frequency=440:duration=2",
            "-t", "3", "-f", "lavfi", "-i", "anullsrc=r=16000:cl=mono",
            "-f", "lavfi", "-i", "sine=frequency=440:duration=2",
            "-filter_complex", "[1:a][2:a][3:a]concat=n=3:v=0:a=1[a]",
            "-map", "0:v", "-map", "[a]", "-c:v", "mpeg4", "-pix_fmt", "yuv420p", "-c:a", "aac",
            str(caminho),
        ],
        check=True, timeout=120, capture_output=True,
    )  # fmt: skip
    return caminho


def _item(engine: Engine, bruto: Path) -> int:
    with Session(engine) as session:
        item = Item(source_path=str(bruto), file_hash="h", state="transcrito", created_at=T0)
        session.add(item)
        session.commit()
        return item.id


def _roda(engine: Engine, tipos: dict[str, Handler], item_id: int, kind: str) -> None:
    # Sem os jobs que a cadeia enfileirou antes: só o da etapa em teste roda.
    with Session(engine) as session:
        session.execute(delete(Job))
        session.commit()
    fila = JobQueue(engine)
    job_id = fila.enqueue(item_id, kind, now=T0)
    Worker(fila, {kind: tipos[kind]}).process_next(T0)
    with Session(engine) as session:
        job = session.get(Job, job_id)
        assert job is not None
        assert job.state == JobState.CONCLUIDO, job.state


def _caminhos(engine: Engine, item_id: int) -> list[Path]:
    with Session(engine) as session:
        consulta = select(Derivative.path).where(Derivative.item_id == item_id)
        return [Path(c) for c in session.scalars(consulta)]


def test_rf22_derivado_vai_para_a_pasta_de_trabalho_sem_reiniciar(
    settings: Settings, banco: Engine, tmp_path: Path
) -> None:
    item_id = _item(banco, _video_com_silencio(tmp_path / "bruto.mp4"))
    tipos = handlers_do_pipeline(settings, banco, JobQueue(banco))
    settings_store.gravar(banco, {"silence_cut_enabled": "true"})

    _roda(banco, tipos, item_id, "cortar_silencios")
    [antigo] = _caminhos(banco, item_id)
    assert antigo.parent == settings.data_dir / "derivados"

    trabalho = tmp_path / "trabalho"
    trabalho.mkdir()
    settings_store.gravar(banco, {"work_folder": str(trabalho)})
    _roda(banco, tipos, item_id, "cortar_silencios")

    [novo] = _caminhos(banco, item_id)
    assert novo.parent == trabalho / "derivados"
    assert novo.is_file()
    assert not antigo.exists()  # o substituído não fica órfão

    # Pasta trocada de novo: desligar a etapa ainda apaga o que está na pasta anterior.
    settings_store.gravar(banco, {"work_folder": "", "silence_cut_enabled": "false"})
    _roda(banco, tipos, item_id, "cortar_silencios")
    assert _caminhos(banco, item_id) == []
    assert not novo.exists()


def test_rf22_quadros_refeitos_em_outra_pasta_nao_deixam_orfaos(
    settings: Settings, banco: Engine, tmp_path: Path
) -> None:
    item_id = _item(banco, _video_com_silencio(tmp_path / "bruto.mp4"))
    with Session(banco) as session:
        session.add(
            ItemMetadata(
                item_id=item_id,
                network="youtube",
                title="Titulo",
                description="",
                hashtags=[],
                tags=[],
                adjusted=False,
                created_at=T0,
            )
        )
        session.commit()
    tipos = handlers_do_pipeline(settings, banco, JobQueue(banco))
    settings_store.gravar(banco, {"thumbnails_enabled": "true"})
    _roda(banco, tipos, item_id, "gerar_thumbnails")
    antigos = _caminhos(banco, item_id)

    trabalho = tmp_path / "trabalho"
    trabalho.mkdir()
    settings_store.gravar(banco, {"work_folder": str(trabalho)})
    _roda(banco, tipos, item_id, "gerar_thumbnails")

    pasta = trabalho / "derivados" / f"thumbnails-{item_id}"
    assert {c.parent for c in _caminhos(banco, item_id)} == {pasta}
    assert antigos and not any(c.exists() for c in antigos)


def test_rf22_subida_so_apaga_temporarios_do_app_na_pasta_de_trabalho(
    settings: Settings, banco: Engine, tmp_path: Path
) -> None:
    trabalho = tmp_path / "trabalho"
    pasta = trabalho / "derivados"
    (pasta / "thumbnails-1").mkdir(parents=True)
    (pasta / "meus").mkdir()
    do_app = [
        pasta / "item-1-legendado.0a1b2c3d.parcial.mp4",
        pasta / "item-1-legendado.ass",
        pasta / "tmpab12_xyz.ffgraph",
        pasta / "thumbnails-1" / "quadro-1.0a1b2c3d.parcial.jpg",
        pasta / "thumbnails-1" / "capa.ass",
    ]
    do_usuario = [
        trabalho / "aula.parcial.mp4",
        trabalho / "aula.ass",
        pasta / "aula.ass",
        pasta / "aula.parcial.mp4",
        pasta / "meus" / "capa.ass",
    ]
    for arquivo in (*do_app, *do_usuario):
        arquivo.write_bytes(b"x")
    settings_store.gravar(banco, {"work_folder": str(trabalho)})

    with TestClient(create_app(settings)):
        assert [a for a in do_app if a.exists()] == []
        assert all(a.exists() for a in do_usuario)


@pytest.mark.parametrize("caso", ["arquivo", "relativa", "derivados_arquivo"])
def test_rf22_pasta_de_trabalho_nao_gravavel_e_recusada(
    settings: Settings, tmp_path: Path, caso: str
) -> None:
    (tmp_path / "arquivo").write_bytes(b"x")
    (tmp_path / "ocupada").mkdir()
    (tmp_path / "ocupada" / "derivados").write_bytes(b"x")
    valor = {
        "arquivo": str(tmp_path / "arquivo"),
        "relativa": "videos",
        "derivados_arquivo": str(tmp_path / "ocupada"),
    }[caso]
    cliente = TestClient(create_app(settings))

    resposta = cliente.put("/api/v1/settings", json={"work_folder": valor}, headers=AUTH)

    assert resposta.status_code == 422
    assert "pasta de trabalho" in resposta.json()["detail"]
    lido = cliente.get("/api/v1/settings", headers=AUTH).json()["values"]
    assert lido["work_folder"] == ""


def test_rf22_pasta_gravavel_e_aceita_sem_deixar_arquivo(
    settings: Settings, tmp_path: Path
) -> None:
    trabalho = tmp_path / "trabalho"
    trabalho.mkdir()
    cliente = TestClient(create_app(settings))

    resposta = cliente.put("/api/v1/settings", json={"work_folder": str(trabalho)}, headers=AUTH)

    assert resposta.status_code == 200
    assert list(trabalho.iterdir()) == []


def test_rf22_pasta_de_trabalho_inexistente_e_criada_ao_salvar(
    settings: Settings, tmp_path: Path
) -> None:
    nova = tmp_path / "nova" / "pasta"
    cliente = TestClient(create_app(settings))

    resposta = cliente.put("/api/v1/settings", json={"work_folder": str(nova)}, headers=AUTH)

    assert resposta.status_code == 200
    assert nova.is_dir()
    assert not any(nova.iterdir())
