"""Rotinas periódicas em segundo plano (RF-32, RF-33).

- Coleta de comentários: diária (EF-Q30), no máximo uma a cada 24 h.
- Análise semanal de comentários: no máximo uma a cada 7 dias; o próprio job confere a
  configuração e se há comentários novos antes de chamar o LLM.

O tique chama `enfileira_rotinas`; ele só enfileira quando não há job do tipo dentro do intervalo
(em qualquer estado), então um job pendente ou em retentativa nunca é duplicado. A EF não fixa
hora do dia nem dia da semana: o intervalo conta a partir do último job do tipo.
"""

from __future__ import annotations

from datetime import datetime, timedelta

from sqlalchemy import Engine, func, select
from sqlalchemy.orm import Session

from youchannel_engine.comments.coleta import KIND_COLETAR_COMENTARIOS
from youchannel_engine.db.models import Job
from youchannel_engine.jobs.queue import JobQueue

KIND_ANALISAR_COMENTARIOS_SEMANAL = "analisar_comentarios_semanal"
INTERVALO_DA_COLETA = timedelta(hours=24)
INTERVALO_DA_ANALISE = timedelta(days=7)

ROTINAS = (
    (KIND_COLETAR_COMENTARIOS, INTERVALO_DA_COLETA),
    (KIND_ANALISAR_COMENTARIOS_SEMANAL, INTERVALO_DA_ANALISE),
)


def enfileira_rotinas(engine: Engine, fila: JobQueue, agora: datetime) -> list[int]:
    """Enfileira as rotinas devidas e devolve os IDs dos jobs criados."""
    criados: list[int] = []
    for kind, intervalo in ROTINAS:
        with Session(engine) as session:
            ultimo = session.scalar(select(func.max(Job.created_at)).where(Job.kind == kind))
        if ultimo is None or agora - ultimo >= intervalo:
            criados.append(fila.enqueue(None, kind, None, now=agora))
    return criados
