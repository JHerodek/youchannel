"""Adaptador YouTube com respostas gravadas (RF-08, RF-27, RN-11). Nenhuma chamada real à rede."""

from __future__ import annotations

import json
from collections.abc import Mapping
from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path

import pytest

from youchannel_engine.jobs.errors import QuotaExceededError, TemporaryJobError
from youchannel_engine.publishers.base import PedidoPublicacao, Retomada
from youchannel_engine.publishers.youtube import (
    CAPA_INTERVALO_PROCESSAMENTO_S,
    CAPA_TENTATIVAS_PROCESSAMENTO,
    PublisherRejectedError,
    YouTubePublisher,
)

GRAVADAS = Path(__file__).parent
TAMANHO = 2048
BLOCO = 1024
TOKEN = "ya29.token-de-teste"
VIDEO_ID = "c0ntr4tVid01"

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


def _sessao(url: str = "https://upload.example/sessao-1") -> Resposta:
    return 200, {"Location": url}, b""


def _progresso(ate: int) -> Resposta:
    if ate == 0:
        return 308, {}, b""  # sem Range: nenhum byte confirmado
    return 308, {"Range": f"bytes=0-{ate - 1}"}, b""


def _final() -> Resposta:
    return 200, {}, _gravada("recurso_video.json")


