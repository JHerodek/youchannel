"""Adaptador do Instagram com respostas gravadas (RF-09, RN-11, RN-06). Sem chamada real."""

from __future__ import annotations

import json
from collections.abc import Mapping
from pathlib import Path

import pytest

from youchannel_engine.jobs.errors import QuotaExceededError, TemporaryJobError
from youchannel_engine.publishers.base import PedidoPublicacao, Retomada
from youchannel_engine.publishers.instagram import InstagramPublisher
from youchannel_engine.publishers.youtube import PublisherRejectedError

GRAVADAS = Path(__file__).parent
TAMANHO = 2048
BLOCO = 1024
TOKEN = "EAAG.token-de-teste"
IG_ID = "17841400000000001"
CONTEINER = "17900000000000001"
MIDIA = "17900000000009999"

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


def _arquivo(tmp_path: Path) -> Path:
    arquivo = tmp_path / "reel.mp4"
    arquivo.write_bytes(bytes(range(256)) * (TAMANHO // 256))
    return arquivo


PEDIDO = PedidoPublicacao(
    titulo="Título que o Instagram não recebe",
    descricao="Legenda de teste #teste",
    tags=(),
    privacidade="private",
)


def _sequencia_feliz() -> list[Resposta]:
    return [
        _ok("contas_paginas.json"),  # /me/accounts
        _ok("teto_uso.json"),  # content_publishing_limit
        _ok("conteiner_criado.json"),  # POST /media?upload_type=resumable
        _ok("upload_ok.json"),  # rupload, um bloco
        _ok("conteiner_pronto.json"),  # status FINISHED
        _ok("publicacao.json"),  # media_publish
    ]


def test_rf09_publica_reels(tmp_path: Path) -> None:
    transporte = TransporteGravado(_sequencia_feliz())
    resultado = InstagramPublisher(transporte, chunk_bytes=TAMANHO).upload(
        TOKEN, PEDIDO, _arquivo(tmp_path)
    )

    assert resultado.external_id == MIDIA
    metodos = [(metodo, url.split("?")[0]) for metodo, url, _c, _b in transporte.pedidos]
    assert metodos == [
        ("GET", "https://graph.facebook.com/v27.0/me/accounts"),
        ("GET", f"https://graph.facebook.com/v27.0/{IG_ID}/content_publishing_limit"),
        ("POST", f"https://graph.facebook.com/v27.0/{IG_ID}/media"),
        ("POST", f"https://rupload.facebook.com/ig-api-upload/v27.0/{CONTEINER}"),
        ("GET", f"https://graph.facebook.com/v27.0/{CONTEINER}"),
        ("POST", f"https://graph.facebook.com/v27.0/{IG_ID}/media_publish"),
    ]
    criacao = transporte.pedidos[2][3].decode()
    assert "media_type=REELS" in criacao
    assert "caption=Legenda+de+teste+%23teste" in criacao
    assert "upload_type=resumable" in transporte.pedidos[2][1]
    assert "Título" not in criacao  # o título não vai à API
    envio = transporte.pedidos[3][2]
    assert envio["Authorization"] == f"OAuth {TOKEN}"
    assert envio["offset"] == "0"
    assert envio["file_size"] == str(TAMANHO)
    assert transporte.pedidos[3][3] == _arquivo(tmp_path).read_bytes()
    assert f"creation_id={CONTEINER}" in transporte.pedidos[5][3].decode()


def test_rf09_envia_em_partes_com_offset(tmp_path: Path) -> None:
    transporte = TransporteGravado(
        [
            _ok("contas_paginas.json"),
            _ok("teto_uso.json"),
            _ok("conteiner_criado.json"),
            _ok("upload_ok.json"),
            _ok("upload_ok.json"),
            _ok("conteiner_pronto.json"),
            _ok("publicacao.json"),
        ]
    )
    InstagramPublisher(transporte, chunk_bytes=BLOCO).upload(TOKEN, PEDIDO, _arquivo(tmp_path))

    blocos = [p for p in transporte.pedidos if p[0] == "POST" and "rupload" in p[1]]
    assert [p[2]["offset"] for p in blocos] == ["0", str(BLOCO)]
    assert all(p[2]["file_size"] == str(TAMANHO) for p in blocos)
    assert b"".join(p[3] for p in blocos) == _arquivo(tmp_path).read_bytes()


def test_rn11_sem_duplicidade_instagram(tmp_path: Path) -> None:
    recebidos: list[str] = []
    transporte = TransporteGravado(_sequencia_feliz())
    InstagramPublisher(transporte, chunk_bytes=TAMANHO).upload(
        TOKEN, PEDIDO, _arquivo(tmp_path), Retomada(ao_receber_video=recebidos.append)
    )
    assert recebidos == [MIDIA]

    # Retentativa com a mídia já guardada: nenhuma requisição à rede (RN-11).
    sem_rede = TransporteGravado([])
    resultado = InstagramPublisher(sem_rede, chunk_bytes=TAMANHO).upload(
        TOKEN, PEDIDO, _arquivo(tmp_path), Retomada(video_id=MIDIA)
    )
    assert resultado.external_id == MIDIA
    assert sem_rede.pedidos == []


def test_rn11_conteiner_pronto_nao_envia_bytes_de_novo(tmp_path: Path) -> None:
    transporte = TransporteGravado(
        [
            _ok("contas_paginas.json"),
            _ok("teto_uso.json"),
            _ok("conteiner_pronto.json"),  # sessão guardada já processada
            _ok("publicacao.json"),
        ]
    )
    resultado = InstagramPublisher(transporte, chunk_bytes=TAMANHO).upload(
        TOKEN, PEDIDO, _arquivo(tmp_path), Retomada(sessao=CONTEINER)
    )
    assert resultado.external_id == MIDIA
    assert not any("rupload" in url for _m, url, _c, _b in transporte.pedidos)
    assert not any(
        m == "POST" and url.endswith("/media?upload_type=resumable")
        for m, url, _c, _b in transporte.pedidos
    )


def test_rf27_conteiner_expirado_cria_outro(tmp_path: Path) -> None:
    guardados: list[str] = []
    transporte = TransporteGravado(
        [
            _ok("contas_paginas.json"),
            _ok("teto_uso.json"),
            _ok("conteiner_expirado.json"),  # sessão guardada não serve mais
            _ok("conteiner_criado.json"),
            _ok("upload_ok.json"),
            _ok("conteiner_pronto.json"),
            _ok("publicacao.json"),
        ]
    )
    InstagramPublisher(transporte, chunk_bytes=TAMANHO).upload(
        TOKEN,
        PEDIDO,
        _arquivo(tmp_path),
        Retomada(sessao="17900000000000000", ao_criar_sessao=guardados.append),
    )
    assert guardados == [CONTEINER]


def test_rf27_conteiner_desconhecido_e_tratado_como_expirado(tmp_path: Path) -> None:
    transporte = TransporteGravado(
        [
            _ok("contas_paginas.json"),
            _ok("teto_uso.json"),
            (400, {}, _gravada("erro_objeto_inexistente.json")),  # contêiner desconhecido
            _ok("conteiner_criado.json"),
            _ok("upload_ok.json"),
            _ok("conteiner_pronto.json"),
            _ok("publicacao.json"),
        ]
    )
    resultado = InstagramPublisher(transporte, chunk_bytes=TAMANHO).upload(
        TOKEN, PEDIDO, _arquivo(tmp_path), Retomada(sessao="17900000000000000")
    )
    assert resultado.external_id == MIDIA


def test_rf09_processamento_demorado_repete_e_depois_publica(tmp_path: Path) -> None:
    esperas: list[float] = []
    transporte = TransporteGravado(
        [
            _ok("contas_paginas.json"),
            _ok("teto_uso.json"),
            _ok("conteiner_criado.json"),
            _ok("upload_ok.json"),
            _ok("conteiner_processando.json"),
            _ok("conteiner_processando.json"),
            _ok("conteiner_pronto.json"),
            _ok("publicacao.json"),
        ]
    )
    InstagramPublisher(transporte, chunk_bytes=TAMANHO, espera=esperas.append).upload(
        TOKEN, PEDIDO, _arquivo(tmp_path)
    )
    assert len(esperas) == 2


def test_rf09_processamento_que_nao_termina_vira_nova_tentativa(tmp_path: Path) -> None:
    respostas: list[Resposta] = [
        _ok("contas_paginas.json"),
        _ok("teto_uso.json"),
        _ok("conteiner_criado.json"),
        _ok("upload_ok.json"),
    ] + [_ok("conteiner_processando.json")] * 30
    with pytest.raises(TemporaryJobError, match="processa"):
        InstagramPublisher(
            TransporteGravado(respostas), chunk_bytes=TAMANHO, espera=lambda _s: None
        ).upload(TOKEN, PEDIDO, _arquivo(tmp_path))


def test_rf09_conteiner_com_erro_do_instagram_e_recusado(tmp_path: Path) -> None:
    transporte = TransporteGravado(
        [
            _ok("contas_paginas.json"),
            _ok("teto_uso.json"),
            _ok("conteiner_criado.json"),
            _ok("upload_ok.json"),
            _ok("conteiner_erro.json"),
        ]
    )
    with pytest.raises(PublisherRejectedError, match="ERROR"):
        InstagramPublisher(transporte, chunk_bytes=TAMANHO).upload(
            TOKEN, PEDIDO, _arquivo(tmp_path)
        )


def test_rf09_teto_cheio_vai_a_aguardando_quota(tmp_path: Path) -> None:
    transporte = TransporteGravado(
        [_ok("contas_paginas.json"), (200, {}, _gravada("teto_cheio.json"))]
    )
    with pytest.raises(QuotaExceededError):
        InstagramPublisher(transporte, chunk_bytes=TAMANHO).upload(
            TOKEN, PEDIDO, _arquivo(tmp_path)
        )
    # Nenhum contêiner foi criado antes de checar o teto.
    assert len(transporte.pedidos) == 2


def test_rf09_consulta_de_teto_falha_segue_o_envio(tmp_path: Path) -> None:
    transporte = TransporteGravado(
        [
            _ok("contas_paginas.json"),
            (500, {}, b"{}"),  # consulta falhou: teto padrão, sem bloqueio
            _ok("conteiner_criado.json"),
            _ok("upload_ok.json"),
            _ok("conteiner_pronto.json"),
            _ok("publicacao.json"),
        ]
    )
    resultado = InstagramPublisher(transporte, chunk_bytes=TAMANHO).upload(
        TOKEN, PEDIDO, _arquivo(tmp_path)
    )
    assert resultado.external_id == MIDIA


def test_rf09_legenda_acima_do_limite_e_recusada_sem_rede(tmp_path: Path) -> None:
    transporte = TransporteGravado([])
    pedido = PedidoPublicacao(titulo="t", descricao="x" * 2201)
    with pytest.raises(PublisherRejectedError, match="2200"):
        InstagramPublisher(transporte).upload(TOKEN, pedido, _arquivo(tmp_path))
    assert transporte.pedidos == []


def test_rf09_conta_sem_perfil_profissional_e_recusada(tmp_path: Path) -> None:
    transporte = TransporteGravado([(200, {}, _gravada("contas_sem_profissional.json"))])
    with pytest.raises(PublisherRejectedError, match="profissional"):
        InstagramPublisher(transporte).upload(TOKEN, PEDIDO, _arquivo(tmp_path))


def test_rf09_id_do_instagram_e_reaproveitado_entre_chamadas(tmp_path: Path) -> None:
    primeira = TransporteGravado(_sequencia_feliz())
    adaptador = InstagramPublisher(primeira, chunk_bytes=TAMANHO)
    adaptador.upload(TOKEN, PEDIDO, _arquivo(tmp_path))

    segunda = TransporteGravado(
        [
            _ok("teto_uso.json"),
            _ok("conteiner_criado.json"),
            _ok("upload_ok.json"),
            _ok("conteiner_pronto.json"),
            _ok("publicacao.json"),
        ]
    )
    adaptador._transporte = segunda  # mesmo adaptador, outro pedido: sem nova consulta de conta
    adaptador.upload(TOKEN, PEDIDO, _arquivo(tmp_path))
    assert not any("me/accounts" in url for _m, url, _c, _b in segunda.pedidos)


def test_rf09_schedule_nao_existe_no_instagram(tmp_path: Path) -> None:
    from datetime import UTC, datetime

    with pytest.raises(NotImplementedError, match="RN-07"):
        InstagramPublisher(TransporteGravado([])).schedule(
            TOKEN, PEDIDO, _arquivo(tmp_path), datetime(2026, 12, 20, 12, tzinfo=UTC)
        )


def test_rf09_status_com_midia_existente_e_ausente() -> None:
    existe = TransporteGravado([_ok("midia_existe.json")])
    assert InstagramPublisher(existe).status(TOKEN, MIDIA).existe is True

    ausente = TransporteGravado([(400, {}, _gravada("erro_objeto_inexistente.json"))])
    assert InstagramPublisher(ausente).status(TOKEN, MIDIA).existe is False


def test_rf09_erros_viram_falhas_da_fila(tmp_path: Path) -> None:
    token = TransporteGravado([(400, {}, _gravada("erro_token.json"))])
    with pytest.raises(TemporaryJobError, match="token"):
        InstagramPublisher(token).upload(TOKEN, PEDIDO, _arquivo(tmp_path))

    limite = TransporteGravado([(400, {}, _gravada("erro_limite.json"))])
    with pytest.raises(QuotaExceededError):
        InstagramPublisher(limite).upload(TOKEN, PEDIDO, _arquivo(tmp_path))

    recusa = TransporteGravado([(400, {}, _gravada("erro_recusa.json"))])
    with pytest.raises(PublisherRejectedError, match="código 2"):
        InstagramPublisher(recusa).upload(TOKEN, PEDIDO, _arquivo(tmp_path))


def test_rn12_token_so_no_cabecalho(tmp_path: Path) -> None:
    transporte = TransporteGravado(_sequencia_feliz())
    InstagramPublisher(transporte, chunk_bytes=TAMANHO).upload(TOKEN, PEDIDO, _arquivo(tmp_path))
    for _metodo, url, cabecalhos, corpo in transporte.pedidos:
        assert TOKEN not in url
        assert TOKEN not in corpo.decode("latin-1")
        assert TOKEN in cabecalhos["Authorization"]


def test_rf09_recurso_de_resposta_e_json_valido_no_contrato() -> None:
    for nome in ("publicacao.json", "conteiner_criado.json", "contas_paginas.json"):
        assert isinstance(json.loads(_gravada(nome)), dict)


def test_r5_a1_conteiner_ja_publicado_grava_midia_sem_reenviar_bytes(tmp_path: Path) -> None:
    recebidos: list[str] = []
    transporte = TransporteGravado(
        [
            _ok("contas_paginas.json"),
            _ok("teto_uso.json"),
            _ok("conteiner_publicado.json"),  # sessão guardada já virou mídia
            _ok("midia_existe.json"),  # id da mídia do contêiner
        ]
    )
    resultado = InstagramPublisher(transporte, chunk_bytes=TAMANHO).upload(
        TOKEN,
        PEDIDO,
        _arquivo(tmp_path),
        Retomada(sessao=CONTEINER, ao_receber_video=recebidos.append),
    )
    assert resultado.external_id == MIDIA
    assert recebidos == [MIDIA]
    assert not any("rupload" in url for _m, url, _c, _b in transporte.pedidos)
    assert not any(url.endswith("/media_publish") for _m, url, _c, _b in transporte.pedidos)
    assert not any(
        m == "POST" and url.endswith("/media?upload_type=resumable")
        for m, url, _c, _b in transporte.pedidos
    )
