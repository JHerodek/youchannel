"""Adaptador do LinkedIn com respostas gravadas (RF-24, RN-11, RN-06). Sem chamada real."""

from __future__ import annotations

import json
from collections.abc import Mapping
from datetime import UTC, datetime
from pathlib import Path

import pytest

from youchannel_engine.jobs.errors import QuotaExceededError, TemporaryJobError
from youchannel_engine.publishers.base import PedidoPublicacao, Retomada
from youchannel_engine.publishers.linkedin import LinkedInPublisher
from youchannel_engine.publishers.youtube import PublisherRejectedError

GRAVADAS = Path(__file__).parent
TAMANHO = 4 * 1024 * 1024  # uma faixa de 4 MB, como na doc (firstByte 0, lastByte 4194303)
TOKEN = "AQV.token-de-teste"
PESSOA = "urn:li:person:exemplo123"
VIDEO = "urn:li:video:C5505AQH-oV1qvnFtKA"
POST = "urn:li:share:6844785523593134080"
UPLOAD_URL = (
    "https://www.linkedin.com/dms-uploads/C5505AQH-oV1qvnFtKA/uploadedVideo?sau=exemplo-de-teste"
)
ETAG = '"etag-de-teste"'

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
    descricao="Descrição do vídeo",
    tags=(),
    privacidade="public",
)


def _sequencia_feliz() -> list[Resposta]:
    return [
        _ok("init_ok.json"),  # POST initializeUpload
        (200, {"etag": ETAG}, b""),  # PUT da faixa única
        _ok("video_disponivel.json"),  # POST finalizeUpload (200; o corpo não é lido)
        _ok("video_disponivel.json"),  # GET /rest/videos/{URN}
        (201, {"x-restli-id": POST}, b""),  # POST /rest/posts
    ]


def test_rf24_publica_linkedin(tmp_path: Path) -> None:
    transporte = TransporteGravado(_sequencia_feliz())
    adaptador = LinkedInPublisher(PESSOA, transporte)
    videos: list[str] = []
    publicacoes: list[str] = []
    retomada = Retomada(ao_criar_sessao=videos.append, ao_receber_video=publicacoes.append)

    resultado = adaptador.upload(TOKEN, PEDIDO, _arquivo(tmp_path), retomada)

    assert resultado.external_id == POST
    assert videos == [VIDEO]
    assert publicacoes == [POST]
    metodos = [(metodo, url) for metodo, url, _c, _b in transporte.pedidos]
    assert metodos == [
        ("POST", "https://api.linkedin.com/rest/videos?action=initializeUpload"),
        ("PUT", UPLOAD_URL),
        ("POST", "https://api.linkedin.com/rest/videos?action=finalizeUpload"),
        ("GET", f"https://api.linkedin.com/rest/videos/{VIDEO.replace(':', '%3A')}"),
        ("POST", "https://api.linkedin.com/rest/posts"),
    ]


def test_rf24_parte_vai_sem_token_e_finaliza_com_etag(tmp_path: Path) -> None:
    transporte = TransporteGravado(_sequencia_feliz())
    LinkedInPublisher(PESSOA, transporte).upload(TOKEN, PEDIDO, _arquivo(tmp_path))

    put = transporte.pedidos[1]
    assert "Authorization" not in put[2]
    assert put[3] == (tmp_path / "video-real.mp4").read_bytes()
    finaliza = json.loads(transporte.pedidos[2][3])["finalizeUploadRequest"]
    assert finaliza == {"video": VIDEO, "uploadToken": "", "uploadedPartIds": [ETAG]}


def test_rf24_cabecalhos_de_versao_em_todo_pedido_rest(tmp_path: Path) -> None:
    transporte = TransporteGravado(_sequencia_feliz())
    LinkedInPublisher(PESSOA, transporte).upload(TOKEN, PEDIDO, _arquivo(tmp_path))

    for metodo, url, cabecalhos, _corpo in transporte.pedidos:
        if url.startswith("https://api.linkedin.com/rest/"):
            assert cabecalhos["Linkedin-Version"] == "202611", metodo
            assert cabecalhos["X-Restli-Protocol-Version"] == "2.0.0", metodo
            assert cabecalhos["Authorization"] == f"Bearer {TOKEN}", metodo


def test_rf24_post_leva_pessoa_e_urn_do_video(tmp_path: Path) -> None:
    transporte = TransporteGravado(_sequencia_feliz())
    LinkedInPublisher(PESSOA, transporte).upload(TOKEN, PEDIDO, _arquivo(tmp_path))

    corpo = json.loads(transporte.pedidos[4][3])
    assert corpo["author"] == PESSOA
    assert corpo["content"]["media"] == {"title": "Título do vídeo", "id": VIDEO}
    assert corpo["visibility"] == "PUBLIC"
    assert corpo["lifecycleState"] == "PUBLISHED"


