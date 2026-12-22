"""Adaptador do TikTok com respostas gravadas (RF-10, RN-11). Nenhuma chamada real à rede."""

from __future__ import annotations

import json
from collections.abc import Mapping
from datetime import UTC, datetime
from pathlib import Path

import pytest

from youchannel_engine.jobs.errors import QuotaExceededError, TemporaryJobError
from youchannel_engine.publishers.base import PedidoPublicacao, Retomada
from youchannel_engine.publishers.tiktok import TikTokPublisher
from youchannel_engine.publishers.youtube import PublisherRejectedError

GRAVADAS = Path(__file__).parent
TAMANHO = 2048
BLOCO = 1024
TOKEN = "act.token-de-teste"
PUBLISH_ID = "v_pub_file_teste_0001"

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


def _parcial() -> Resposta:
    return 206, {}, b""


def _final() -> Resposta:
    return 201, {}, b""


def _arquivo(tmp_path: Path, tamanho: int = TAMANHO) -> Path:
    arquivo = tmp_path / "saida.mp4"
    arquivo.write_bytes((bytes(range(256)) * (tamanho // 256 + 1))[:tamanho])
    return arquivo


PEDIDO = PedidoPublicacao(
    titulo="Título não usado",
    descricao="Legenda de teste #teste",
    tags=(),
    privacidade="private",
)


def _sequencia_feliz() -> list[Resposta]:
    return [
        _ok("init_ok.json"),
        _parcial(),
        _final(),
        _ok("status_publicado.json"),
    ]


def test_rf10_publica_tiktok(tmp_path: Path) -> None:
    transporte = TransporteGravado(_sequencia_feliz())
    recebidos: list[str] = []
    resultado = TikTokPublisher(transporte, chunk_bytes=BLOCO).upload(
        TOKEN, PEDIDO, _arquivo(tmp_path), Retomada(ao_receber_video=recebidos.append)
    )

    assert resultado.external_id == PUBLISH_ID
    assert recebidos == [PUBLISH_ID]
    init = transporte.pedidos[0]
    assert init[0] == "POST"
    assert init[1].endswith("/v2/post/publish/video/init/")
    corpo = json.loads(init[3])
    assert corpo["post_info"] == {"title": "Legenda de teste #teste", "privacy_level": "SELF_ONLY"}
    assert corpo["source_info"] == {
        "source": "FILE_UPLOAD",
        "video_size": TAMANHO,
        "chunk_size": BLOCO,
        "total_chunk_count": 2,
    }
    partes = [p for p in transporte.pedidos if p[0] == "PUT"]
    assert [p[2]["Content-Range"] for p in partes] == [
        f"bytes 0-{BLOCO - 1}/{TAMANHO}",
        f"bytes {BLOCO}-{TAMANHO - 1}/{TAMANHO}",
    ]
    assert all("Authorization" not in p[2] for p in partes)  # o upload_url não recebe o token
    assert b"".join(p[3] for p in partes) == _arquivo(tmp_path).read_bytes()
    assert transporte.pedidos[-1][1].endswith("/status/fetch/")
    assert json.loads(transporte.pedidos[-1][3]) == {"publish_id": PUBLISH_ID}


def test_rf10_cliente_nao_auditado_vira_erro_claro(tmp_path: Path) -> None:
    publica = TransporteGravado([(403, {}, _gravada("erro_nao_auditado.json"))])
    with pytest.raises(PublisherRejectedError, match="auditoria"):
        TikTokPublisher(publica).upload(TOKEN, PEDIDO, _arquivo(tmp_path))
    # Escolha pública do usuário vai como está; a recusa não troca a privacidade em silêncio.
    publico = PedidoPublicacao(titulo="t", descricao="d", privacidade="public")
    recusa = TransporteGravado([(403, {}, _gravada("erro_nao_auditado.json"))])
    with pytest.raises(PublisherRejectedError, match="auditoria"):
        TikTokPublisher(recusa).upload(TOKEN, publico, _arquivo(tmp_path))
    assert json.loads(recusa.pedidos[0][3])["post_info"]["privacy_level"] == "PUBLIC_TO_EVERYONE"


def test_rf10_limite_diario_vai_a_aguardando_quota(tmp_path: Path) -> None:
    transporte = TransporteGravado([(403, {}, _gravada("erro_limite_diario.json"))])
    with pytest.raises(QuotaExceededError):
        TikTokPublisher(transporte).upload(TOKEN, PEDIDO, _arquivo(tmp_path))


def test_rf10_limite_por_minuto_repete(tmp_path: Path) -> None:
    transporte = TransporteGravado([(429, {}, _gravada("erro_limite_minuto.json"))])
    with pytest.raises(TemporaryJobError, match="minuto"):
        TikTokPublisher(transporte).upload(TOKEN, PEDIDO, _arquivo(tmp_path))


def test_token_recusado_repete_sem_guardar_nada(tmp_path: Path) -> None:
    recebidos: list[str] = []
    transporte = TransporteGravado([(401, {}, _gravada("erro_token.json"))])
    with pytest.raises(TemporaryJobError, match="token"):
        TikTokPublisher(transporte).upload(
            TOKEN, PEDIDO, _arquivo(tmp_path), Retomada(ao_receber_video=recebidos.append)
        )
    assert recebidos == []


def test_rf10_envio_interrompido_nao_guarda_publicacao(tmp_path: Path) -> None:
    recebidos: list[str] = []
    transporte = TransporteGravado([_ok("init_ok.json"), (503, {}, b"")])
    with pytest.raises(TemporaryJobError):
        TikTokPublisher(transporte, chunk_bytes=BLOCO).upload(
            TOKEN, PEDIDO, _arquivo(tmp_path), Retomada(ao_receber_video=recebidos.append)
        )
    # Sem o envio completo, o ID não é guardado: a retentativa faz um init novo.
    assert recebidos == []


def test_rf10_processamento_repete_ate_publicar(tmp_path: Path) -> None:
    esperas: list[float] = []
    transporte = TransporteGravado(
        [
            _ok("init_ok.json"),
            _parcial(),
            _final(),
            _ok("status_processando.json"),
            _ok("status_processando.json"),
            _ok("status_publicado.json"),
        ]
    )
    TikTokPublisher(transporte, chunk_bytes=BLOCO, espera=esperas.append).upload(
        TOKEN, PEDIDO, _arquivo(tmp_path)
    )
    assert len(esperas) == 2


def test_rf10_falha_no_estado_vira_recusa_definitiva(tmp_path: Path) -> None:
    transporte = TransporteGravado(
        [_ok("init_ok.json"), _parcial(), _final(), _ok("status_falhou.json")]
    )
    with pytest.raises(PublisherRejectedError, match="não publicou"):
        TikTokPublisher(transporte, chunk_bytes=BLOCO).upload(TOKEN, PEDIDO, _arquivo(tmp_path))


def test_rn11_sem_duplicidade_tiktok(tmp_path: Path) -> None:
    transporte = TransporteGravado([_ok("status_publicado.json")])
    resultado = TikTokPublisher(transporte, chunk_bytes=BLOCO).upload(
        TOKEN, PEDIDO, _arquivo(tmp_path), Retomada(video_id=PUBLISH_ID)
    )
    assert resultado.external_id == PUBLISH_ID
    # Só consulta o estado: nenhum init nem envio de novo.
    assert [p[1].split("/v2/")[1] for p in transporte.pedidos] == ["post/publish/status/fetch/"]


def test_rf10_plano_de_partes_com_ultima_parte_maior(tmp_path: Path) -> None:
    tamanho = 2050
    transporte = TransporteGravado(
        [_ok("init_ok.json"), _parcial(), _final(), _ok("status_publicado.json")]
    )
    TikTokPublisher(transporte, chunk_bytes=BLOCO).upload(
        TOKEN, PEDIDO, _arquivo(tmp_path, tamanho)
    )
    corpo = json.loads(transporte.pedidos[0][3])["source_info"]
    assert corpo["total_chunk_count"] == 2
    partes = [p for p in transporte.pedidos if p[0] == "PUT"]
    assert partes[-1][2]["Content-Range"] == f"bytes {BLOCO}-{tamanho - 1}/{tamanho}"
    assert len(partes[-1][3]) == tamanho - BLOCO  # o resto vai na última parte


def test_rf10_schedule_nao_existe_no_tiktok(tmp_path: Path) -> None:
    with pytest.raises(NotImplementedError, match="RN-07"):
        TikTokPublisher(TransporteGravado([])).schedule(
            TOKEN, PEDIDO, _arquivo(tmp_path), datetime(2026, 12, 20, 12, tzinfo=UTC)
        )


def test_rf10_legenda_em_utf16_acima_do_limite_e_recusada(tmp_path: Path) -> None:
    transporte = TransporteGravado([])
    pedido = PedidoPublicacao(titulo="t", descricao="😀" * 1101)  # 2202 unidades UTF-16
    with pytest.raises(PublisherRejectedError, match="2200"):
        TikTokPublisher(transporte).upload(TOKEN, pedido, _arquivo(tmp_path))
    assert transporte.pedidos == []


def test_rf10_visibilidade_nao_listada_e_recusada(tmp_path: Path) -> None:
    transporte = TransporteGravado([])
    pedido = PedidoPublicacao(titulo="t", descricao="d", privacidade="unlisted")
    with pytest.raises(PublisherRejectedError, match="visibilidade"):
        TikTokPublisher(transporte).upload(TOKEN, pedido, _arquivo(tmp_path))
    assert transporte.pedidos == []


def test_rn12_token_so_no_cabecalho_de_autorizacao(tmp_path: Path) -> None:
    transporte = TransporteGravado(_sequencia_feliz())
    TikTokPublisher(transporte, chunk_bytes=BLOCO).upload(TOKEN, PEDIDO, _arquivo(tmp_path))
    for _metodo, url, _cab, corpo in transporte.pedidos:
        assert TOKEN not in url
        assert TOKEN not in corpo.decode("latin-1")


def test_fc4_t03_falha_no_processamento_descarta_o_id_guardado(tmp_path: Path) -> None:
    descartes: list[bool] = []
    transporte = TransporteGravado([_ok("status_falhou.json")])
    retomada = Retomada(video_id=PUBLISH_ID, ao_descartar_video=lambda: descartes.append(True))
    with pytest.raises(PublisherRejectedError, match="não publicou"):
        TikTokPublisher(transporte, chunk_bytes=BLOCO).upload(
            TOKEN, PEDIDO, _arquivo(tmp_path), retomada
        )
    # O ID de um envio que o TikTok recusou não serve mais: a próxima tentativa envia de novo.
    assert descartes == [True]


def test_fc4_t03_falha_logo_apos_o_envio_tambem_descarta_o_id(tmp_path: Path) -> None:
    descartes: list[bool] = []
    transporte = TransporteGravado(
        [_ok("init_ok.json"), _parcial(), _final(), _ok("status_falhou.json")]
    )
    with pytest.raises(PublisherRejectedError):
        TikTokPublisher(transporte, chunk_bytes=BLOCO).upload(
            TOKEN,
            PEDIDO,
            _arquivo(tmp_path),
            Retomada(ao_descartar_video=lambda: descartes.append(True)),
        )
    assert descartes == [True]


class _Publicacao:
    """O que o despacho grava da publicação entre uma tentativa e outra."""

    def __init__(self) -> None:
        self.sessao: str | None = None
        self.video: str | None = None

    def retomada(self) -> Retomada:
        return Retomada(
            sessao=self.sessao,
            video_id=self.video,
            ao_criar_sessao=lambda valor: setattr(self, "sessao", valor),
            ao_receber_video=lambda valor: setattr(self, "video", valor),
        )


class _RedeCai(TransporteGravado):
    """Como o gravado, mas uma resposta `None` é um pedido entregue cuja resposta se perdeu."""

    def __call__(
        self, metodo: str, url: str, cabecalhos: dict[str, str], corpo: bytes, timeout: float
    ) -> Resposta:
        resposta = super().__call__(metodo, url, cabecalhos, corpo, timeout)
        if resposta[0] == 0:
            raise TemporaryJobError("tempo esgotado")
        return resposta


_PERDIDA: Resposta = (0, {}, b"")


def _estado(status: str, enviados: int | None = None) -> Resposta:
    dados: dict[str, object] = {"status": status}
    if enviados is not None:
        dados["uploaded_bytes"] = enviados
    return 200, {}, json.dumps({"data": dados, "error": {"code": "ok"}}).encode()


def _tenta(publicacao: _Publicacao, respostas: list[Resposta], arquivo: Path) -> list[str]:
    """Uma tentativa; devolve as rotas chamadas (`PUT` para as partes)."""
    transporte = _RedeCai(respostas)
    adaptador = TikTokPublisher(transporte, chunk_bytes=BLOCO, espera=lambda _s: None)
    adaptador.upload(TOKEN, PEDIDO, arquivo, publicacao.retomada())
    return ["PUT" if p[0] == "PUT" else p[1].split("/publish/")[1] for p in transporte.pedidos]


def _ultima_resposta_perdida(arquivo: Path) -> _Publicacao:
    publicacao = _Publicacao()
    with pytest.raises(TemporaryJobError):
        _tenta(publicacao, [_ok("init_ok.json"), _parcial(), _PERDIDA], arquivo)
    return publicacao


ENVIO_NOVO = ["video/init/", "PUT", "PUT", "status/fetch/"]


@pytest.mark.parametrize(
    "estados",
    [
        [_estado("PUBLISH_COMPLETE")],
        [_estado("PROCESSING_UPLOAD"), _estado("PUBLISH_COMPLETE")],
        [_estado("PROCESSING_UPLOAD", TAMANHO), _estado("PUBLISH_COMPLETE")],
    ],
)
def test_r8_3_resposta_final_perdida_nao_reenvia(tmp_path: Path, estados: list[Resposta]) -> None:
    arquivo = _arquivo(tmp_path)
    publicacao = _ultima_resposta_perdida(arquivo)

    rotas = _tenta(publicacao, list(estados), arquivo)

    assert rotas == ["status/fetch/"] * len(estados)


@pytest.mark.parametrize(
    "estado", [_estado("PROCESSING_UPLOAD", BLOCO), _estado("FAILED", TAMANHO)]
)
def test_r8_3_envio_que_nao_completou_faz_init_novo(tmp_path: Path, estado: Resposta) -> None:
    arquivo = _arquivo(tmp_path)
    publicacao = _ultima_resposta_perdida(arquivo)

    rotas = _tenta(publicacao, [estado, *_sequencia_feliz()], arquivo)

    assert rotas == ["status/fetch/", *ENVIO_NOVO]


def test_r8_3_falha_antes_da_ultima_parte_reinicia_o_envio(tmp_path: Path) -> None:
    arquivo = _arquivo(tmp_path)
    publicacao = _Publicacao()
    with pytest.raises(TemporaryJobError):
        _tenta(publicacao, [_ok("init_ok.json"), _PERDIDA], arquivo)
    assert publicacao.sessao == PUBLISH_ID  # o ID fica guardado logo após o init

    assert _tenta(publicacao, _sequencia_feliz(), arquivo) == ENVIO_NOVO