def _arquivo(tmp_path: Path) -> Path:
    arquivo = tmp_path / "saida.mp4"
    arquivo.write_bytes(bytes(range(256)) * (TAMANHO // 256))
    return arquivo


PEDIDO = PedidoPublicacao(
    titulo="Título de teste",
    descricao="Descrição de teste",
    tags=("teste", "contrato"),
    privacidade="public",
)


def test_rf08_upload_retomavel(tmp_path: Path) -> None:
    transporte = TransporteGravado([_sessao(), _progresso(0), _progresso(BLOCO), _final()])
    adaptador = YouTubePublisher(transporte, chunk_bytes=BLOCO)

    resultado = adaptador.upload(TOKEN, PEDIDO, _arquivo(tmp_path))

    assert resultado.external_id == VIDEO_ID
    metodo, url, _cab, corpo = transporte.pedidos[0]
    assert metodo == "POST"
    assert "uploadType=resumable" in url
    recurso = json.loads(corpo)
    assert recurso["snippet"]["title"] == "Título de teste"
    assert recurso["status"]["privacyStatus"] == "public"
    assert "publishAt" not in recurso["status"]
    # Dois blocos de 1024 bytes, cada um com seu Content-Range, depois de consultar o progresso.
    assert transporte.pedidos[1][2]["Content-Range"] == f"bytes */{TAMANHO}"
    assert transporte.pedidos[2][2]["Content-Range"] == f"bytes 0-{BLOCO - 1}/{TAMANHO}"
    assert transporte.pedidos[3][2]["Content-Range"] == f"bytes {BLOCO}-{TAMANHO - 1}/{TAMANHO}"


def test_rf27_retoma_upload(tmp_path: Path) -> None:
    arquivo = _arquivo(tmp_path)
    guardada: list[str] = []
    primeira = TransporteGravado(
        [
            _sessao(),
            _progresso(0),
            (503, {}, b""),  # cai no meio do primeiro bloco
        ]
    )
    retomada = Retomada(ao_criar_sessao=guardada.append)
    with pytest.raises(TemporaryJobError):
        YouTubePublisher(primeira, chunk_bytes=BLOCO).upload(TOKEN, PEDIDO, arquivo, retomada)
    assert guardada == ["https://upload.example/sessao-1"]

    # Reinício: a sessão guardada volta, a rede confirma o primeiro bloco e o envio continua dele.
    segunda = TransporteGravado([_progresso(BLOCO), _final()])
    retomada_nova = Retomada(sessao=guardada[0])
    resultado = YouTubePublisher(segunda, chunk_bytes=BLOCO).upload(
        TOKEN, PEDIDO, arquivo, retomada_nova
    )

    assert resultado.external_id == VIDEO_ID
    assert all(metodo == "PUT" for metodo, *_ in segunda.pedidos)  # sem nova sessão
    assert segunda.pedidos[1][2]["Content-Range"] == f"bytes {BLOCO}-{TAMANHO - 1}/{TAMANHO}"
    assert segunda.pedidos[1][3] == arquivo.read_bytes()[BLOCO:]


def test_rf27_sessao_expirada_inicia_outra(tmp_path: Path) -> None:
    transporte = TransporteGravado(
        [
            (404, {}, b""),  # sessão expirada na rede
            _sessao("https://upload.example/sessao-2"),
            _progresso(0),
            _final(),
        ]
    )
    resultado = YouTubePublisher(transporte, chunk_bytes=TAMANHO).upload(
        TOKEN, PEDIDO, _arquivo(tmp_path), Retomada(sessao="https://upload.example/velha")
    )
    assert resultado.external_id == VIDEO_ID
    assert transporte.pedidos[1][0] == "POST"


def test_rn11_sem_duplicidade(tmp_path: Path) -> None:
    arquivo = _arquivo(tmp_path)
    recebidos: list[str] = []
    transporte = TransporteGravado([_sessao(), _progresso(0), _final()])
    retomada = Retomada(ao_receber_video=recebidos.append)
    adaptador = YouTubePublisher(transporte, chunk_bytes=TAMANHO)
    adaptador.upload(TOKEN, PEDIDO, arquivo, retomada)
    assert recebidos == [VIDEO_ID]

    # Retentativa com o ID já guardado: nenhuma requisição à rede (RN-11).
    sem_rede = TransporteGravado([])
    resultado = YouTubePublisher(sem_rede, chunk_bytes=TAMANHO).upload(
        TOKEN, PEDIDO, arquivo, Retomada(video_id=VIDEO_ID)
    )
    assert resultado.external_id == VIDEO_ID
    assert sem_rede.pedidos == []


def test_rf08_agendamento_nativo_com_publish_at(tmp_path: Path) -> None:
    fuso = timezone(timedelta(hours=-3))
    horario = datetime(2026, 12, 20, 12, 0, tzinfo=fuso)
    transporte = TransporteGravado([_sessao(), _progresso(0), _final()])
    YouTubePublisher(transporte, chunk_bytes=TAMANHO).schedule(
        TOKEN, PEDIDO, _arquivo(tmp_path), horario
    )
    recurso = json.loads(transporte.pedidos[0][3])
    assert recurso["status"]["privacyStatus"] == "private"
    assert recurso["status"]["publishAt"] == "2026-12-20T15:00:00Z"
    assert horario.astimezone(UTC).hour == 15


def test_agendamento_sem_fuso_e_recusado(tmp_path: Path) -> None:
    transporte = TransporteGravado([])
    with pytest.raises(ValueError, match="fuso"):
        YouTubePublisher(transporte).schedule(
            TOKEN, PEDIDO, _arquivo(tmp_path), datetime(2026, 12, 20, 12, 0)
        )


def test_token_so_no_cabecalho_de_autorizacao(tmp_path: Path) -> None:
    transporte = TransporteGravado([_sessao(), _progresso(0), _final()])
    YouTubePublisher(transporte, chunk_bytes=TAMANHO).upload(TOKEN, PEDIDO, _arquivo(tmp_path))
    for _metodo, url, cabecalhos, corpo in transporte.pedidos:
        assert TOKEN not in url
        assert TOKEN not in corpo.decode("latin-1")
        assert cabecalhos["Authorization"] == f"Bearer {TOKEN}"


def test_erros_da_rede_viram_falhas_da_fila(tmp_path: Path) -> None:
    quota = TransporteGravado([(403, {}, _gravada("erro_quota.json"))])
    with pytest.raises(QuotaExceededError):
        YouTubePublisher(quota).upload(TOKEN, PEDIDO, _arquivo(tmp_path))

    token = TransporteGravado([(401, {}, _gravada("erro_token.json"))])
    with pytest.raises(TemporaryJobError, match="401"):
        YouTubePublisher(token).upload(TOKEN, PEDIDO, _arquivo(tmp_path))

    recusa = TransporteGravado([(400, {}, b'{"error": {"errors": [{"reason": "invalidTitle"}]}}')])
    with pytest.raises(PublisherRejectedError, match="invalidTitle"):
        YouTubePublisher(recusa).upload(TOKEN, PEDIDO, _arquivo(tmp_path))


def test_status_com_video_existente_e_ausente() -> None:
    existe = TransporteGravado([(200, {}, _gravada("status_video.json"))])
    estado = YouTubePublisher(existe).status(TOKEN, VIDEO_ID)
    assert estado.existe and estado.processamento == "succeeded"
    assert estado.publica_em == "2026-12-20T15:00:00Z"

    ausente = TransporteGravado([(200, {}, _gravada("status_vazio.json"))])
    assert YouTubePublisher(ausente).status(TOKEN, VIDEO_ID).existe is False


def test_rf20_envia_capa_youtube(tmp_path: Path) -> None:
    imagem = tmp_path / "capa.jpg"
    imagem.write_bytes(b"\xff\xd8\xff" + bytes(200))
    transporte = TransporteGravado(
        [(200, {}, _gravada("status_video.json")), (200, {}, _gravada("capa_ok.json"))]
    )

    YouTubePublisher(transporte, espera=lambda _s: None).definir_capa(TOKEN, VIDEO_ID, imagem)

    assert transporte.pedidos[0][0] == "GET"
    metodo, url, cabecalhos, corpo = transporte.pedidos[1]
    assert metodo == "POST"
    assert "thumbnails/set" in url
    assert "uploadType=media" in url
    assert f"videoId={VIDEO_ID}" in url
    assert cabecalhos["Content-Type"] == "image/jpeg"
    assert corpo == imagem.read_bytes()


def test_rf20_capa_com_quota_esgotada_vira_quota(tmp_path: Path) -> None:
    imagem = tmp_path / "capa.png"
    imagem.write_bytes(b"\x89PNG" + bytes(200))
    transporte = TransporteGravado(
        [(200, {}, _gravada("status_video.json")), (403, {}, _gravada("erro_quota.json"))]
    )

    with pytest.raises(QuotaExceededError):
        YouTubePublisher(transporte, espera=lambda _s: None).definir_capa(TOKEN, VIDEO_ID, imagem)


def _video_em_processamento(status: str) -> Resposta:
    corpo = json.dumps(
        {
            "items": [
                {
                    "status": {"privacyStatus": "public"},
                    "processingDetails": {"processingStatus": status},
                }
            ]
        }
    ).encode()
    return 200, {}, corpo


def test_rf20_capa_espera_o_processamento_antes_de_enviar(tmp_path: Path) -> None:
    imagem = tmp_path / "capa.jpg"
    imagem.write_bytes(b"\xff\xd8\xff" + bytes(200))
    esperas: list[float] = []
    respostas = [
        _video_em_processamento("processing"),
        _video_em_processamento("processing"),
        _video_em_processamento("succeeded"),
        (200, {}, _gravada("capa_ok.json")),
    ]
    transporte = TransporteGravado(respostas)

    YouTubePublisher(transporte, espera=esperas.append).definir_capa(TOKEN, VIDEO_ID, imagem)

    assert [m for m, *_ in transporte.pedidos] == ["GET", "GET", "GET", "POST"]
    assert esperas == [CAPA_INTERVALO_PROCESSAMENTO_S, CAPA_INTERVALO_PROCESSAMENTO_S]


def test_rf20_capa_nao_enviada_se_o_processamento_falha(tmp_path: Path) -> None:
    imagem = tmp_path / "capa.jpg"
    imagem.write_bytes(b"\xff\xd8\xff" + bytes(200))
    transporte = TransporteGravado([_video_em_processamento("failed")])

    with pytest.raises(PublisherRejectedError):
        YouTubePublisher(transporte, espera=lambda _s: None).definir_capa(TOKEN, VIDEO_ID, imagem)
    assert [m for m, *_ in transporte.pedidos] == ["GET"]


def test_rf20_capa_nao_enviada_se_o_processamento_nao_termina(tmp_path: Path) -> None:
    imagem = tmp_path / "capa.jpg"
    imagem.write_bytes(b"\xff\xd8\xff" + bytes(200))
    transporte = TransporteGravado(
        [_video_em_processamento("processing")] * CAPA_TENTATIVAS_PROCESSAMENTO
    )
    esperas: list[float] = []

    with pytest.raises(PublisherRejectedError):
        YouTubePublisher(transporte, espera=esperas.append).definir_capa(TOKEN, VIDEO_ID, imagem)
    assert len(transporte.pedidos) == CAPA_TENTATIVAS_PROCESSAMENTO
    assert all(m == "GET" for m, *_ in transporte.pedidos)


def test_rf20_capa_fora_do_formato_nao_chega_a_rede(tmp_path: Path) -> None:
    imagem = tmp_path / "capa.gif"
    imagem.write_bytes(b"GIF89a" + bytes(200))
    transporte = TransporteGravado([])

    with pytest.raises(PublisherRejectedError):
        YouTubePublisher(transporte).definir_capa(TOKEN, VIDEO_ID, imagem)
    assert transporte.pedidos == []


@pytest.mark.parametrize("antiga", [_progresso(0), _progresso(BLOCO), (404, {}, b"")])
def test_r7_1_sessao_antiga_sem_video_cria_outra(tmp_path: Path, antiga: Resposta) -> None:
    nova = "https://upload.example/sessao-2"
    transporte = TransporteGravado([antiga, _sessao(nova), _progresso(0), _final()])
    arquivo = tmp_path / "video.mp4"
    arquivo.write_bytes(b"x" * TAMANHO)

    YouTubePublisher(transporte).upload(
        TOKEN,
        PedidoPublicacao("t", "d"),
        arquivo,
        Retomada(sessao_anterior="https://upload.example/sessao-1"),
    )

    assert [p[0] for p in transporte.pedidos] == ["PUT", "POST", "PUT", "PUT"]
    assert transporte.pedidos[-1][1] == nova


@pytest.mark.parametrize("antiga", [(503, {}, b""), _progresso(TAMANHO)])
def test_r7_1_sessao_antiga_sem_resposta_clara_nao_cria_outra(
    tmp_path: Path, antiga: Resposta
) -> None:
    transporte = TransporteGravado([antiga])
    arquivo = tmp_path / "video.mp4"
    arquivo.write_bytes(b"x" * TAMANHO)

    with pytest.raises(TemporaryJobError):
        YouTubePublisher(transporte).upload(
            TOKEN,
            PedidoPublicacao("t", "d"),
            arquivo,
            Retomada(sessao_anterior="https://upload.example/sessao-1"),
        )

    assert len(transporte.pedidos) == 1
