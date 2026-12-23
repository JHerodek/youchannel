"""FC20-T03 (R2-B3): a etapa nunca grava por cima do vídeo bruto (RN-05).

Após reinstalar, os IDs recomeçam em 1: o usuário pode importar um arquivo cujo caminho é
exatamente o destino da etapa do próprio item.
"""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import pytest
from sqlalchemy import Engine
from sqlalchemy.orm import Session
from test_rf22_pasta_de_trabalho import T0, _item, _video_com_silencio, banco, settings

from youchannel_engine import settings_store
from youchannel_engine.core.config import Settings
from youchannel_engine.db.models import Item, Job, Transcript
from youchannel_engine.jobs.queue import JobQueue, JobState
from youchannel_engine.jobs.worker import Worker
from youchannel_engine.main import handlers_do_pipeline

__all__ = ["banco", "settings"]  # fixtures reaproveitadas

ETAPAS = {
    "corte": ("cortar_silencios", "silence_cut_enabled", "sem-silencios"),
    "9x16": ("reenquadrar", "reframe_enabled", "9x16"),
    "legendas": ("legendar", "captions_enabled", "legendado"),
}


@pytest.mark.parametrize("etapa", list(ETAPAS))
def test_fc20_t03_bruto_nao_e_sobrescrito(
    settings: Settings, banco: Engine, tmp_path: Path, etapa: str
) -> None:
    kind, chave, sufixo = ETAPAS[etapa]
    item_id = _item(banco, tmp_path / "provisorio.mp4")
    pasta = settings.data_dir / "derivados"
    pasta.mkdir(parents=True, exist_ok=True)
    bruto = _video_com_silencio(pasta / f"item-{item_id}-{sufixo}.mp4")
    original = bruto.read_bytes()
    with Session(banco) as session:
        item = session.get(Item, item_id)
        assert item is not None
        item.source_path = str(bruto)
        session.add(
            Transcript(
                item_id=item_id,
                language="pt",
                text="ola mundo",
                segments=[{"start": 0.2, "end": 1.5, "text": "ola mundo"}],
                created_at=datetime(2026, 12, 23, tzinfo=UTC),
            )
        )
        session.commit()
    settings_store.gravar(banco, {chave: "true"})
    fila = JobQueue(banco)
    tipos = handlers_do_pipeline(settings, banco, fila)
    job_id = fila.enqueue(item_id, kind, now=T0)

    Worker(fila, {kind: tipos[kind]}).process_next(T0)

    assert bruto.read_bytes() == original
    with Session(banco) as session:
        job = session.get(Job, job_id)
        assert job is not None
        assert job.state == JobState.FALHOU, job.error
        assert "vídeo original" in (job.error or "")


def test_fc20_t03_bruto_de_outro_item_nao_e_sobrescrito(
    settings: Settings, banco: Engine, tmp_path: Path
) -> None:
    """O destino da etapa do item A é o bruto do item B (derivado antigo importado como B)."""
    item_a = _item(banco, tmp_path / "a-provisorio.mp4")
    item_b = _item(banco, tmp_path / "b-provisorio.mp4")
    pasta = settings.data_dir / "derivados"
    pasta.mkdir(parents=True, exist_ok=True)
    bruto_de_b = _video_com_silencio(pasta / f"item-{item_a}-sem-silencios.mp4")
    original = bruto_de_b.read_bytes()
    with Session(banco) as session:
        item = session.get(Item, item_b)
        assert item is not None
        item.source_path = str(bruto_de_b)
        session.commit()
    with Session(banco) as session:
        item = session.get(Item, item_a)
        assert item is not None
        item.source_path = str(tmp_path / "a-bruto.mp4")
        session.add(
            Transcript(
                item_id=item_a,
                language="pt",
                text="ola mundo",
                segments=[{"start": 0.2, "end": 1.5, "text": "ola mundo"}],
                created_at=datetime(2026, 12, 23, tzinfo=UTC),
            )
        )
        session.commit()
    _video_com_silencio(tmp_path / "a-bruto.mp4")
    settings_store.gravar(banco, {"silence_cut_enabled": "true"})
    fila = JobQueue(banco)
    tipos = handlers_do_pipeline(settings, banco, fila)
    job_id = fila.enqueue(item_a, "cortar_silencios", now=T0)

    Worker(fila, {"cortar_silencios": tipos["cortar_silencios"]}).process_next(T0)

    assert bruto_de_b.read_bytes() == original
    with Session(banco) as session:
        job = session.get(Job, job_id)
        assert job is not None
        assert job.state == JobState.FALHOU, job.error
        assert "vídeo original" in (job.error or "")
