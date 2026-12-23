"""Adaptador do YouTube Data API v3: upload retomável, agendamento nativo e status (RF-08,
RF-27, RN-11). Só API oficial (RN-12).

Protocolo (doc oficial, `docs/INTEGRACOES.md`): inicia-se a sessão com POST `uploadType=resumable`
(a URL vem no cabeçalho `Location`); os bytes vão em PUT com `Content-Range`; a rede responde
308 com `Range` até o último byte confirmado e 200/201 com o recurso ao terminar. Para retomar,
um PUT vazio com `Content-Range: bytes */TAMANHO` devolve o ponto confirmado.

Agendamento nativo: `status.publishAt` só vale com `privacyStatus` `private` no envio (doc).
"""

from __future__ import annotations

import http.client
import json
import re
import time
import urllib.error
import urllib.request
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any, BinaryIO
from urllib.parse import urlencode

from youchannel_engine.jobs.errors import (
    QuotaExceededError,
    TemporaryJobError,
    TokenRecusadoError,
)
from youchannel_engine.publishers.base import (
    EstadoPublicacao,
    PedidoPublicacao,
    ResultadoEnvio,
    Retomada,
)

UPLOAD_URL = "https://www.googleapis.com/upload/youtube/v3/videos"
CAPA_URL = "https://www.googleapis.com/upload/youtube/v3/thumbnails/set"
MAX_CAPA_BYTES = 50 * 1024 * 1024  # thumbnails.set: 50 MiB (doc oficial, docs/INTEGRACOES.md)
MIME_CAPA = {".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png"}
API_URL = "https://www.googleapis.com/youtube/v3/videos"
CHUNK_BYTES = 8 * 1024 * 1024  # múltiplo de 256 KiB, como a doc recomenda em conexões instáveis
TIMEOUT_SECONDS = 120.0
CAPA_TENTATIVAS_PROCESSAMENTO = 12  # 12 consultas com 10 s entre elas: ~2 min de espera
CAPA_INTERVALO_PROCESSAMENTO_S = 10.0
MIME_VIDEO = "video/mp4"
ANALYTICS_URL = "https://youtubeanalytics.googleapis.com/v2/reports"
# Métricas de um vídeo, nomes exatos da doc (YouTube Analytics, `reports.query`).
METRICAS_DO_VIDEO = (
    "views",
    "likes",
    "comments",
    "shares",
    "averageViewDuration",
    "averageViewPercentage",
    "estimatedMinutesWatched",
    "subscribersGained",
)
_ID_DE_VIDEO = re.compile(r"^[A-Za-z0-9_-]{6,20}$")
CATEGORIA_PADRAO = "22"
# Quota e limite de taxa (RN-06): a rede pode responder com HTTP 400 ou 403.
MOTIVOS_QUOTA = frozenset(
    {
        "quotaExceeded",
        "uploadLimitExceeded",
        "dailyLimitExceeded",
        "rateLimitExceeded",
        "userRateLimitExceeded",
    }
)
_RANGE = re.compile(r"bytes=0-(\d+)")

Resposta = tuple[int, Mapping[str, str], bytes]
Transporte = Callable[[str, str, dict[str, str], bytes, float], Resposta]


class PublisherRejectedError(Exception):
    """A rede recusou o pedido (dados ou permissão). Falha definitiva, sem nova tentativa."""


class PermissaoInsuficienteError(PublisherRejectedError):
    """O token não tem o escopo que o pedido exige: só reconectar a conta resolve."""


class SessaoExpiradaError(Exception):
    """A URL de upload não existe mais: é preciso iniciar outra sessão."""


def transporte_urllib(
    metodo: str, url: str, cabecalhos: dict[str, str], corpo: bytes, timeout: float
) -> Resposta:
    dados = corpo if metodo in ("POST", "PUT") else None
    pedido = urllib.request.Request(url, data=dados, headers=cabecalhos, method=metodo)
    try:
        try:
            with urllib.request.urlopen(pedido, timeout=timeout) as resposta:  # noqa: S310 - URL HTTPS fixa
                return resposta.status, dict(resposta.headers), resposta.read()
        except urllib.error.HTTPError as erro:
            # 308 (Resume Incomplete) também chega aqui: não é erro para o protocolo.
            return erro.code, dict(erro.headers), erro.read()
    except (OSError, http.client.HTTPException) as erro:
        # OSError cobre URLError, timeout e reset; HTTPException, resposta cortada (RN-06).
        raise TemporaryJobError(f"falha de rede com o YouTube: {erro}") from erro