def test_rf24_video_com_falha_de_processamento_nao_publica(tmp_path: Path) -> None:
    transporte = TransporteGravado(
        [
            _ok("init_ok.json"),
            (200, {"etag": ETAG}, b""),
            _ok("video_disponivel.json"),  # finalize (corpo não lido)
            _ok("video_falhou.json"),
        ]
    )

    with pytest.raises(PublisherRejectedError):
        LinkedInPublisher(PESSOA, transporte).upload(TOKEN, PEDIDO, _arquivo(tmp_path))
    assert all(
        url != "https://api.linkedin.com/rest/posts" for _m, url, _c, _b in transporte.pedidos
    )


def test_rf24_video_em_processamento_espera_e_depois_publica(tmp_path: Path) -> None:
    transporte = TransporteGravado(
        [
            _ok("init_ok.json"),
            (200, {"etag": ETAG}, b""),
            _ok("video_disponivel.json"),  # finalize (corpo não lido)
            _ok("video_processando.json"),  # GET: ainda processando
            _ok("video_disponivel.json"),  # GET: disponível
            (201, {"x-restli-id": POST}, b""),
        ]
    )
    esperas: list[float] = []

    LinkedInPublisher(PESSOA, transporte, espera=esperas.append).upload(
        TOKEN, PEDIDO, _arquivo(tmp_path)
    )

    assert len(esperas) == 1


def test_rf24_agendamento_nao_e_suportado(tmp_path: Path) -> None:
    transporte = TransporteGravado([])
    with pytest.raises(NotImplementedError):
        LinkedInPublisher(PESSOA, transporte).schedule(
            TOKEN, PEDIDO, _arquivo(tmp_path), datetime(2027, 1, 1, tzinfo=UTC)
        )
    assert transporte.pedidos == []


def test_rf24_privacidade_nao_publica_chega_a_rede(tmp_path: Path) -> None:
    transporte = TransporteGravado([])
    privado = PedidoPublicacao(titulo="t", descricao="d", privacidade="private")

    with pytest.raises(PublisherRejectedError):
        LinkedInPublisher(PESSOA, transporte).upload(TOKEN, privado, _arquivo(tmp_path))
    assert transporte.pedidos == []


def test_rf24_acima_do_limite_nao_chega_a_rede(tmp_path: Path) -> None:
    transporte = TransporteGravado([])

    with pytest.raises(PublisherRejectedError):
        LinkedInPublisher(PESSOA, transporte, tamanho_maximo=TAMANHO - 1).upload(
            TOKEN, PEDIDO, _arquivo(tmp_path)
        )
    assert transporte.pedidos == []


def test_rf24_retomada_nao_reenvia_post_confirmado(tmp_path: Path) -> None:
    transporte = TransporteGravado([])

    resultado = LinkedInPublisher(PESSOA, transporte).upload(
        TOKEN, PEDIDO, _arquivo(tmp_path), Retomada(video_id=POST)
    )

    assert resultado.external_id == POST
    assert transporte.pedidos == []


def test_rf24_token_recusado_vira_temporario(tmp_path: Path) -> None:
    transporte = TransporteGravado([_erro(401, "erro_token.json")])

    with pytest.raises(TemporaryJobError):
        LinkedInPublisher(PESSOA, transporte).upload(TOKEN, PEDIDO, _arquivo(tmp_path))


def test_rf24_limite_de_uso_vira_quota(tmp_path: Path) -> None:
    transporte = TransporteGravado([_erro(429, "erro_limite.json")])

    with pytest.raises(QuotaExceededError):
        LinkedInPublisher(PESSOA, transporte).upload(TOKEN, PEDIDO, _arquivo(tmp_path))


def test_rf24_permissao_negada_e_recusa_definitiva(tmp_path: Path) -> None:
    transporte = TransporteGravado([_erro(403, "erro_recusa.json")])

    with pytest.raises(PublisherRejectedError):
        LinkedInPublisher(PESSOA, transporte).upload(TOKEN, PEDIDO, _arquivo(tmp_path))


def test_rf24_urn_de_pessoa_invalido_falha_cedo() -> None:
    with pytest.raises(ValueError):
        LinkedInPublisher("urn:li:organization:1", TransporteGravado([]))


def test_rf24_status_post_existente() -> None:
    transporte = TransporteGravado([(200, {}, b"{}")])

    assert LinkedInPublisher(PESSOA, transporte).status(TOKEN, POST).existe is True


def test_rf24_status_post_inexistente() -> None:
    transporte = TransporteGravado([_erro(404, "erro_recusa.json")])

    assert LinkedInPublisher(PESSOA, transporte).status(TOKEN, POST).existe is False


def test_rf24_resposta_gravada_e_json_valido() -> None:
    for nome in sorted(GRAVADAS.glob("*.json")):
        json.loads(nome.read_bytes())
