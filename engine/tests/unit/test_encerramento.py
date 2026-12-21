"""FC1-T22: encerramento do motor não deixa FFmpeg órfão."""

from __future__ import annotations

import io
import threading

from youchannel_engine.main import encerrar_arvore_de_processos, vigiar_stdin


def test_fc1_t22_windows_encerra_a_arvore_com_taskkill_em_lista_e_com_timeout() -> None:
    chamadas: list[tuple[list[str], float]] = []

    def executa(comando: list[str], timeout: float) -> None:
        chamadas.append((comando, timeout))

    encerrar_arvore_de_processos(4321, "win32", executa)

    assert chamadas == [(["taskkill", "/PID", "4321", "/T", "/F"], chamadas[0][1])]
    assert chamadas[0][1] > 0


def test_fc1_t22_fora_do_windows_nao_chama_taskkill() -> None:
    chamadas: list[list[str]] = []
    encerrar_arvore_de_processos(1, "linux", lambda comando, timeout: chamadas.append(comando))
    assert chamadas == []


def test_fc1_t22_fim_do_stdin_pede_a_saida_gracioso_do_motor() -> None:
    saiu = threading.Event()
    thread = vigiar_stdin(io.StringIO("ignorado\n"), saiu.set)
    thread.join(timeout=5)
    assert saiu.is_set()
