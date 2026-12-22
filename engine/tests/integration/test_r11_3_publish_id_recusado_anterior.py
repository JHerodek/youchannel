"""R11-3: publish_id recusado vindo de `previous_upload_url` não pode travar a publicação."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi import FastAPI
from test_r7_1_sem_duplicar import _publicar_agora, app
from test_r9_3_publish_id_recusado import (
    PUBLISH_ID,
    TikTokFalso,
    _envia,
    _erro,
    _publicacao,
    _semeia,
)

from youchannel_engine.publishers.tiktok import ULTIMA_PARTE_ENVIADA
from youchannel_engine.publishers.youtube import PublisherRejectedError

__all__ = ["app"]


def test_r11_3_publish_id_recusado_de_previous_upload_url_nao_trava_a_publicacao(
    app: FastAPI, tmp_path: Path
) -> None:
    pid = _semeia(app, tmp_path, previous_upload_url=f"{ULTIMA_PARTE_ENVIADA}{PUBLISH_ID}")
    rede = TikTokFalso(_erro(400, "invalid_publish_id"))

    with pytest.raises(PublisherRejectedError):
        _envia(app, pid, rede)

    assert rede.rotas == ["status/fetch/"]  # sem reenvio automático (R9-3)
    publicacao, tentativas = _publicacao(app, pid)
    assert publicacao.state == "falhou"
    assert tentativas[-1].error_code == "publish_id_desconhecido"
    assert publicacao.upload_url is None
    assert publicacao.previous_upload_url is None
    assert publicacao.external_id is None

    _publicar_agora(app, pid)
    _envia(app, pid, rede)

    assert rede.rotas[1:] == ["video/init/", "PUT", "status/fetch/"]
    assert _publicacao(app, pid)[0].state == "publicado"