def _cabecalho(cabecalhos: Mapping[str, str], nome: str) -> str:
    return {k.lower(): v for k, v in cabecalhos.items()}.get(nome.lower(), "")


def _motivo(dados: bytes) -> str:
    try:
        erros = json.loads(dados)["error"]["errors"]
        return str(erros[0]["reason"])
    except (ValueError, KeyError, IndexError, TypeError):
        return ""


def _erro_da_rede(status: int, dados: bytes) -> Exception:
    """Mapeia o erro para as falhas da RN-06: 401 e 5xx temporários, quota fora da tentativa."""
    motivo = _motivo(dados)
    if status == 401:
        return TokenRecusadoError(
            "token do YouTube recusado (HTTP 401): o app precisa renovar o acesso"
        )
    if status == 429 or (status in (400, 403) and motivo in MOTIVOS_QUOTA):
        return QuotaExceededError("quota do YouTube esgotada", None)
    if status >= 500 or status == 408:
        return TemporaryJobError(f"YouTube indisponível (HTTP {status})")
    recusa = (
        PermissaoInsuficienteError
        if status == 403 and motivo == "insufficientPermissions"
        else PublisherRejectedError
    )
    return recusa(f"YouTube recusou o pedido (HTTP {status}, motivo {motivo or 'desconhecido'})")


def _recurso(pedido: PedidoPublicacao, publicar_em: datetime | None) -> dict[str, Any]:
    status: dict[str, Any] = {
        "privacyStatus": pedido.privacidade,
        "selfDeclaredMadeForKids": False,
    }
    if publicar_em is not None:
        if publicar_em.tzinfo is None:
            raise ValueError("publicar_em precisa ter fuso (RN-09: datas em UTC)")
        status["privacyStatus"] = "private"  # exigido pela doc para publishAt
        status["publishAt"] = publicar_em.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    return {
        "snippet": {
            "title": pedido.titulo,
            "description": pedido.descricao,
            "tags": list(pedido.tags),
            "categoryId": CATEGORIA_PADRAO,
        },
        "status": status,
    }


@dataclass(frozen=True, slots=True)
class MetricasDoVideo:
    """Métricas de um vídeo num período, com a data da coleta (RF-26)."""

    video_id: str
    inicio: str
    fim: str
    coletado_em: str
    valores: dict[str, float]


