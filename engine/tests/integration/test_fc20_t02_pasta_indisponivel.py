"""FC20-T02 (R2-B2, R2-A1): pasta de trabalho indisponível na hora do job é erro temporário.

A pasta é válida ao salvar e some depois (ex.: disco removido), por isso a configuração é
gravada direto no banco, sem a validação da tela.
"""

from __future__ import annotations

import sys
from datetime import UTC, datetime
from pathlib import Path

import pytest
from sqlalchemy import Engine
from sqlalchemy.orm import Session
from test_rf22_pasta_de_trabalho import T0, _item, _video_com_silencio, banco, settings

from youchannel_engine import settings_store
from youchannel_engine.core.config import Settings
from youchannel_engine.db.models import ItemMetadata, Job, Setting, Transcript
from youchannel_engine.jobs.queue import JobQueue, JobState
from youchannel_engine.jobs.worker import Worker
from youchannel_engine.main import handlers_do_pipeline

# /proc não se cria nada, nem como root. No Windows, a unidade Z: não existe.
PASTA_INEXISTENTE = Path("Z:/nope/w") if sys.platform == "win32" else Path("/proc/nope/w")

__all__ = ["banco", "settings"]  # fixtures reaproveitadas

ETAPAS = {
    "corte": ("cortar_silencios", "silence_cut_enabled"),
    "9x16": ("reenquadrar", "reframe_enabled"),
    "legendas": ("legendar", "captions_enabled"),
    "quadros": ("gerar_thumbnails", "thumbnails_enabled"),
}


def _prepara_item(banco: Engine, bruto: Path) -> int:
    item_id = _item(banco, bruto)
    with Session(banco) as session:
        session.add(
            Transcript(
                item_id=item_id,
                language="pt",
                text="ola mundo",
                segments=[{"start": 0.2, "end": 1.5, "text": "ola mundo"}],
                created_at=datetime(2026, 12, 23, tzinfo=UTC),
            )
        )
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
    return item_id


@pytest.mark.parametrize("etapa", list(ETAPAS))
@pytest.mark.parametrize("caso", ["pasta_inexistente", "sob_um_arquivo"])
def test_fc20_t02_pasta_indisponivel_volta_para_a_fila(
    settings: Settings, banco: Engine, tmp_path: Path, caso: str, etapa: str
) -> None:
    item_id = _prepara_item(banco, _video_com_silencio(tmp_path / "bruto.mp4"))
    (tmp_path / "arquivo").write_bytes(b"x")
    pasta = {
        # Em /proc não se cria nada, nem como root: `FileNotFoundError`.
        "pasta_inexistente": PASTA_INEXISTENTE,
        "sob_um_arquivo": tmp_path / "arquivo" / "w",  # `NotADirectoryError`
    }[caso]
    kind, chave = ETAPAS[etapa]
    settings_store.gravar(banco, {chave: "true"})
    with Session(banco) as session:
        session.merge(Setting(key="work_folder", value=str(pasta)))
        session.commit()
    fila = JobQueue(banco)
    tipos = handlers_do_pipeline(settings, banco, fila)
    job_id = fila.enqueue(item_id, kind, now=T0)

    Worker(fila, {kind: tipos[kind]}).process_next(T0)

    with Session(banco) as session:
        job = session.get(Job, job_id)
        assert job is not None
        assert job.state == JobState.NA_FILA, job.error
        assert job.attempts == 1
        assert "pasta de trabalho" in (job.error or "")
