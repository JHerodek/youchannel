"""FC21-T01 (R3-A1): remover derivados nunca apaga o vídeo bruto de nenhum item (RN-05).

Após reinstalar (ou à mão), um derivado do item 1 pode ser importado como o item 2: o descarte
ou uma nova execução de etapa do item 1 remove só a linha do derivado.
"""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import pytest
from sqlalchemy import Engine
from sqlalchemy.orm import Session
from test_rf22_pasta_de_trabalho import (
    _caminhos,
    _item,
    _roda,
    _video_com_silencio,
    banco,
    settings,
)

from youchannel_engine import review, settings_store
from youchannel_engine.core.config import Settings
from youchannel_engine.db.models import Derivative, Item, Transcript
from youchannel_engine.jobs.queue import JobQueue
from youchannel_engine.main import handlers_do_pipeline

__all__ = ["banco", "settings"]  # fixtures reaproveitadas


@pytest.mark.parametrize("caso", ["descarte", "nova_execucao", "etapa_desligada"])
def test_fc21_t01_bruto_de_outro_item_nao_e_apagado(
    settings: Settings, banco: Engine, tmp_path: Path, caso: str
) -> None:
    bruto_de_a = _video_com_silencio(tmp_path / "a-bruto.mp4")
    item_a = _item(banco, bruto_de_a)
    pasta = settings.data_dir / "derivados"
    pasta.mkdir(parents=True, exist_ok=True)
    antigo = _video_com_silencio(pasta / f"item-{item_a}-sem-silencios.mp4")
    original = antigo.read_bytes()
    item_b = _item(banco, antigo)
    with Session(banco) as session:
        session.add(Derivative(item_id=item_a, kind="corte", path=str(antigo), params={}))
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

    if caso == "descarte":
        with Session(banco) as session:
            review.descarta(session, item_a)
    else:
        if caso == "nova_execucao":
            mudancas = {"silence_cut_enabled": "true", "work_folder": str(tmp_path / "nova")}
        else:
            mudancas = {"silence_cut_enabled": "false"}
        settings_store.gravar(banco, mudancas)
        tipos = handlers_do_pipeline(settings, banco, JobQueue(banco))
        _roda(banco, tipos, item_a, "cortar_silencios")

    assert antigo.exists()
    assert antigo.read_bytes() == original
    assert antigo not in _caminhos(banco, item_a)
    with Session(banco) as session:
        item = session.get(Item, item_b)
        assert item is not None
        assert item.source_path == str(antigo)
