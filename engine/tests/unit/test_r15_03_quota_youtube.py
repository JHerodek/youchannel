"""R15-03: motivos de quota e de limite de taxa do YouTube valem com HTTP 400 e 403 (RN-06)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from youchannel_engine.comments.youtube import ColetorDeComentariosYouTube, ErroDeComentarios
from youchannel_engine.jobs.errors import QuotaExceededError
from youchannel_engine.publishers.base import PedidoPublicacao
from youchannel_engine.publishers.youtube import PublisherRejectedError, YouTubePublisher

MOTIVOS = (
    "quotaExceeded",
    "uploadLimitExceeded",
    "dailyLimitExceeded",
    "rateLimitExceeded",
    "userRateLimitExceeded",
)


def _transporte(status: int, motivo: str):  # type: ignore[no-untyped-def]
    corpo = json.dumps({"error": {"code": status, "errors": [{"reason": motivo}]}}).encode()

    def responde(*_args: object) -> tuple[int, dict[str, str], bytes]:
        return status, {}, corpo

    return responde


def _envia(tmp_path: Path, status: int, motivo: str) -> None:
    arquivo = tmp_path / "video.mp4"
    arquivo.write_bytes(b"x" * 16)
    publisher = YouTubePublisher(_transporte(status, motivo))
    publisher.upload("token", PedidoPublicacao(titulo="t", descricao="d"), arquivo)


def _le_comentarios(status: int, motivo: str) -> None:
    ColetorDeComentariosYouTube(_transporte(status, motivo)).pagina("token", "canal")


@pytest.mark.parametrize("status", [400, 403])
@pytest.mark.parametrize("motivo", MOTIVOS)
def test_rn06_upload_com_motivo_de_quota_vira_aguardando_quota(
    tmp_path: Path, status: int, motivo: str
) -> None:
    with pytest.raises(QuotaExceededError):
        _envia(tmp_path, status, motivo)


@pytest.mark.parametrize("status", [400, 403])
@pytest.mark.parametrize("motivo", MOTIVOS)
def test_rn06_comentarios_com_motivo_de_quota_vira_aguardando_quota(
    status: int, motivo: str
) -> None:
    with pytest.raises(QuotaExceededError):
        _le_comentarios(status, motivo)


@pytest.mark.parametrize(("status", "motivo"), [(400, "invalidTitle"), (403, "forbidden")])
def test_rn06_outros_motivos_continuam_recusa_definitiva(
    tmp_path: Path, status: int, motivo: str
) -> None:
    with pytest.raises(PublisherRejectedError):
        _envia(tmp_path, status, motivo)
    with pytest.raises(ErroDeComentarios):
        _le_comentarios(status, motivo)
