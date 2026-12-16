"""Adaptador do Facebook com respostas gravadas (RF-23, RN-11, RN-06). Sem chamada real."""

from __future__ import annotations

import json
from collections.abc import Mapping
from datetime import UTC, datetime, timedelta
from pathlib import Path
from urllib.parse import parse_qsl

import pytest

from youchannel_engine.jobs.errors import QuotaExceededError, TemporaryJobError
from youchannel_engine.publishers.base import PedidoPublicacao, Retomada
from youchannel_engine.publishers.facebook import FacebookPublisher
from youchannel_engine.publishers.youtube import PublisherRejectedError

GRAVADAS = Path(__file__).parent
TAMANHO = 2048
BLOCO = 1024
TOKEN = "EAAG.token-de-usuario-de-teste"
APP_ID = "900000000000001"
PAGINA = "1029384756001"
VIDEO = "102938475600001"
AGORA = datetime(2026, 12, 16, 12, 0, tzinfo=UTC)

Pedido = tuple[str, str, dict[str, str], bytes]
Resposta = tuple[int, Mapping[str, str], bytes]


def _gravada(nome: str) -> bytes:
    return (GRAVADAS / nome).read_bytes()


class TransporteGravado:
    """Devolve respostas em ordem e guarda cada pedido para conferir o protocolo."""

    def __init__(self, respostas: list[Resposta]) -> None:
        self._respostas = list(respostas)
        self.pedidos: list[Pedido] = []

    def __call__(
        self, metodo: str, url: str, cabecalhos: dict[str, str], corpo: bytes, timeout: float
    ) -> Resposta:
        self.pedidos.append((metodo, url, dict(cabecalhos), bytes(corpo)))
        return self._respostas.pop(0)


def _ok(nome: str) -> Resposta:
    return 200, {}, _gravada(nome)


def _erro(status: int, nome: str) -> Resposta:
    return status, {}, _gravada(nome)


