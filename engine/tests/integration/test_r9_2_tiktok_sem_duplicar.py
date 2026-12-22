"""R9-2: no TikTok, trocar etapas ou recriar publicação cancelada não publica duas vezes."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from fastapi import FastAPI
from sqlalchemy.orm import Session
from test_r7_1_sem_duplicar import TAMANHO, _envia, _publicar_agora, _resultado, _semeia, app
from test_r8_2_etapas_e_cancelada import _cancela_e_agenda_de_novo, _perde_resposta, _troca_etapas

from youchannel_engine.db.models import Item, Publication
from youchannel_engine.jobs.errors import TemporaryJobError
from youchannel_engine.publishers.tiktok import TikTokPublisher

__all__ = ["app"]

Resposta = tuple[int, dict[str, str], bytes]


class TikTokFalso:
    """Recebe o arquivo inteiro e perde a resposta da primeira última parte."""

    def __init__(self) -> None:
        self.inits: list[str] = []
        self.recebidos: list[str] = []
        self.consultas = 0

    def __call__(
        self, metodo: str, url: str, cabecalhos: dict[str, str], corpo: bytes, timeout: float
    ) -> Resposta:
        if url.endswith("/video/init/"):
            publish_id = f"pub-{len(self.inits) + 1}"
            self.inits.append(publish_id)
            return _ok({"publish_id": publish_id, "upload_url": f"https://up.example/{publish_id}"})
        if metodo == "PUT":
            self.recebidos.append(url)
            if len(self.recebidos) == 1:
                raise TemporaryJobError("timeout")
            return 201, {}, b""
        self.consultas += 1
        if self.consultas == 1:  # a rede ainda processa o envio antigo, já completo
            return _ok({"status": "PROCESSING_UPLOAD", "uploaded_bytes": TAMANHO})
        return _ok({"status": "PUBLISH_COMPLETE"})


def _ok(dados: dict[str, object]) -> Resposta:
    return 200, {}, json.dumps({"data": dados, "error": {"code": "ok"}}).encode()


def _derivado_cresce(app: FastAPI, publicacao_id: int) -> None:
    """A edição refeita gera um arquivo maior que o da sessão antiga."""
    with Session(app.state.engine) as session:
        item_id = session.get_one(Publication, publicacao_id).item_id
        Path(session.get_one(Item, item_id).source_path).write_bytes(b"y" * TAMANHO * 2)


@pytest.fixture
def cenario(app: FastAPI, tmp_path: Path) -> tuple[TikTokFalso, TikTokPublisher, int]:
    rede = TikTokFalso()
    adaptador = TikTokPublisher(rede, espera=lambda _s: None)
    pid = _semeia(app, tmp_path, "tiktok")
    _perde_resposta(app, pid, adaptador)
    return rede, adaptador, pid


def test_r9_2_tiktok_trocar_etapas_nao_envia_de_novo(
    app: FastAPI, cenario: tuple[TikTokFalso, TikTokPublisher, int]
) -> None:
    rede, adaptador, pid = cenario

    _troca_etapas(app, pid)
    _derivado_cresce(app, pid)
    _publicar_agora(app, pid)
    _envia(app, pid, adaptador)

    assert rede.inits == ["pub-1"]
    assert len(rede.recebidos) == 1
    assert _resultado(app, pid) == ("publicado", "pub-1")


def test_r9_2_tiktok_cancelada_e_agendada_de_novo_nao_envia_de_novo(
    app: FastAPI, cenario: tuple[TikTokFalso, TikTokPublisher, int]
) -> None:
    rede, adaptador, pid = cenario

    nova = _cancela_e_agenda_de_novo(app, pid, "tiktok")
    _derivado_cresce(app, nova)
    _envia(app, nova, adaptador)

    assert rede.inits == ["pub-1"]
    assert len(rede.recebidos) == 1
    assert _resultado(app, nova) == ("publicado", "pub-1")
