"""Sugestões de ajuste dos horários de pico a partir das métricas do canal (RF-28, F5-T07).

Um horário (dia e hora, no fuso do usuário) vira sugestão quando tem pelo menos
`MINIMO_DE_AMOSTRAS` publicações do YouTube com métrica e a média de visualizações dessas
publicações é ao menos `FATOR_MINIMO` vezes a média de todo o canal. A média do canal
inclui as próprias amostras do horário. Nada muda sem aceite: aceitar grava a hora em
`peak_hours` (RF-11); recusar só marca a sugestão, que não volta.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime
from statistics import mean
from zoneinfo import ZoneInfo

from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from youchannel_engine.db.models import MetricaDaPublicacao, Publication, SugestaoDePico
from youchannel_engine.jobs.metricas import PUBLICADO, REDE_DAS_METRICAS
from youchannel_engine.scheduler.peaks import (
    gravar_janelas,
    horas_para_janelas,
    janelas_para_horas,
    ler_janelas,
)

MINIMO_DE_AMOSTRAS = 3
FATOR_MINIMO = 2.0
METRICA_DE_DESEMPENHO = "views"

ESTADO_PENDENTE = "pendente"
ESTADO_ACEITA = "aceita"
ESTADO_RECUSADA = "recusada"


class SugestaoNaoEncontrada(LookupError):
    """A sugestão pedida não existe para a rede de métricas."""


class SugestaoJaDecidida(ValueError):
    """A sugestão já foi aceita ou recusada; uma decisão não muda depois."""


@dataclass(frozen=True)
class Amostra:
    """Uma publicação com métrica: dia (0 = segunda), hora local e visualizações."""

    dia: int
    hora: int
    visualizacoes: float


@dataclass(frozen=True)
class Sugestao:
    """Horário candidato, antes de gravar."""

    dia: int
    hora: int
    media_slot: float
    media_canal: float
    amostras: int


@dataclass(frozen=True)
class SugestaoGravada:
    """Sugestão como a API a devolve."""

    id: int
    dia: int
    hora: int
    media_slot: float
    media_canal: float
    amostras: int


def sugerir(amostras: Iterable[Amostra]) -> list[Sugestao]:
    """Função pura: os horários que passam no critério, em ordem de dia e hora."""
    lista = list(amostras)
    if not lista:
        return []
    media_canal = mean(amostra.visualizacoes for amostra in lista)
    if media_canal <= 0:
        return []
    por_horario: dict[tuple[int, int], list[float]] = defaultdict(list)
    for amostra in lista:
        por_horario[(amostra.dia, amostra.hora)].append(amostra.visualizacoes)
    sugestoes: list[Sugestao] = []
    for (dia, hora), valores in sorted(por_horario.items()):
        if len(valores) < MINIMO_DE_AMOSTRAS:
            continue
        media_slot = mean(valores)
        if media_slot >= FATOR_MINIMO * media_canal:
            sugestoes.append(
                Sugestao(
                    dia=dia,
                    hora=hora,
                    media_slot=media_slot,
                    media_canal=media_canal,
                    amostras=len(valores),
                )
            )
    return sugestoes


def _amostras(session: Session, fuso: str) -> list[Amostra]:
    """A coleta mais recente de cada publicação publicada do YouTube, no horário local."""
    linhas = session.execute(
        select(MetricaDaPublicacao, Publication)
        .join(Publication, Publication.id == MetricaDaPublicacao.publication_id)
        .where(
            Publication.network == REDE_DAS_METRICAS,
            Publication.state == PUBLICADO,
            Publication.scheduled_for.is_not(None),
        )
        .order_by(MetricaDaPublicacao.coletado_em.desc(), MetricaDaPublicacao.id.desc())
    ).all()
    zona = ZoneInfo(fuso)
    vistos: set[int] = set()
    amostras: list[Amostra] = []
    for metrica, publicacao in linhas:
        if publicacao.id in vistos:
            continue
        vistos.add(publicacao.id)
        if METRICA_DE_DESEMPENHO not in metrica.valores or publicacao.scheduled_for is None:
            continue
        local = publicacao.scheduled_for.astimezone(zona)
        amostras.append(
            Amostra(
                dia=local.weekday(),
                hora=local.hour,
                visualizacoes=metrica.valores[METRICA_DE_DESEMPENHO],
            )
        )
    return amostras


def _gravada(linha: SugestaoDePico) -> SugestaoGravada:
    return SugestaoGravada(
        id=linha.id,
        dia=linha.weekday,
        hora=linha.hour,
        media_slot=linha.media_slot,
        media_canal=linha.media_canal,
        amostras=linha.amostras,
    )


def atualizar_e_listar(engine: Engine, fuso: str, agora: datetime) -> list[SugestaoGravada]:
    """Recalcula as sugestões pendentes e devolve as pendentes.

    Sugestões já aceitas ou recusadas não são tocadas. Pendentes que deixaram de passar
    no critério saem da lista.
    """
    with Session(engine) as session:
        candidatas = {(s.dia, s.hora): s for s in sugerir(_amostras(session, fuso))}
        existentes = session.scalars(
            select(SugestaoDePico).where(SugestaoDePico.network == REDE_DAS_METRICAS)
        ).all()
        por_horario = {(linha.weekday, linha.hour): linha for linha in existentes}
        for linha in existentes:
            if linha.state == ESTADO_PENDENTE and (linha.weekday, linha.hour) not in candidatas:
                session.delete(linha)
        for chave, sugestao in candidatas.items():
            existente = por_horario.get(chave)
            if existente is None:
                session.add(
                    SugestaoDePico(
                        network=REDE_DAS_METRICAS,
                        weekday=sugestao.dia,
                        hour=sugestao.hora,
                        state=ESTADO_PENDENTE,
                        media_slot=sugestao.media_slot,
                        media_canal=sugestao.media_canal,
                        amostras=sugestao.amostras,
                        criada_em=agora,
                        decidida_em=None,
                    )
                )
            elif existente.state == ESTADO_PENDENTE:
                existente.media_slot = sugestao.media_slot
                existente.media_canal = sugestao.media_canal
                existente.amostras = sugestao.amostras
        session.commit()
        pendentes = session.scalars(
            select(SugestaoDePico)
            .where(
                SugestaoDePico.network == REDE_DAS_METRICAS,
                SugestaoDePico.state == ESTADO_PENDENTE,
            )
            .order_by(SugestaoDePico.weekday, SugestaoDePico.hour)
        ).all()
        return [_gravada(linha) for linha in pendentes]


def decidir(engine: Engine, sugestao_id: int, aceitar: bool, agora: datetime) -> SugestaoGravada:
    """Aceita ou recusa uma sugestão pendente. Aceitar grava a hora na tabela de picos."""
    with Session(engine) as session:
        linha = session.get(SugestaoDePico, sugestao_id)
        if linha is None or linha.network != REDE_DAS_METRICAS:
            raise SugestaoNaoEncontrada(sugestao_id)
        if linha.state != ESTADO_PENDENTE:
            raise SugestaoJaDecidida(sugestao_id)
        dia, hora = linha.weekday, linha.hour

    if aceitar:
        horas = janelas_para_horas(ler_janelas(engine, REDE_DAS_METRICAS)) | {(dia, hora)}
        gravar_janelas(engine, REDE_DAS_METRICAS, horas_para_janelas(horas))

    with Session(engine) as session:
        atual = session.get(SugestaoDePico, sugestao_id)
        if atual is None:
            raise SugestaoNaoEncontrada(sugestao_id)
        atual.state = ESTADO_ACEITA if aceitar else ESTADO_RECUSADA
        atual.decidida_em = agora
        session.commit()
        return _gravada(atual)
