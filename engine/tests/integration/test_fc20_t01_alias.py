"""FC20-T01 (R2-B1): pasta de trabalho trocada por um apelido da mesma pasta.

O caminho antigo e o novo diferem no texto e apontam para o mesmo arquivo: a remoção do
derivado substituído não pode apagar o resultado recém-gravado.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from sqlalchemy import Engine
from sqlalchemy.orm import Session
from test_rf22_pasta_de_trabalho import (
    T0,
    _caminhos,
    _item,
    _roda,
    _video_com_silencio,
    banco,
    settings,
)

from youchannel_engine import settings_store
from youchannel_engine.core.config import Settings
from youchannel_engine.db.models import ItemMetadata, Transcript
from youchannel_engine.jobs.queue import JobQueue
from youchannel_engine.main import handlers_do_pipeline

__all__ = ["banco", "settings"]  # fixtures reaproveitadas

ETAPAS = {
    "corte": ("cortar_silencios", "silence_cut_enabled"),
    "9x16": ("reenquadrar", "reframe_enabled"),
    "legendas": ("legendar", "captions_enabled"),
    "quadros": ("gerar_thumbnails", "thumbnails_enabled"),
}


def _apelido(tipo: str, trabalho: Path) -> Path:
    """Outra grafia da mesma pasta de trabalho."""
    if tipo == "ponto_ponto":
        (trabalho / "sub").mkdir()
        return trabalho / "sub" / ".."
    atalho = trabalho.parent / "atalho"
    atalho.symlink_to(trabalho, target_is_directory=True)
    return atalho


def _prepara_item(banco: Engine, bruto: Path) -> int:
    item_id = _item(banco, bruto)
    with Session(banco) as session:
        session.add(
            Transcript(
                item_id=item_id,
                language="pt",
                text="ola mundo",
                segments=[
                    {
                        "start": 0.2,
                        "end": 1.5,
                        "text": "ola mundo",
                        "words": [
                            {"start": 0.2, "end": 0.8, "text": "ola"},
                            {"start": 0.9, "end": 1.5, "text": "mundo"},
                        ],
                    }
                ],
                created_at=T0,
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


@pytest.mark.parametrize("tipo_de_apelido", ["ponto_ponto", "symlink"])
@pytest.mark.parametrize("etapa", list(ETAPAS))
def test_fc20_t01_alias_nao_apaga_o_resultado_novo(
    settings: Settings, banco: Engine, tmp_path: Path, etapa: str, tipo_de_apelido: str
) -> None:
    kind, chave = ETAPAS[etapa]
    item_id = _prepara_item(banco, _video_com_silencio(tmp_path / "bruto.mp4"))
    tipos = handlers_do_pipeline(settings, banco, JobQueue(banco))
    trabalho = tmp_path / "trabalho"
    trabalho.mkdir()
    settings_store.gravar(banco, {"work_folder": str(trabalho), chave: "true"})
    _roda(banco, tipos, item_id, kind)
    antes = _caminhos(banco, item_id)

    settings_store.gravar(banco, {"work_folder": str(_apelido(tipo_de_apelido, trabalho))})
    _roda(banco, tipos, item_id, kind)

    depois = _caminhos(banco, item_id)
    assert len(depois) == len(antes) > 0
    assert set(depois).isdisjoint(antes)  # o texto mudou
    assert [c for c in depois if not c.is_file()] == []
