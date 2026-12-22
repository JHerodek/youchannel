"""Contrato da recusa da OpenAI (R18-07): `json_object` sem a palavra "json" nas mensagens é 400.

A resposta gravada segue o formato de erro documentado da API; nenhuma chamada real é feita.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from youchannel_engine.comments.analysis.analise import (
    prompt_de_classificacao,
    prompt_de_temas,
)
from youchannel_engine.core.config import Settings
from youchannel_engine.db.migrate import migrate_database
from youchannel_engine.main import create_app
from youchannel_engine.pipeline.metadata.factory import criar_cliente
from youchannel_engine.pipeline.metadata.http import LLMRejectedError
from youchannel_engine.pipeline.metadata.prompts import monta_prompt
from youchannel_engine.pipeline.metadata.types import NETWORKS

RECUSA = (Path(__file__).parent / "openai_erro_400_sem_json.json").read_bytes()
TOKEN = "token-de-teste-da-sessao"


class OpenAIGravada:
    """Aplica a regra da API: sem "json" nas mensagens, devolve o 400 gravado."""

    def __init__(self) -> None:
        self.status: list[int] = []

    def __call__(
        self, url: str, cabecalhos: dict[str, str], corpo: bytes, timeout: float
    ) -> tuple[int, dict[str, str], bytes]:
        pedido = json.loads(corpo)
        assert pedido["response_format"] == {"type": "json_object"}
        if "json" not in json.dumps(pedido["messages"]).lower():
            self.status.append(400)
            return 400, {}, RECUSA
        self.status.append(200)
        return 200, {}, b'{"choices": [{"message": {"content": "{}"}}]}'


def test_r18_07_recusa_gravada_e_definitiva() -> None:
    assert "json" in json.loads(RECUSA)["error"]["message"]
    cliente = criar_cliente("openai", "chave-falsa", "m", post=OpenAIGravada())
    with pytest.raises(LLMRejectedError, match="400"):
        cliente.complete("Responda com a palavra ok.", "teste")


def test_r18_07_prompts_citam_json() -> None:
    post = OpenAIGravada()
    cliente = criar_cliente("openai", "chave-falsa", "m", post=post)
    prompts = [monta_prompt(rede, "pt", "a.mp4", "fala") for rede in NETWORKS]  # type: ignore[arg-type]
    prompts += [prompt_de_classificacao(["oi"]), prompt_de_temas(["oi"])]
    for sistema, usuario in prompts:
        cliente.complete(sistema, usuario)
    assert post.status == [200] * len(prompts)


def test_r18_07_teste_da_chave_cita_json(tmp_path: Path) -> None:
    migrate_database(tmp_path)
    app = create_app(Settings(port=8765, session_token=TOKEN, data_dir=tmp_path))
    post = OpenAIGravada()
    app.state.llm_post = post
    resposta = TestClient(app).post(
        "/api/v1/settings/llm-key/teste",
        json={"api_key": "k", "provider": "openai", "model": "m"},
        headers={"Authorization": f"Bearer {TOKEN}"},
    )
    assert resposta.status_code == 200
    assert post.status == [200]
