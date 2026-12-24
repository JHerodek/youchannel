"""IDs OAuth digitados na tela Configurações (FP-T03): validação no motor."""

from __future__ import annotations

import pytest

from youchannel_engine.api.v1.settings import ConfiguracoesIn
from youchannel_engine.settings_store import CHAVES_DOS_IDS_OAUTH, valida


@pytest.mark.parametrize("chave", CHAVES_DOS_IDS_OAUTH)
def test_fp_t03_id_oauth_aparado_e_vazio_e_aceito(chave: str) -> None:
    valor = "https://x.dev/cb" if chave == "oauth_callback_url" else "abc123"
    assert valida(chave, f"  {valor}  ") == valor
    assert valida(chave, "   ") == ""


def test_fp_t03_callback_so_aceita_https() -> None:
    assert valida("oauth_callback_url", "https://callback.exemplo.dev/x") == (
        "https://callback.exemplo.dev/x"
    )
    with pytest.raises(ValueError, match="https"):
        valida("oauth_callback_url", "http://127.0.0.1/x")


def test_fp_t03_id_longo_demais_e_recusado() -> None:
    with pytest.raises(ValueError, match="200"):
        valida("oauth_meta_app_id", "x" * 201)


def test_fp_t03_api_aceita_as_quatro_chaves_e_recusa_outras() -> None:
    corpo = ConfiguracoesIn(oauth_google_client_id="g", oauth_callback_url="https://x.dev")
    assert corpo.oauth_google_client_id == "g"
    with pytest.raises(ValueError):
        ConfiguracoesIn(oauth_qualquer="x")  # type: ignore[call-arg]
