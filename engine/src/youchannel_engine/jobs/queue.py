"""Fila persistida em SQLite: enfileirar, reservar, avançar estados e recuperar (RF-02).

Todas as datas são UTC (RN-09). `now` é opcional em cada operação para que os testes
controlem o relógio; em produção vale o horário atual.
"""

from __future__ import annotations

import logging
import random
import threading
from collections.abc import Collection
from contextlib import nullcontext
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from enum import StrEnum
from typing import Any, cast

from sqlalchemy import Connection, CursorResult, Engine, Result, or_, select, true, update
from sqlalchemy.orm import Session

from youchannel_engine.db.models import Job
from youchannel_engine.jobs.errors import TransicaoInvalidaError
from youchannel_engine.jobs.retry import MAX_RETRIES, QUOTA_DEFAULT_WAIT, retry_delay

logger = logging.getLogger(__name__)

# Tem horário marcado (RN-07): os workers o pegam antes do restante e há um reservado a ele.
KIND_PRIORITARIO = "publicar"
# Marca no payload o job que o usuário mandou repetir, distinto da retomada após queda.
PAYLOAD_REPETIDO = "manual_retry"


class JobState(StrEnum):
    NA_FILA = "na_fila"
    EM_EXECUCAO = "em_execucao"
    AGUARDANDO_QUOTA = "aguardando_quota"
    CONCLUIDO = "concluido"
    FALHOU = "falhou"
    PAUSADO = "pausado"
    CANCELADO = "cancelado"


PRONTOS = (JobState.NA_FILA, JobState.AGUARDANDO_QUOTA)
# Ações do usuário na tela Fila (RF-02): pausar só o que ainda não começou; repetir o que parou.
PAUSAVEIS = PRONTOS
CANCELAVEIS = (JobState.NA_FILA, JobState.AGUARDANDO_QUOTA, JobState.PAUSADO)
REPETIVEIS = (JobState.FALHOU, JobState.CANCELADO)


@dataclass(frozen=True, slots=True)
class ClaimedJob:
    """Job reservado por um worker para execução."""

    id: int
    item_id: int | None
    kind: str
    attempts: int
    payload: dict[str, Any] | None


def _agora(now: datetime | None) -> datetime:
    return datetime.now(UTC) if now is None else now


