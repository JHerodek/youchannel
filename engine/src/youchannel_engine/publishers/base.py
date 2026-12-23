"""Interface única dos adaptadores de rede (RN-12): upload, agendamento e status.

O access token chega a cada chamada, vindo do main (RN-08); o adaptador não o guarda nem o
registra em log. A renovação do token é do main. Métricas entram com a Fase 5 (F5-T05).
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Literal, Protocol, runtime_checkable

Privacidade = Literal["public", "unlisted", "private"]


@dataclass(frozen=True, slots=True)
class PedidoPublicacao:
    titulo: str
    descricao: str
    tags: tuple[str, ...] = ()
    privacidade: Privacidade = "public"


@dataclass(frozen=True, slots=True)
class ResultadoEnvio:
    external_id: str


@dataclass(frozen=True, slots=True)
class EstadoPublicacao:
    existe: bool
    privacidade: str | None = None
    processamento: str | None = None
    publica_em: str | None = None


def _ignora(_: str) -> None:
    return None


def _nada() -> None:
    return None


@dataclass
class Retomada:
    """Estado que o chamador guarda para retomar o envio sem reenviar (RF-27, RN-11).

    `sessao` é a URL do upload retomável; `video_id` é o ID já recebido da rede. Os callbacks
    avisam o chamador a tempo de gravar cada um, antes de o envio continuar.
    """

    sessao: str | None = None
    video_id: str | None = None
    ao_criar_sessao: Callable[[str], None] = field(default=_ignora)
    ao_receber_video: Callable[[str], None] = field(default=_ignora)
    # A rede recusou o envio já guardado: o chamador apaga o ID para a próxima tentativa reenviar.
    ao_descartar_video: Callable[[], None] = field(default=_nada)
    # Sessão deixada por um reagendamento: conferir se já virou vídeo antes de criar outra.
    sessao_anterior: str | None = None
    # Tamanho do arquivo com que `sessao` ou `sessao_anterior` foi aberta; None se desconhecido.
    tamanho_sessao: int | None = None


class Publisher(Protocol):
    network: str

    def upload(
        self,
        token: str,
        pedido: PedidoPublicacao,
        arquivo: Path,
        retomada: Retomada | None = None,
    ) -> ResultadoEnvio: ...

    def schedule(
        self,
        token: str,
        pedido: PedidoPublicacao,
        arquivo: Path,
        publicar_em: datetime,
        retomada: Retomada | None = None,
    ) -> ResultadoEnvio: ...

    def status(self, token: str, external_id: str) -> EstadoPublicacao: ...


@runtime_checkable
class ComCapa(Protocol):
    """Rede cuja API aceita capa enviada à parte do vídeo (RF-20)."""

    def definir_capa(self, token: str, video_id: str, imagem: Path) -> None: ...
