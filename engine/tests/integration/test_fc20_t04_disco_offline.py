"""FC20-T04 (R2-A2, R2-B4): disco offline na limpeza não perde a pendência (RF-21, RN-05).

Com a pasta do derivado indisponível, a ausência do arquivo não prova que ele foi apagado: a
linha fica e a limpeza é repetida quando o disco volta.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from sqlalchemy import Engine
from sqlalchemy.orm import Session
from test_rf22_pasta_de_trabalho import _caminhos, _item, banco, settings

from youchannel_engine.db.models import Derivative, Item
from youchannel_engine.jobs.cleanup import (
    ITEM_DESCARTADO,
    limpar_se_concluido,
    repetir_limpezas_pendentes,
)
from youchannel_engine.pipeline.edit.etapas import remove_derivados

__all__ = ["banco", "settings"]  # fixtures reaproveitadas


def _derivado_em_disco(engine: Engine, tmp_path: Path) -> tuple[int, Path]:
    item_id = _item(engine, tmp_path / "bruto.mp4")
    pasta = tmp_path / "disk" / "derivados"
    pasta.mkdir(parents=True)
    arquivo = pasta / f"item-{item_id}-legendado.mp4"
    arquivo.write_bytes(b"x")
    with Session(engine) as session:
        item = session.get(Item, item_id)
        assert item is not None
        item.state = ITEM_DESCARTADO
        session.add(Derivative(item_id=item_id, kind="legendado", path=str(arquivo), params=None))
        session.commit()
    return item_id, arquivo


def test_rf21_disco_offline_mantem_a_linha(banco: Engine, tmp_path: Path) -> None:
    item_id, arquivo = _derivado_em_disco(banco, tmp_path)
    (tmp_path / "disk").rename(tmp_path / "offline")

    limpar_se_concluido(banco, item_id, manter_estado=True)

    assert _caminhos(banco, item_id) == [arquivo]
    (tmp_path / "offline").rename(tmp_path / "disk")

    repetir_limpezas_pendentes(banco)

    assert not arquivo.exists()
    assert _caminhos(banco, item_id) == []


def test_rf21_arquivo_ja_apagado_com_pasta_presente_remove_a_linha(
    banco: Engine, tmp_path: Path
) -> None:
    item_id, arquivo = _derivado_em_disco(banco, tmp_path)
    arquivo.unlink()

    limpar_se_concluido(banco, item_id, manter_estado=True)

    assert _caminhos(banco, item_id) == []


@pytest.mark.parametrize("offline", [True, False])
def test_rf21_etapa_so_remove_a_linha_com_a_pasta_presente(
    banco: Engine, tmp_path: Path, offline: bool
) -> None:
    item_id, arquivo = _derivado_em_disco(banco, tmp_path)
    pasta = arquivo.parent
    if offline:
        (tmp_path / "disk").rename(tmp_path / "offline")
    else:
        arquivo.unlink()

    with Session(banco, expire_on_commit=False) as session:
        derivados = session.query(Derivative).filter_by(item_id=item_id).all()
        remove_derivados(session, derivados, pasta)

    assert _caminhos(banco, item_id) == ([arquivo] if offline else [])


def test_fc20_t04_regerar_corte_com_pasta_offline_mantem_a_linha(
    tmp_path: Path, banco: Engine
) -> None:
    """Regerar o corte com a pasta do corte antigo offline falha de forma temporária."""
    from youchannel_engine.db.models import Derivative
    from youchannel_engine.jobs.errors import TemporaryJobError
    from youchannel_engine.pipeline.edit.handler import _remove_derivados_de_corte

    disco = tmp_path / "disco-offline"
    antigo = disco / "derivados" / "item-1-sem-silencios.mp4"
    with Session(banco) as session:
        item_id = _item(banco, tmp_path / "bruto.mp4")
        session.add(Derivative(item_id=item_id, kind="corte", path=str(antigo)))
        session.commit()
    with Session(banco) as session:
        with pytest.raises(TemporaryJobError):
            _remove_derivados_de_corte(session, item_id, tmp_path / "bruto.mp4", manter=None)
        session.rollback()
    with Session(banco) as session:
        assert session.query(Derivative).filter_by(item_id=item_id).count() == 1