class JobQueue:
    def __init__(self, engine: Engine) -> None:
        self._engine = engine
        # Reservas são serializadas dentro do processo: os workers são threads.
        self._reserva = threading.Lock()

    def enqueue(
        self,
        item_id: int | None,
        kind: str,
        payload: dict[str, Any] | None = None,
        now: datetime | None = None,
        conexao: Connection | None = None,
    ) -> int:
        """Grava o job. Com uma `conexao` já em transação, quem a abriu é quem confirma."""
        moment = _agora(now)
        with Session(self._engine if conexao is None else conexao) as session:
            job = Job(
                item_id=item_id,
                kind=kind,
                state=JobState.NA_FILA,
                payload=payload,
                progress=0,
                attempts=0,
                next_run_at=moment,
                created_at=moment,
                updated_at=moment,
            )
            session.add(job)
            session.commit()
            return job.id

    def enqueue_unless_active(
        self, kind: str, equivalentes: Collection[str] = (), now: datetime | None = None
    ) -> int:
        """Devolve o job pendente ou em execução de `kind` (ou equivalente); sem ele, cria um.

        Sem item. A consulta e a gravação são atômicas entre threads do motor. Pausado não conta:
        só roda se o usuário retomar.
        """
        with self._reserva:
            with Session(self._engine) as session:
                ativo = session.scalar(
                    select(Job.id)
                    .where(
                        Job.kind.in_((kind, *equivalentes)),
                        Job.state.in_((*PRONTOS, JobState.EM_EXECUCAO)),
                    )
                    .order_by(Job.id)
                    .limit(1)
                )
            return ativo if ativo is not None else self.enqueue(None, kind, None, now=now)

    def claim_next(
        self, now: datetime | None = None, kinds: Collection[str] | None = None
    ) -> ClaimedJob | None:
        """Reserva o job pronto mais antigo cuja hora chegou. Devolve None se não houver.

        `kinds` restringe os tipos aceitos.
        """
        moment = _agora(now)
        with self._reserva, Session(self._engine) as session:
            candidato = session.scalars(
                select(Job.id)
                .where(
                    Job.state.in_(PRONTOS),
                    or_(Job.next_run_at.is_(None), Job.next_run_at <= moment),
                    Job.kind.in_(kinds) if kinds is not None else true(),
                )
                .order_by(Job.next_run_at, Job.id)
                .limit(1)
            ).first()
            if candidato is None:
                return None
            resultado = session.execute(
                update(Job)
                .where(Job.id == candidato, Job.state.in_(PRONTOS))
                .values(state=JobState.EM_EXECUCAO, updated_at=moment)
            )
            session.commit()
            if _linhas(resultado) != 1:
                return None
            job = session.get(Job, candidato)
            assert job is not None
            return ClaimedJob(
                id=job.id,
                item_id=job.item_id,
                kind=job.kind,
                attempts=job.attempts,
                payload=job.payload,
            )

    def mark_progress(self, job_id: int, percent: int, now: datetime | None = None) -> None:
        if not 0 <= percent <= 100:
            raise ValueError(f"progresso fora de 0 a 100: {percent}")
        self._atualiza(job_id, _agora(now), progress=percent)

    def complete(self, job_id: int, now: datetime | None = None) -> None:
        self._atualiza(
            job_id,
            _agora(now),
            state=JobState.CONCLUIDO,
            progress=100,
            error=None,
            next_run_at=None,
        )

    def fail_temporary(
        self,
        job_id: int,
        message: str,
        now: datetime | None = None,
        rng: random.Random | None = None,
    ) -> JobState:
        """Conta uma tentativa que falhou. Agenda a retentativa ou, após a última, falha."""
        moment = _agora(now)
        sorteio = rng if rng is not None else random.Random()
        with Session(self._engine) as session:
            job = _carrega(session, job_id)
            job.attempts += 1
            job.error = message
            job.updated_at = moment
            if job.attempts <= MAX_RETRIES:
                job.state = JobState.NA_FILA
                job.next_run_at = moment + retry_delay(job.attempts, sorteio)
            else:
                job.state = JobState.FALHOU
                job.next_run_at = None
            session.commit()
            logger.info("job %s: tentativa %s falhou, estado %s", job_id, job.attempts, job.state)
            return JobState(job.state)

    def wait_quota(
        self,
        job_id: int,
        message: str,
        retry_at: datetime | None = None,
        now: datetime | None = None,
    ) -> None:
        """Quota esgotada: não conta como tentativa (RN-06)."""
        moment = _agora(now)
        proxima = retry_at if retry_at is not None else moment + QUOTA_DEFAULT_WAIT
        self._atualiza(
            job_id,
            moment,
            state=JobState.AGUARDANDO_QUOTA,
            error=message,
            next_run_at=proxima,
        )

    def save_result(self, job_id: int, result: dict[str, Any]) -> None:
        """Grava o resultado do job. O estado só muda ao concluir (`complete`)."""
        self._atualiza(job_id, _agora(None), result=result)

    def fail_definitive(self, job_id: int, message: str, now: datetime | None = None) -> None:
        self._atualiza(
            job_id,
            _agora(now),
            state=JobState.FALHOU,
            error=message,
            next_run_at=None,
        )

    def release(self, job_id: int, delay: timedelta, now: datetime | None = None) -> None:
        """Devolve à fila, após `delay`, um job cujo estado final não pôde ser gravado (R16-07).

        Só age se o job ainda estiver em execução. Não conta tentativa, como na recuperação.
        """
        moment = _agora(now)
        with Session(self._engine) as session:
            session.execute(
                update(Job)
                .where(Job.id == job_id, Job.state == JobState.EM_EXECUCAO)
                .values(state=JobState.NA_FILA, next_run_at=moment + delay, updated_at=moment)
            )
            session.commit()

    def recover_interrupted(self, now: datetime | None = None) -> int:
        """Devolve à fila os jobs que estavam em execução quando o motor caiu (RNF-09).

        Chamado uma vez ao iniciar, antes de qualquer worker. Não conta tentativa.
        """
        moment = _agora(now)
        with Session(self._engine) as session:
            resultado = session.execute(
                update(Job)
                .where(Job.state == JobState.EM_EXECUCAO)
                .values(state=JobState.NA_FILA, next_run_at=moment, updated_at=moment)
            )
            session.commit()
            recuperados = _linhas(resultado)
        if recuperados:
            logger.info("%s job(s) interrompido(s) voltaram à fila", recuperados)
        return recuperados

    def pause(self, job_id: int, now: datetime | None = None) -> None:
        self._transita(job_id, PAUSAVEIS, JobState.PAUSADO, _agora(now))

    def resume(self, job_id: int, now: datetime | None = None) -> None:
        moment = _agora(now)
        self._transita(job_id, (JobState.PAUSADO,), JobState.NA_FILA, moment, next_run_at=moment)

    def cancel(self, job_id: int, now: datetime | None = None) -> None:
        self._transita(job_id, CANCELAVEIS, JobState.CANCELADO, _agora(now), next_run_at=None)

    def retry(
        self, job_id: int, now: datetime | None = None, conexao: Connection | None = None
    ) -> None:
        """Repete um job falho ou cancelado, com as tentativas zeradas.

        Com uma `conexao` já em transação, quem a abriu é quem confirma.
        """
        moment = _agora(now)
        with Session(self._engine if conexao is None else conexao) as session:
            payload = _carrega(session, job_id).payload
        marca: dict[str, object] = {}
        if payload is not None:
            marca["payload"] = {**payload, PAYLOAD_REPETIDO: True}
        self._transita(
            job_id,
            REPETIVEIS,
            JobState.NA_FILA,
            moment,
            attempts=0,
            error=None,
            progress=0,
            next_run_at=moment,
            conexao=conexao,
            **marca,
        )

    def _transita(
        self,
        job_id: int,
        origens: tuple[JobState, ...],
        destino: JobState,
        moment: datetime,
        conexao: Connection | None = None,
        **valores: object,
    ) -> None:
        """Muda o estado só se o job ainda estiver numa origem válida (atômico com a reserva)."""
        # Com `conexao`, quem chama já tem a trava de escrita do SQLite: pegar `_reserva` aqui
        # inverteria a ordem das travas com `claim_next`.
        trava = self._reserva if conexao is None else nullcontext()
        with trava, Session(self._engine if conexao is None else conexao) as session:
            resultado = session.execute(
                update(Job)
                .where(Job.id == job_id, Job.state.in_(origens))
                .values(state=destino, updated_at=moment, **valores)
            )
            session.commit()
            if _linhas(resultado) == 1:
                return
            job = _carrega(session, job_id)
            raise TransicaoInvalidaError(
                f"job {job_id} está em '{job.state}'; a ação não vale nesse estado"
            )

    def _atualiza(self, job_id: int, moment: datetime, **valores: object) -> None:
        with Session(self._engine) as session:
            job = _carrega(session, job_id)
            for campo, valor in valores.items():
                setattr(job, campo, valor)
            job.updated_at = moment
            session.commit()


def _linhas(resultado: Result[Any]) -> int:
    # O SQLite devolve CursorResult para UPDATE; a tipagem genérica de Result não expõe rowcount.
    return cast(CursorResult[Any], resultado).rowcount


def _carrega(session: Session, job_id: int) -> Job:
    job = session.get(Job, job_id)
    if job is None:
        raise LookupError(f"job {job_id} não existe")
    return job
