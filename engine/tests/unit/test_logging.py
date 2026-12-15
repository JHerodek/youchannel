"""Logs do motor: rotação e ausência de segredos (RP-05)."""

from __future__ import annotations

import logging
from collections.abc import Iterator
from pathlib import Path

import pytest

from youchannel_engine.core.logging import (
    LOG_BACKUP_COUNT,
    LOG_FILENAME,
    LOG_MAX_BYTES,
    LOGGER_NAME,
    configure_logging,
    redact,
)


@pytest.fixture
def fechar_logs() -> Iterator[None]:
    yield
    logger = logging.getLogger(LOGGER_NAME)
    for handler in list(logger.handlers):
        logger.removeHandler(handler)
        handler.close()


def test_rp05_limites_de_rotacao_sao_10_mb_por_5_arquivos() -> None:
    assert LOG_MAX_BYTES == 10 * 1024 * 1024
    assert LOG_BACKUP_COUNT == 5


def test_rp05_rotacao(tmp_path: Path, fechar_logs: None) -> None:
    configure_logging(tmp_path / "logs", max_bytes=300, backup_count=2)
    logger = logging.getLogger(f"{LOGGER_NAME}.teste")

    for i in range(60):
        logger.info("linha %03d %s", i, "x" * 40)

    pasta = tmp_path / "logs"
    arquivos = sorted(p.name for p in pasta.iterdir())
    assert arquivos == sorted([LOG_FILENAME, f"{LOG_FILENAME}.1", f"{LOG_FILENAME}.2"])
    assert all((pasta / nome).stat().st_size <= 300 for nome in arquivos)


def test_rp05_sem_segredos_no_log(tmp_path: Path, fechar_logs: None) -> None:
    configure_logging(tmp_path / "logs", ["segredo-da-sessao"])
    logger = logging.getLogger(f"{LOGGER_NAME}.teste")

    logger.info("sessão segredo-da-sessao aberta")
    logger.info("cabeçalho Authorization: Bearer eyJabc.def-ghi")
    logger.info("config api_key=CHAVE-LLM-123 senha: minha-senha")
    try:
        raise RuntimeError("falha com token=TOKEN-EM-EXCECAO")
    except RuntimeError:
        logger.exception("erro ao publicar")

    conteudo = (tmp_path / "logs" / LOG_FILENAME).read_text(encoding="utf-8")
    for segredo in [
        "segredo-da-sessao",
        "eyJabc.def-ghi",
        "CHAVE-LLM-123",
        "minha-senha",
        "TOKEN-EM-EXCECAO",
    ]:
        assert segredo not in conteudo
    assert "[REDACTED]" in conteudo
    assert "erro ao publicar" in conteudo


@pytest.mark.parametrize(
    ("entrada", "esperado"),
    [
        ("Bearer abc.def", "Bearer [REDACTED]"),
        ("access_token=xyz&x=1", "access_token=[REDACTED]&x=1"),
        ('{"client_secret": "s3cr3t"}', '{"client_secret": "[REDACTED]"}'),
        ("usuario=joao", "usuario=joao"),
    ],
)
def test_rp05_redact_troca_so_o_valor_sensivel(entrada: str, esperado: str) -> None:
    assert redact(entrada) == esperado