class YouTubePublisher:
    network = "youtube"

    def __init__(
        self,
        transporte: Transporte | None = None,
        chunk_bytes: int = CHUNK_BYTES,
        espera: Callable[[float], None] = time.sleep,
    ) -> None:
        self._transporte: Transporte = transporte or transporte_urllib
        self._chunk_bytes = chunk_bytes
        self._espera = espera

    def upload(
        self,
        token: str,
        pedido: PedidoPublicacao,
        arquivo: Path,
        retomada: Retomada | None = None,
    ) -> ResultadoEnvio:
        return self._publica(token, pedido, arquivo, None, retomada or Retomada())

    def schedule(
        self,
        token: str,
        pedido: PedidoPublicacao,
        arquivo: Path,
        publicar_em: datetime,
        retomada: Retomada | None = None,
    ) -> ResultadoEnvio:
        return self._publica(token, pedido, arquivo, publicar_em, retomada or Retomada())

    def status(self, token: str, external_id: str) -> EstadoPublicacao:
        cabecalhos = {"Authorization": f"Bearer {token}"}
        url = f"{API_URL}?part=status,processingDetails&id={external_id}"
        status, _cab, dados = self._transporte("GET", url, cabecalhos, b"", TIMEOUT_SECONDS)
        if status != 200:
            raise _erro_da_rede(status, dados)
        itens = json.loads(dados).get("items", [])
        if not itens:
            return EstadoPublicacao(existe=False)
        item = itens[0]
        return EstadoPublicacao(
            existe=True,
            privacidade=item["status"].get("privacyStatus"),
            processamento=item.get("processingDetails", {}).get("processingStatus"),
            publica_em=item["status"].get("publishAt"),
        )

    def metricas(
        self,
        token: str,
        video_id: str,
        inicio: date,
        fim: date,
        coletado_em: datetime | None = None,
    ) -> MetricasDoVideo:
        """RF-26: métricas de um vídeo do canal conectado.

        A doc põe o vídeo no filtro `video==ID`. Sem linhas na resposta, `valores` fica vazio:
        a rede não tem dados para o período (a doc diz que as linhas podem faltar).
        """
        if not _ID_DE_VIDEO.match(video_id):
            raise ValueError("ID de vídeo do YouTube inválido")
        if fim < inicio:
            raise ValueError("período de métricas invertido")
        url = (
            ANALYTICS_URL
            + "?"
            + urlencode(
                {
                    "ids": "channel==MINE",
                    "startDate": inicio.isoformat(),
                    "endDate": fim.isoformat(),
                    "metrics": ",".join(METRICAS_DO_VIDEO),
                    "filters": f"video=={video_id}",
                }
            )
        )
        status, _cab, dados = self._transporte(
            "GET", url, {"Authorization": f"Bearer {token}"}, b"", TIMEOUT_SECONDS
        )
        if status != 200:
            raise _erro_da_rede(status, dados)
        corpo = json.loads(dados)
        nomes = [coluna.get("name") for coluna in corpo.get("columnHeaders", [])]
        linhas = corpo.get("rows", [])
        valores: dict[str, float] = {}
        if linhas:
            valores = {
                nome: float(valor)
                for nome, valor in zip(nomes, linhas[0], strict=False)
                if nome in METRICAS_DO_VIDEO
            }
        agora = coletado_em or datetime.now(UTC)
        return MetricasDoVideo(
            video_id, inicio.isoformat(), fim.isoformat(), agora.isoformat(), valores
        )

    def definir_capa(self, token: str, video_id: str, imagem: Path) -> None:
        """Envia a capa do vídeo com `thumbnails.set` (RF-20). Só JPEG ou PNG, até 50 MiB."""
        mime = MIME_CAPA.get(imagem.suffix.lower())
        if mime is None:
            raise PublisherRejectedError("a capa precisa ser JPEG ou PNG")
        if imagem.stat().st_size > MAX_CAPA_BYTES:
            raise PublisherRejectedError("a capa passa de 50 MiB, limite de thumbnails.set")
        self._aguarda_processamento(token, video_id)
        corpo = imagem.read_bytes()
        cabecalhos = {"Authorization": f"Bearer {token}", "Content-Type": mime}
        url = f"{CAPA_URL}?{urlencode({'uploadType': 'media', 'videoId': video_id})}"
        status, _cab, dados = self._transporte("POST", url, cabecalhos, corpo, TIMEOUT_SECONDS)
        if status != 200:
            raise _erro_da_rede(status, dados)

    def _aguarda_processamento(self, token: str, video_id: str) -> None:
        """Espera o YouTube terminar de processar o vídeo: antes de `succeeded`, `thumbnails.set`
        pode não ser aplicado (sobretudo em Shorts, docs/INTEGRACOES.md). Limite fixo de
        tentativas, sem loop; sem processamento concluído, a capa não é enviada.
        """
        for tentativa in range(CAPA_TENTATIVAS_PROCESSAMENTO):
            estado = self.status(token, video_id)
            if estado.processamento == "succeeded":
                return
            if not estado.existe or estado.processamento in ("failed", "terminated"):
                raise PublisherRejectedError("o YouTube não processou o vídeo; capa não enviada")
            if tentativa < CAPA_TENTATIVAS_PROCESSAMENTO - 1:
                self._espera(CAPA_INTERVALO_PROCESSAMENTO_S)
        raise PublisherRejectedError("vídeo ainda em processamento no YouTube; capa não enviada")

    def _publica(
        self,
        token: str,
        pedido: PedidoPublicacao,
        arquivo: Path,
        publicar_em: datetime | None,
        retomada: Retomada,
    ) -> ResultadoEnvio:
        # RN-11: vídeo já recebido da rede nunca é enviado de novo.
        if retomada.video_id is not None:
            return ResultadoEnvio(retomada.video_id)
        tamanho = arquivo.stat().st_size
        with arquivo.open("rb") as origem:
            recurso = self._envia_completo(token, pedido, publicar_em, origem, tamanho, retomada)
        video_id = str(recurso["id"])
        retomada.ao_receber_video(video_id)
        return ResultadoEnvio(video_id)

    def _envia_completo(
        self,
        token: str,
        pedido: PedidoPublicacao,
        publicar_em: datetime | None,
        origem: BinaryIO,
        tamanho: int,
        retomada: Retomada,
    ) -> dict[str, Any]:
        # A sessão guardada só aceita consultas com o tamanho com que foi aberta (R8-1).
        tamanho_da_sessao = retomada.tamanho_sessao or tamanho
        # RF-27: retoma a sessão guardada, do ponto confirmado pela rede.
        if retomada.sessao is not None and tamanho_da_sessao == tamanho:
            try:
                return self._envia(token, retomada.sessao, origem, tamanho)
            except SessaoExpiradaError:
                pass  # nada foi criado na rede a partir dela: começa outra sessão
        elif (antiga := retomada.sessao or retomada.sessao_anterior) is not None:
            # Sessão que não se retoma (reagendamento ou arquivo de outro tamanho).
            recurso = self._recurso_da_sessao(token, antiga, tamanho_da_sessao)
            if recurso is not None:
                return recurso
        sessao = self._inicia_sessao(token, pedido, publicar_em, tamanho)
        retomada.ao_criar_sessao(sessao)
        return self._envia(token, sessao, origem, tamanho)

    def _recurso_da_sessao(self, token: str, sessao: str, tamanho: int) -> dict[str, Any] | None:
        """O vídeo que uma sessão antiga já criou, ou None se ela não criou nenhum (R7-1).

        Sem resposta da rede (falha temporária) o erro sobe: não se abre sessão no escuro.
        """
        try:
            atual = self._progresso(token, sessao, tamanho)
        except SessaoExpiradaError:
            return None
        if not isinstance(atual, int):
            return atual
        if atual >= tamanho:
            raise TemporaryJobError("sessão de upload sem confirmação final do YouTube")
        return None  # envio incompleto: a sessão é abandonada

    def _inicia_sessao(
        self,
        token: str,
        pedido: PedidoPublicacao,
        publicar_em: datetime | None,
        tamanho: int,
    ) -> str:
        cabecalhos = {
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json; charset=UTF-8",
            "X-Upload-Content-Type": MIME_VIDEO,
            "X-Upload-Content-Length": str(tamanho),
        }
        corpo = json.dumps(_recurso(pedido, publicar_em)).encode("utf-8")
        url = f"{UPLOAD_URL}?uploadType=resumable&part=snippet,status"
        status, cabs, dados = self._transporte("POST", url, cabecalhos, corpo, TIMEOUT_SECONDS)
        if status != 200:
            raise _erro_da_rede(status, dados)
        local = _cabecalho(cabs, "location")
        if not local:
            raise TemporaryJobError("o YouTube não devolveu a URL da sessão de upload")
        return local

    def _envia(self, token: str, sessao: str, origem: BinaryIO, tamanho: int) -> dict[str, Any]:
        atual = self._progresso(token, sessao, tamanho)
        while isinstance(atual, int):
            if atual >= tamanho:
                raise TemporaryJobError("sessão de upload sem confirmação final do YouTube")
            origem.seek(atual)
            bloco = origem.read(min(self._chunk_bytes, tamanho - atual))
            fim = atual + len(bloco) - 1
            cabecalhos = {
                "Authorization": f"Bearer {token}",
                "Content-Length": str(len(bloco)),
                "Content-Range": f"bytes {atual}-{fim}/{tamanho}",
            }
            resposta = self._transporte("PUT", sessao, cabecalhos, bloco, TIMEOUT_SECONDS)
            proximo = self._interpreta(resposta)
            # 308 sem avançar: reenviar o mesmo bloco não teria fim; a fila tenta depois (RN-06).
            if isinstance(proximo, int) and proximo <= atual:
                raise TemporaryJobError("o upload no YouTube não avançou")
            atual = proximo
        return atual

    def _progresso(self, token: str, sessao: str, tamanho: int) -> int | dict[str, Any]:
        cabecalhos = {
            "Authorization": f"Bearer {token}",
            "Content-Length": "0",
            "Content-Range": f"bytes */{tamanho}",
        }
        return self._interpreta(self._transporte("PUT", sessao, cabecalhos, b"", TIMEOUT_SECONDS))

    def _interpreta(self, resposta: Resposta) -> int | dict[str, Any]:
        """Devolve o próximo byte a enviar (308) ou o recurso final (200/201)."""
        status, cabs, dados = resposta
        if status == 308:
            intervalo = _cabecalho(cabs, "range")
            if not intervalo:
                return 0  # nenhum byte confirmado ainda
            casamento = _RANGE.fullmatch(intervalo)
            if casamento is None:
                raise TemporaryJobError(f"cabeçalho Range inesperado do YouTube: {intervalo}")
            return int(casamento.group(1)) + 1
        if status in (200, 201):
            return dict(json.loads(dados))
        if status == 404:
            raise SessaoExpiradaError()
        raise _erro_da_rede(status, dados)
