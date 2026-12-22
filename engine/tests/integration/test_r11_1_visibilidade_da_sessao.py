"""R11-1: sessão aberta com outra visibilidade não é retomada (RN-11, R2-A8, FC2-T12, RF-08)."""

from __future__ import annotations

import json
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from fastapi import FastAPI
from sqlalchemy.orm import Session
from test_r7_1_sem_duplicar import TOKEN, Resposta, _envia, _resultado, _semeia

from youchannel_engine import settings_store
from youchannel_engine.core.config import Settings
from youchannel_engine.db.migrate import migrate_database
from youchannel_engine.db.models import Publication
from youchannel_engine.jobs.errors import TemporaryJobError
from youchannel_engine.main import create_app
from youchannel_engine.publishers.youtube import YouTubePublisher


@pytest.fixture
def app(tmp_path: Path) -> Iterator[FastAPI]:
    dados = tmp_path / "dados"
    migrate_database(dados)
    aplicacao = create_app(Settings(port=8765, session_token=TOKEN, data_dir=dados))
    yield aplicacao
    aplicacao.state.engine.dispose()


class YouTubeSemRede:
    """Abre sessões; a rede cai antes de o primeiro byte chegar."""

    def __init__(self, video_da_sessao_antiga: bool = False) -> None:
        self.sessoes: list[tuple[str, dict[str, Any]]] = []
        self.enviadas: list[str] = []
        self.caiu = True
        self.video_da_sessao_antiga = video_da_sessao_antiga

    def __call__(
        self, metodo: str, url: str, cabecalhos: dict[str, str], corpo: bytes, timeout: float
    ) -> Resposta:
        if metodo == "POST":
            sessao = f"https://upload.example/sessao-{len(self.sessoes) + 1}"
            self.sessoes.append((sessao, json.loads(corpo)["status"]))
            return 200, {"Location": sessao}, b""
        if self.caiu:
            raise TemporaryJobError("rede fora")
        if cabecalhos["Content-Range"].startswith("bytes */"):
            if self.video_da_sessao_antiga and url == self.sessoes[0][0]:
                return 200, {}, b'{"id": "video000001"}'
            return 308, {}, b""
        self.enviadas.append(url)
        return 200, {}, b'{"id": "video000002"}'


def _altera(app: FastAPI, publicacao_id: int, **valores: object) -> None:
    with Session(app.state.engine) as session:
        publicacao = session.get(Publication, publicacao_id)
        assert publicacao is not None
        for nome, valor in valores.items():
            setattr(publicacao, nome, valor)
        session.commit()


def _queda_e_troca_para_private(
    app: FastAPI, tmp_path: Path, rede: YouTubeSemRede, adaptador: YouTubePublisher
) -> int:
    settings_store.gravar(app.state.engine, {"youtube_visibility": "public"})
    pid = _semeia(app, tmp_path, "youtube")
    _altera(app, pid, scheduled_for=datetime.now(UTC) + timedelta(hours=1))
    with pytest.raises(TemporaryJobError):
        _envia(app, pid, adaptador)  # envio antecipado: sessão public + publishAt
    assert "publishAt" in rede.sessoes[0][1]

    settings_store.gravar(app.state.engine, {"youtube_visibility": "private"})
    _envia(app, pid, adaptador, 1)  # sem agendamento nativo: volta a `agendado`
    assert _resultado(app, pid)[0] == "agendado"

    # O horário chega (e o `publishAt` antigo vence).
    _altera(app, pid, state="enfileirada", scheduled_for=datetime.now(UTC) - timedelta(seconds=1))
    rede.caiu = False
    return pid


def test_r11_1_sessao_publica_nao_e_retomada_com_visibilidade_private(
    app: FastAPI, tmp_path: Path
) -> None:
    rede = YouTubeSemRede()
    adaptador = YouTubePublisher(rede)
    pid = _queda_e_troca_para_private(app, tmp_path, rede, adaptador)

    _envia(app, pid, adaptador, 1)

    assert [status for _url, status in rede.sessoes[1:]] == [
        {"privacyStatus": "private", "selfDeclaredMadeForKids": False}
    ]
    assert rede.enviadas == ["https://upload.example/sessao-2"]
    assert _resultado(app, pid) == ("publicado", "video000002")


def test_r11_1_sessao_antiga_que_virou_video_nao_e_enviada_de_novo(
    app: FastAPI, tmp_path: Path
) -> None:
    rede = YouTubeSemRede(video_da_sessao_antiga=True)
    adaptador = YouTubePublisher(rede)
    pid = _queda_e_troca_para_private(app, tmp_path, rede, adaptador)

    _envia(app, pid, adaptador, 1)

    assert len(rede.sessoes) == 1  # RN-11
    assert rede.enviadas == []
    assert _resultado(app, pid) == ("publicado", "video000001")