def _arquivo(tmp_path: Path) -> Path:
    arquivo = tmp_path / "video-real.mp4"
    arquivo.write_bytes(bytes(range(256)) * (TAMANHO // 256))
    return arquivo


PEDIDO = PedidoPublicacao(
    titulo="Título do vídeo",
    descricao="Descrição do vídeo #teste",
    tags=(),
    privacidade="public",
)


def _sequencia_feliz() -> list[Resposta]:
    return [
        _ok("me_accounts.json"),  # GET /me/accounts
        _ok("sessao_criada.json"),  # POST /{APP_ID}/uploads
        _ok("bloco_ok.json"),  # POST /{sessão}, um bloco
        _ok("publicacao.json"),  # POST /{PAGE_ID}/videos
    ]


def _campos(corpo: bytes) -> dict[str, str]:
    return dict(parse_qsl(corpo.decode("utf-8")))


def test_rf23_publica_facebook(tmp_path: Path) -> None:
    transporte = TransporteGravado(_sequencia_feliz())
    adaptador = FacebookPublisher(APP_ID, transporte, chunk_bytes=TAMANHO)
    sessao_criada: list[str] = []
    video_recebido: list[str] = []
    retomada = Retomada(
        ao_criar_sessao=sessao_criada.append, ao_receber_video=video_recebido.append
    )

    resultado = adaptador.upload(TOKEN, PEDIDO, _arquivo(tmp_path), retomada)

    assert resultado.external_id == VIDEO
    assert video_recebido == [VIDEO]
    assert sessao_criada == ["upload:MTpjZmlsZTox"]
    metodos = [(metodo, url) for metodo, url, _c, _b in transporte.pedidos]
    assert metodos == [
        ("GET", "https://graph.facebook.com/v27.0/me/accounts?fields=id,access_token"),
        ("POST", f"https://graph.facebook.com/v27.0/{APP_ID}/uploads"),
        ("POST", "https://graph.facebook.com/v27.0/upload:MTpjZmlsZTox"),
        ("POST", f"https://graph-video.facebook.com/v27.0/{PAGINA}/videos"),
    ]
    # Sessão e bytes usam o token de usuário; a publicação usa o token da Página (doc do upload).
    assert transporte.pedidos[1][2]["Authorization"] == f"Bearer {TOKEN}"
    assert transporte.pedidos[2][2]["Authorization"] == f"OAuth {TOKEN}"
    assert transporte.pedidos[3][2]["Authorization"] == "Bearer EAAG-pagina-de-teste"
    # O nome local do arquivo não vai à rede.
    assert b"video-real" not in transporte.pedidos[1][3]
    campos = _campos(transporte.pedidos[3][3])
    assert campos == {
        "title": "Título do vídeo",
        "description": "Descrição do vídeo #teste",
        "fbuploader_video_file_chunk": "2:c2FtcGxlLWhhbmRsZQ==",
    }


def test_rf23_agenda_facebook_com_agendamento_nativo(tmp_path: Path) -> None:
    transporte = TransporteGravado(_sequencia_feliz())
    adaptador = FacebookPublisher(APP_ID, transporte, chunk_bytes=TAMANHO, agora=lambda: AGORA)
    publicar_em = AGORA + timedelta(days=2)

    resultado = adaptador.schedule(TOKEN, PEDIDO, _arquivo(tmp_path), publicar_em)

    assert resultado.external_id == VIDEO
    campos = _campos(transporte.pedidos[3][3])
    assert campos["published"] == "false"
    assert campos["scheduled_publish_time"] == str(int(publicar_em.timestamp()))


@pytest.mark.parametrize("deslocamento", [timedelta(minutes=5), timedelta(days=200)])
def test_rf23_agenda_fora_da_janela_nao_chega_a_rede(
    tmp_path: Path, deslocamento: timedelta
) -> None:
    transporte = TransporteGravado([])
    adaptador = FacebookPublisher(APP_ID, transporte, agora=lambda: AGORA)

    with pytest.raises(PublisherRejectedError):
        adaptador.schedule(TOKEN, PEDIDO, _arquivo(tmp_path), AGORA + deslocamento)
    assert transporte.pedidos == []


def test_rf23_retomada_nao_reenvia_video_confirmado(tmp_path: Path) -> None:
    transporte = TransporteGravado([])
    adaptador = FacebookPublisher(APP_ID, transporte)

    resultado = adaptador.upload(TOKEN, PEDIDO, _arquivo(tmp_path), Retomada(video_id=VIDEO))

    assert resultado.external_id == VIDEO
    assert transporte.pedidos == []


def test_rf23_token_recusado_vira_temporario(tmp_path: Path) -> None:
    transporte = TransporteGravado([_erro(400, "erro_token.json")])
    adaptador = FacebookPublisher(APP_ID, transporte)

    with pytest.raises(TemporaryJobError):
        adaptador.upload(TOKEN, PEDIDO, _arquivo(tmp_path))


def test_rf23_limite_de_uso_vira_quota(tmp_path: Path) -> None:
    transporte = TransporteGravado([_erro(400, "erro_limite.json")])
    adaptador = FacebookPublisher(APP_ID, transporte)

    with pytest.raises(QuotaExceededError):
        adaptador.upload(TOKEN, PEDIDO, _arquivo(tmp_path))


def test_rf23_permissao_negada_e_recusa_definitiva(tmp_path: Path) -> None:
    transporte = TransporteGravado([_ok("me_accounts.json"), _erro(403, "erro_recusa.json")])
    adaptador = FacebookPublisher(APP_ID, transporte)

    with pytest.raises(PublisherRejectedError):
        adaptador.upload(TOKEN, PEDIDO, _arquivo(tmp_path))


def test_rf23_status_confirma_video_existente() -> None:
    transporte = TransporteGravado([_ok("me_accounts.json"), _ok("video_existe.json")])
    adaptador = FacebookPublisher(APP_ID, transporte)

    estado = adaptador.status(TOKEN, VIDEO)

    assert estado.existe is True


def test_rf23_status_video_inexistente() -> None:
    transporte = TransporteGravado(
        [_ok("me_accounts.json"), _erro(400, "erro_objeto_inexistente.json")]
    )
    adaptador = FacebookPublisher(APP_ID, transporte)

    assert adaptador.status(TOKEN, VIDEO).existe is False


def test_rf23_resposta_gravada_e_json_valido() -> None:
    for nome in sorted(GRAVADAS.glob("*.json")):
        json.loads(nome.read_bytes())
