"""Regras de cross-posting (RF-12, RN-10)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta, timezone

import pytest

from youchannel_engine.scheduler.crosspost import Regra, horarios


def test_rf12_intervalos() -> None:
    # EF RF-12: YouTube, depois Instagram 2 h depois, depois TikTok 4 h depois.
    regra = Regra(nome="cascata", redes=("youtube", "instagram", "tiktok"), intervalo_minutos=120)
    inicio = datetime(2026, 12, 16, 10, 0, tzinfo=timezone(timedelta(hours=-3)))

    assert horarios(regra, inicio) == [
        ("youtube", datetime(2026, 12, 16, 13, 0, tzinfo=UTC)),
        ("instagram", datetime(2026, 12, 16, 15, 0, tzinfo=UTC)),
        ("tiktok", datetime(2026, 12, 16, 17, 0, tzinfo=UTC)),
    ]


def test_rn10_intervalo_zero_publica_simultaneo() -> None:
    regra = Regra(nome="junto", redes=("youtube", "tiktok"), intervalo_minutos=0)
    inicio = datetime(2026, 12, 16, 13, 0, tzinfo=UTC)

    momentos = {momento for _, momento in horarios(regra, inicio)}

    assert momentos == {inicio}


def test_rn10_intervalo_negativo_recusado() -> None:
    with pytest.raises(ValueError, match="não pode ser negativo"):
        Regra(nome="x", redes=("youtube",), intervalo_minutos=-1)


@pytest.mark.parametrize(
    ("redes", "mensagem"),
    [
        ((), "pelo menos uma rede"),
        (("youtube", "youtube"), "mais de uma vez"),
        (("kwai",), "redes desconhecidas"),
    ],
)
def test_rf12_regra_invalida_recusada(redes: tuple[str, ...], mensagem: str) -> None:
    with pytest.raises(ValueError, match=mensagem):
        Regra(nome="x", redes=redes, intervalo_minutos=10)


def test_rf12_horario_sem_fuso_recusado() -> None:
    with pytest.raises(ValueError, match="sem fuso"):
        horarios(Regra(nome="x", redes=("youtube",)), datetime(2026, 12, 16, 10, 0))


def test_rf12_regra_lida_da_tabela() -> None:
    from youchannel_engine.db.models import CrosspostRule
    from youchannel_engine.scheduler.crosspost import de_linha

    linha = CrosspostRule(name="cascata", networks=["youtube", "tiktok"], interval_minutes=60)

    assert de_linha(linha) == Regra(
        nome="cascata", redes=("youtube", "tiktok"), intervalo_minutos=60
    )
