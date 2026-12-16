"""Adaptador do LinkedIn (vídeo no perfil pessoal): Videos API e Posts API (RF-24, RN-12).

O adaptador recebe o token de acesso da conexão (escopo `w_member_social`) e o URN da pessoa
dona (`urn:li:person:<id>`), informado pela conexão. A doc lida não mostra como obter esse ID só
com `w_member_social` (ver `tests/contract/linkedin/README.md`). Protocolo (`docs/INTEGRACOES.md`,
seção LinkedIn):
1. Início: `POST /rest/videos?action=initializeUpload` com `owner` e `fileSizeBytes`. A resposta
   traz o URN do vídeo, o `uploadToken` e as faixas (`firstByte`, `lastByte`, `uploadUrl`).
2. Partes: `PUT` de cada faixa na `uploadUrl`, sem o token de acesso (a URL é assinada). Cada
   resposta traz um `etag`, guardado na ordem das faixas.
3. Fechamento: `POST /rest/videos?action=finalizeUpload` com `video`, `uploadToken` e
   `uploadedPartIds` (os ETags, na mesma ordem).
4. Processamento: `GET /rest/videos/{URN}` até `status` = `AVAILABLE`.
5. Publicação: `POST /rest/posts` com o `author` (pessoa), o `content.media.id` (URN do vídeo) e
   `lifecycleState` = `PUBLISHED`. O ID do post vem no cabeçalho `x-restli-id` (201).

Sem agendamento nativo comprovado (RN-07): `schedule` não se aplica, e o despacho publica no
horário. Só visibilidade pública é suportada; as outras não têm valor confirmado na doc lida.
"""

from __future__ import annotations

import json
import time
from collections.abc import Callable, Mapping
from datetime import datetime
from pathlib import Path
from typing import Any
from urllib.parse import quote

from youchannel_engine.jobs.errors import QuotaExceededError, TemporaryJobError
from youchannel_engine.publishers.base import (
    EstadoPublicacao,
    PedidoPublicacao,
    ResultadoEnvio,
    Retomada,
)
from youchannel_engine.publishers.youtube import (
    PublisherRejectedError,
    Transporte,
    transporte_urllib,
)

API_URL = "https://api.linkedin.com"
# Versão YYYYMM do cabeçalho Linkedin-Version. 202601 sai de operação em 15/01/2027 (doc).
VERSAO_API = "202611"
PROTOCOLO_RESTLI = "2.0.0"
TAMANHO_MAXIMO = 5 * 1024 * 1024 * 1024  # "Maximum allowed Videos size is 5GB." (Videos API)
TIMEOUT_SECONDS = 120.0
TENTATIVAS_PROCESSAMENTO = 30
INTERVALO_PROCESSAMENTO_S = 10.0
STATUS_DISPONIVEL = "AVAILABLE"
STATUS_FALHOU = "PROCESSING_FAILED"
ESTADOS_EM_ANDAMENTO = frozenset({"PROCESSING", "WAITING_UPLOAD"})


def _cabecalhos(token: str) -> dict[str, str]:
    return {
        "Authorization": f"Bearer {token}",
        "Linkedin-Version": VERSAO_API,
        "X-Restli-Protocol-Version": PROTOCOLO_RESTLI,
    }


def _json(dados: bytes) -> dict[str, Any]:
    if not dados:
        return {}
    try:
        valor: object = json.loads(dados)
    except ValueError as erro:
        raise TemporaryJobError("resposta inesperada do LinkedIn (não é JSON)") from erro
    if not isinstance(valor, dict):
        raise TemporaryJobError("resposta inesperada do LinkedIn")
    return valor


def _erro(status: int, dados: bytes) -> Exception:
    """Mapeia a resposta de erro para as falhas da fila (RN-06). Sem a mensagem da rede."""
    if status == 401:
        return TemporaryJobError(
            f"token do LinkedIn recusado (HTTP {status}): o main renova e tenta de novo"
        )
    if status == 429:
        return QuotaExceededError("limite de uso do LinkedIn atingido", None)
    if status >= 500 or status == 408:
        return TemporaryJobError(f"LinkedIn indisponível (HTTP {status})")
    return PublisherRejectedError(f"LinkedIn recusou o pedido (HTTP {status})")


