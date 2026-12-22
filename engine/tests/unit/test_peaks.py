"""Horários de pico (RF-11, RN-16): sugestão do próximo pico e fonte de cada padrão."""

from __future__ import annotations

from datetime import UTC, datetime
from zoneinfo import ZoneInfo

import pytest

import youchannel_engine.scheduler.peaks as peaks


def test_rf11_proximo_pico_exemplo_da_ef() -> None:
    # EF RF-11: tabela com terça 19:00; item aprovado numa segunda às 20:00 (São Paulo, UTC-3).
    segunda_20h_sp = datetime(2026, 12, 14, 20, 0, tzinfo=ZoneInfo("America/Sao_Paulo"))
    horas = {(1, 19)}
    esperado = datetime(2026, 12, 15, 19, 0, tzinfo=ZoneInfo("America/Sao_Paulo"))

    assert peaks.proximo_inicio(horas, segunda_20h_sp, "America/Sao_Paulo") == esperado.astimezone(
        UTC
    )


def test_rf11_proximo_pico_usa_inicio_da_janela_e_pula_a_atual() -> None:
    # Instagram terça 13h–19h: às 14h de terça, a janela já começou; a próxima é quarta 12h.
    terca_14h_sp = datetime(2026, 12, 15, 14, 0, tzinfo=ZoneInfo("America/Sao_Paulo"))
    horas = peaks.janelas_para_horas(peaks.PADROES["instagram"][1])

    sugestao = peaks.proximo_inicio(horas, terca_14h_sp, "America/Sao_Paulo")

    assert sugestao == datetime(
        2026, 12, 16, 12, 0, tzinfo=ZoneInfo("America/Sao_Paulo")
    ).astimezone(UTC)


def test_rf11_proximo_pico_sem_tabela_devolve_none() -> None:
    assert peaks.proximo_inicio(set(), datetime(2026, 12, 15, tzinfo=UTC), "UTC") is None


def test_rf11_proximo_pico_exige_horario_com_fuso() -> None:
    with pytest.raises(ValueError, match="sem fuso"):
        peaks.proximo_inicio({(1, 19)}, datetime(2026, 12, 15), "UTC")


def test_rf11_horas_viram_janelas_e_voltam() -> None:
    janelas = [peaks.Janela(dia=1, inicio=13, fim=19), peaks.Janela(dia=6, inicio=10, fim=11)]
    horas = peaks.janelas_para_horas(janelas)

    assert peaks.horas_para_janelas(horas) == janelas


def test_rn16_padrao_com_fonte() -> None:
    assert set(peaks.REDES_COM_PICO) == {"instagram", "tiktok", "youtube"}
    for rede, (fonte, janelas) in peaks.PADROES.items():
        assert fonte.url.startswith("https://"), rede
        assert fonte.trecho.strip(), rede
        assert fonte.periodo.strip(), rede
        assert janelas, rede


def test_rn16_padroes_batem_com_os_trechos_citados() -> None:
    # Cada janela padrão corresponde ao trecho da fonte (notação "1–7 p.m." = [13, 19)).
    instagram = peaks.janelas_para_horas(peaks.PADROES["instagram"][1])
    assert (1, 13) in instagram and (1, 18) in instagram and (1, 19) not in instagram
    tiktok = peaks.janelas_para_horas(peaks.PADROES["tiktok"][1])
    assert {d for d, _ in tiktok} == {1, 2, 3}
    youtube = peaks.janelas_para_horas(peaks.PADROES["youtube"][1])
    assert youtube == {(6, 10)}


def test_rn16_janela_invalida_recusada() -> None:
    with pytest.raises(ValueError):
        peaks.Janela(dia=7, inicio=10, fim=11)
    with pytest.raises(ValueError):
        peaks.Janela(dia=0, inicio=12, fim=12)


def test_r12_13_semana_inteira_marcada_devolve_a_proxima_hora() -> None:
    horas = {(dia, hora) for dia in range(7) for hora in range(24)}
    agora = datetime(2026, 12, 15, 14, 30, tzinfo=ZoneInfo("America/Sao_Paulo"))
    esperado = datetime(2026, 12, 15, 15, 0, tzinfo=ZoneInfo("America/Sao_Paulo"))

    assert peaks.proximo_inicio(horas, agora, "America/Sao_Paulo") == esperado.astimezone(UTC)


def test_r12_13_tabela_vazia_e_parcial_inalteradas() -> None:
    agora = datetime(2026, 12, 15, 14, 30, tzinfo=UTC)

    assert peaks.proximo_inicio(set(), agora, "UTC") is None
    # Parcial: já dentro da janela, a sugestão segue no início da próxima, não na hora seguinte.
    assert peaks.proximo_inicio({(1, 14), (1, 15), (2, 9)}, agora, "UTC") == datetime(
        2026, 12, 16, 9, 0, tzinfo=UTC
    )
