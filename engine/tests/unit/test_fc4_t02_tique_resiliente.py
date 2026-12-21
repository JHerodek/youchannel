"""FC4-T02 (R4-B2): o tique do agendador sobrevive a exceção de uma iteração."""

from __future__ import annotations

import asyncio
import logging
from typing import Any

import pytest

from youchannel_engine import main as motor


def test_fc4_t02_tique_continua_apos_excecao(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    chamadas: list[int] = []

    def enfileira(*_args: Any) -> None:
        chamadas.append(1)
        if len(chamadas) == 1:
            raise RuntimeError("database is locked")

    monkeypatch.setattr(motor, "enfileira_vencidas", enfileira)
    monkeypatch.setattr(motor, "INTERVALO_DO_AGENDADOR_S", 0.01)

    async def rodar() -> bool:
        tarefa = asyncio.create_task(motor._tique_do_agendador(object(), object()))  # type: ignore[arg-type]
        await asyncio.sleep(0.3)
        viva = not tarefa.done()
        tarefa.cancel()
        with pytest.raises(asyncio.CancelledError):
            await tarefa
        return viva

    with caplog.at_level(logging.ERROR):
        viva = asyncio.run(rodar())

    assert viva
    assert len(chamadas) >= 2
    assert any("scheduler tick failed" in r.message for r in caplog.records)