def _cabecalho(cabecalhos: Mapping[str, str], nome: str) -> str | None:
    alvo = nome.lower()
    for chave, valor in cabecalhos.items():
        if chave.lower() == alvo:
            return valor
    return None


class LinkedInPublisher:
    network = "linkedin"

    def __init__(
        self,
        pessoa_urn: str,
        transporte: Transporte | None = None,
        espera: Callable[[float], None] = time.sleep,
        tamanho_maximo: int = TAMANHO_MAXIMO,
    ) -> None:
        if not pessoa_urn.startswith("urn:li:person:"):
            raise ValueError("o adaptador do LinkedIn precisa do URN da pessoa dona")
        self._pessoa_urn = pessoa_urn
        self._transporte: Transporte = transporte or transporte_urllib
        self._espera = espera
        self._tamanho_maximo = tamanho_maximo

    def upload(
        self,
        token: str,
        pedido: PedidoPublicacao,
        arquivo: Path,
        retomada: Retomada | None = None,
    ) -> ResultadoEnvio:
        retomada = retomada or Retomada()
        # RN-11: publicação já confirmada pela rede nunca é enviada de novo.
        if retomada.video_id is not None:
            return ResultadoEnvio(retomada.video_id)
        if pedido.privacidade != "public":
            raise PublisherRejectedError(
                "o LinkedIn só recebe vídeo público neste adaptador (sem valor confirmado na doc)"
            )
        tamanho = arquivo.stat().st_size
        if tamanho == 0:
            raise PublisherRejectedError("arquivo de vídeo vazio")
        if tamanho > self._tamanho_maximo:
            raise PublisherRejectedError("arquivo de vídeo acima do limite do LinkedIn (5 GB)")
        video, token_envio, faixas = self._inicia(token, tamanho)
        retomada.ao_criar_sessao(video)
        etags = self._envia_partes(arquivo, faixas)
        self._finaliza(token, video, token_envio, etags)
        self._espera_processamento(token, video)
        post = self._publica(token, video, pedido)
        retomada.ao_receber_video(post)
        return ResultadoEnvio(post)

    def schedule(
        self,
        token: str,
        pedido: PedidoPublicacao,
        arquivo: Path,
        publicar_em: datetime,
        retomada: Retomada | None = None,
    ) -> ResultadoEnvio:
        raise NotImplementedError(
            "o LinkedIn não tem agendamento nativo comprovado (RN-07): publica no horário"
        )

    def status(self, token: str, external_id: str) -> EstadoPublicacao:
        if not external_id.startswith("urn:li:"):
            raise ValueError("ID de publicação do LinkedIn inválido")
        status, _cab, dados = self._transporte(
            "GET",
            f"{API_URL}/rest/posts/{quote(external_id, safe='')}",
            _cabecalhos(token),
            b"",
            TIMEOUT_SECONDS,
        )
        if status == 200:
            return EstadoPublicacao(existe=True)
        if status == 404:
            return EstadoPublicacao(existe=False)
        raise _erro(status, dados)

    def _inicia(self, token: str, tamanho: int) -> tuple[str, str, list[tuple[str, int, int]]]:
        corpo = json.dumps(
            {
                "initializeUploadRequest": {
                    "owner": self._pessoa_urn,
                    "fileSizeBytes": tamanho,
                    "uploadCaptions": False,
                    "uploadThumbnail": False,
                }
            }
        ).encode("utf-8")
        cabecalhos = {**_cabecalhos(token), "Content-Type": "application/json"}
        status, _cab, dados = self._transporte(
            "POST",
            f"{API_URL}/rest/videos?action=initializeUpload",
            cabecalhos,
            corpo,
            TIMEOUT_SECONDS,
        )
        if status != 200:
            raise _erro(status, dados)
        valor = _json(dados).get("value")
        if not isinstance(valor, dict):
            raise TemporaryJobError("o LinkedIn não devolveu os dados do envio")
        video = valor.get("video")
        token_envio = valor.get("uploadToken", "")
        instrucoes = valor.get("uploadInstructions")
        if not isinstance(video, str) or not video or not isinstance(instrucoes, list):
            raise TemporaryJobError("o LinkedIn não devolveu o URN do vídeo nem as faixas")
        faixas: list[tuple[str, int, int]] = []
        for instrucao in instrucoes:
            if not isinstance(instrucao, dict):
                raise TemporaryJobError("faixa de envio inesperada do LinkedIn")
            url = instrucao.get("uploadUrl")
            primeiro = instrucao.get("firstByte")
            ultimo = instrucao.get("lastByte")
            if not (
                isinstance(url, str)
                and isinstance(primeiro, int)
                and isinstance(ultimo, int)
                and 0 <= primeiro <= ultimo < tamanho
            ):
                raise TemporaryJobError("faixa de envio inválida devolvida pelo LinkedIn")
            faixas.append((url, primeiro, ultimo))
        if not faixas:
            raise TemporaryJobError("o LinkedIn não devolveu faixas de envio")
        return video, token_envio if isinstance(token_envio, str) else "", faixas

    def _envia_partes(self, arquivo: Path, faixas: list[tuple[str, int, int]]) -> list[str]:
        etags: list[str] = []
        with arquivo.open("rb") as origem:
            for url, primeiro, ultimo in faixas:
                origem.seek(primeiro)
                bloco = origem.read(ultimo - primeiro + 1)
                if len(bloco) != ultimo - primeiro + 1:
                    raise PublisherRejectedError("o arquivo de vídeo mudou de tamanho no envio")
                # A URL de upload é assinada: sem Authorization, como na doc.
                cabecalhos = {
                    "Content-Type": "application/octet-stream",
                    "Content-Length": str(len(bloco)),
                }
                status, cab, dados = self._transporte(
                    "PUT", url, cabecalhos, bloco, TIMEOUT_SECONDS
                )
                if status != 200:
                    raise _erro(status, dados)
                etag = _cabecalho(cab, "etag")
                if not etag:
                    raise TemporaryJobError("o LinkedIn não devolveu o ETag da parte")
                etags.append(etag)
        return etags

    def _finaliza(self, token: str, video: str, token_envio: str, etags: list[str]) -> None:
        corpo = json.dumps(
            {
                "finalizeUploadRequest": {
                    "video": video,
                    "uploadToken": token_envio,
                    "uploadedPartIds": etags,
                }
            }
        ).encode("utf-8")
        cabecalhos = {**_cabecalhos(token), "Content-Type": "application/json"}
        status, _cab, dados = self._transporte(
            "POST",
            f"{API_URL}/rest/videos?action=finalizeUpload",
            cabecalhos,
            corpo,
            TIMEOUT_SECONDS,
        )
        if status != 200:
            raise _erro(status, dados)

    def _espera_processamento(self, token: str, video: str) -> None:
        for _ in range(TENTATIVAS_PROCESSAMENTO):
            status, _cab, dados = self._transporte(
                "GET",
                f"{API_URL}/rest/videos/{quote(video, safe='')}",
                _cabecalhos(token),
                b"",
                TIMEOUT_SECONDS,
            )
            if status != 200:
                raise _erro(status, dados)
            estado = _json(dados).get("status")
            if estado == STATUS_DISPONIVEL:
                return
            if estado == STATUS_FALHOU:
                raise PublisherRejectedError("o LinkedIn não processou o vídeo (PROCESSING_FAILED)")
            if estado not in ESTADOS_EM_ANDAMENTO:
                raise TemporaryJobError("estado de processamento inesperado do LinkedIn")
            self._espera(INTERVALO_PROCESSAMENTO_S)
        raise TemporaryJobError("o LinkedIn ainda processa o vídeo: nova tentativa")

    def _publica(self, token: str, video: str, pedido: PedidoPublicacao) -> str:
        corpo = json.dumps(
            {
                "author": self._pessoa_urn,
                "commentary": pedido.descricao,
                "visibility": "PUBLIC",
                "distribution": {
                    "feedDistribution": "MAIN_FEED",
                    "targetEntities": [],
                    "thirdPartyDistributionChannels": [],
                },
                "content": {"media": {"title": pedido.titulo, "id": video}},
                "lifecycleState": "PUBLISHED",
                "isReshareDisabledByAuthor": False,
            }
        ).encode("utf-8")
        cabecalhos = {**_cabecalhos(token), "Content-Type": "application/json"}
        status, cab, dados = self._transporte(
            "POST", f"{API_URL}/rest/posts", cabecalhos, corpo, TIMEOUT_SECONDS
        )
        if status != 201:
            raise _erro(status, dados)
        post = _cabecalho(cab, "x-restli-id")
        if not post:
            raise TemporaryJobError("o LinkedIn não devolveu o ID da publicação")
        return post
