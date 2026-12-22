"""R12-9: o PATCH do evento anula o campo oposto de `start`/`end` (dia inteiro x horário).

O Google mescla objetos aninhados no patch: sem o null, um evento que muda de tipo ficaria
com `date` e `dateTime` ao mesmo tempo.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

import pytest

from youchannel_engine.scheduler.calendar_sync.api import ClienteDaAgenda
from youchannel_engine.scheduler.calendar_sync.sync import _datas


@pytest.mark.parametrize(
    ("dia_inteiro", "campo_oposto"),
    [(False, "date"), (True, "dateTime")],
    ids=["com_horario", "dia_inteiro"],
)
def test_r12_9_patch_anula_o_campo_oposto_de_start_e_end(
    dia_inteiro: bool, campo_oposto: str
) -> None:
    chamadas: list[tuple[str, dict[str, Any] | None]] = []

    def http(
        metodo: str, url: str, cabecalhos: dict[str, str], corpo: dict[str, Any] | None
    ) -> dict[str, Any]:
        chamadas.append((metodo, corpo))
        return {}

    inicio = datetime(2026, 12, 20, 14, 0, tzinfo=UTC)
    fim = datetime(2026, 12, 21, 15, 0, tzinfo=UTC)
    original = {"summary": "Reunião", **_datas(inicio, fim, dia_inteiro)}

    ClienteDaAgenda(http, "t", "agenda").atualizar("evento1", original)

    metodo, enviado = chamadas[0]
    assert metodo == "PATCH"
    assert enviado is not None
    assert enviado["summary"] == "Reunião"
    for ponta in ("start", "end"):
        assert enviado[ponta] == {**original[ponta], campo_oposto: None}
        assert campo_oposto not in original[ponta]
