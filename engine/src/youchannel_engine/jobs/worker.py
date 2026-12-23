"""Workers do motor: reservam jobs da fila e executam o handler do tipo (RF-02, RN-06).

Handlers são funções `handler(ctx)`. O que dizer à fila:
- retorno normal: job concluído;
- `TemporaryJobError`: tentativa falhou, entra na política de retentativas;
- `QuotaExceededError`: `aguardando_quota`, sem contar tentativa;
- qualquer outra exceção: falha definitiva, registrada no log (não há retentativa cega).

Se a gravação desse estado falhar (SQLite travado, disco cheio), ela é repetida e, por fim, o
job volta à fila, para não ficar preso em `em_execucao` até o motor reiniciar.
"""

from __future__ import annotations

import logging
import random
import sys
import threading
import time
import traceback
from collections.abc import Callable, Collection, Mapping
from dataclasses import dataclass
from datetime import datetime, timedelta
from functools import partial
from typing import Any

from sqlalchemy.exc import SQLAlchemyError

from youchannel_engine.jobs.errors import QuotaExceededError, TemporaryJobError
from youchannel_engine.jobs.queue import KIND_PRIORITARIO, ClaimedJob, JobQueue

logger = logging.getLogger(__name__)

# Esperas entre as tentativas de gravar o estado final de um job (3 tentativas no total).
ESPERAS_DA_GRAVACAO = (0.1, 0.5)
# Quanto espera para rodar de novo o job devolvido à fila, para não repetir em laço.
ESPERA_DO_REPROCESSO = timedelta(minutes=1)


def _registra_falha(mensagem: str, *args: object) -> None:
    """Como `logger.exception`, sem a mensagem das exceções do banco.

    Ela pode trazer texto do usuário: ficam só o tipo e a pilha de chamadas.
    """
    exc = sys.exc_info()[1]
    if not isinstance(exc, SQLAlchemyError):
        logger.exception(mensagem, *args)
        return
    pilha = "".join(traceback.format_tb(exc.__traceback__))
    logger.error(f"{mensagem}\n%s%s", *args, pilha, type(exc).__name__)


def _motivo_da_falha(exc: Exception) -> str:
    """Texto de `Job.error`, exibido na tela Fila."""
    if isinstance(exc, SQLAlchemyError):
        return f"{type(exc).__name__}: falha ao acessar o banco de dados"
    return f"{type(exc).__name__}: {exc}"


@dataclass(frozen=True, slots=True)
class JobContext:
    """O que o handler recebe: dados do job e um jeito de informar o progresso."""

    job_id: int
    item_id: int | None
    kind: str
    attempts: int
    payload: dict[str, Any] | None
    _queue: JobQueue

    def report_progress(self, percent: int) -> None:
        self._queue.mark_progress(self.job_id, percent)

    def set_result(self, result: dict[str, Any]) -> None:
        self._queue.save_result(self.job_id, result)


Handler = Callable[[JobContext], None]


class Worker:
    def __init__(
        self,
        queue: JobQueue,
        handlers: Mapping[str, Handler],
        rng: random.Random | None = None,
        kinds: Collection[str] | None = None,
        ao_terminar: Callable[[ClaimedJob], None] | None = None,
    ) -> None:
        self._queue = queue
        self._kinds = kinds
        self._ao_terminar = ao_terminar
        self._handlers = handlers
        self._rng = rng if rng is not None else random.Random()
        # Jobs que não puderam nem voltar à fila; nova tentativa a cada ciclo.
        self._presos: set[int] = set()

    def process_next(self, now: datetime | None = None) -> bool:
        """Executa um job pronto. Devolve False se a fila não tinha nada no momento."""
        for job_id in tuple(self._presos):
            self._libera(job_id, now)
        if self._kinds is None:
            # Publicação vencida sai antes de um lote mais antigo na fila (RN-07).
            reservado = self._queue.claim_next(now, (KIND_PRIORITARIO,))
            reservado = reservado or self._queue.claim_next(now)
        else:
            reservado = self._queue.claim_next(now, self._kinds)
        if reservado is None:
            return False
        self._executa(reservado, now)
        return True

    def _executa(self, reservado: ClaimedJob, now: datetime | None) -> None:
        handler = self._handlers.get(reservado.kind)
        if handler is None:
            motivo = f"sem handler para o tipo {reservado.kind!r}"
            self._grava(
                reservado.id, partial(self._queue.fail_definitive, reservado.id, motivo, now), now
            )
            return
        contexto = JobContext(
            job_id=reservado.id,
            item_id=reservado.item_id,
            kind=reservado.kind,
            attempts=reservado.attempts,
            payload=reservado.payload,
            _queue=self._queue,
        )
        gravacao: Callable[[], object]
        try:
            handler(contexto)
        except QuotaExceededError as exc:
            gravacao = partial(self._queue.wait_quota, reservado.id, str(exc), exc.retry_at, now)
        except TemporaryJobError as exc:
            gravacao = partial(self._queue.fail_temporary, reservado.id, str(exc), now, self._rng)
        except Exception as exc:
            _registra_falha("job %s (%s) falhou de forma definitiva", reservado.id, reservado.kind)
            gravacao = partial(
                self._queue.fail_definitive, reservado.id, _motivo_da_falha(exc), now
            )
        else:
            gravacao = partial(self._queue.complete, reservado.id, now)
        self._grava(reservado.id, gravacao, now)
        # Depois de gravado o estado: quem ouve já não vê o job como em execução.
        if self._ao_terminar is not None:
            try:
                self._ao_terminar(reservado)
            except Exception:
                _registra_falha("job %s: falha depois de terminar", reservado.id)

    def _grava(self, job_id: int, gravacao: Callable[[], object], now: datetime | None) -> None:
        """Grava o estado final, repetindo; se não der, devolve o job à fila (R16-07)."""
        for espera in (*ESPERAS_DA_GRAVACAO, None):
            try:
                gravacao()
                return
            except Exception:
                _registra_falha("job %s: falha ao gravar o estado final", job_id)
            if espera is not None:
                time.sleep(espera)
        self._libera(job_id, now)

    def _libera(self, job_id: int, now: datetime | None) -> None:
        try:
            self._queue.release(job_id, ESPERA_DO_REPROCESSO, now)
        except Exception:
            _registra_falha("job %s: não voltou à fila; nova tentativa depois", job_id)
            self._presos.add(job_id)
        else:
            self._presos.discard(job_id)


class WorkerPool:
    """Threads de worker que consomem a fila até `stop()`.

    Além dos `workers` de uso geral, há um reservado a publicações: um lote de transcrição ou
    edição ocupa todos os gerais por horas e não pode segurar o que tem horário (RN-07).
    """

    def __init__(
        self,
        queue: JobQueue,
        handlers: Mapping[str, Handler],
        workers: int = 2,
        poll_interval: float = 1.0,
        ao_terminar: Callable[[ClaimedJob], None] | None = None,
    ) -> None:
        self._ao_terminar = ao_terminar
        self._queue = queue
        self._handlers = handlers
        self._quantidade = workers
        self._intervalo = poll_interval
        self._parar = threading.Event()
        self._threads: list[threading.Thread] = []

    def start(self) -> None:
        self._parar.clear()
        papeis: list[tuple[str, Collection[str] | None]] = [
            (str(indice), None) for indice in range(self._quantidade)
        ]
        papeis.append((KIND_PRIORITARIO, (KIND_PRIORITARIO,)))
        for nome, kinds in papeis:
            worker = Worker(self._queue, self._handlers, kinds=kinds, ao_terminar=self._ao_terminar)
            thread = threading.Thread(
                target=self._laco,
                args=(worker,),
                name=f"youchannel-worker-{nome}",
                daemon=True,
            )
            thread.start()
            self._threads.append(thread)

    def stop(self, timeout: float = 5.0) -> None:
        self._parar.set()
        for thread in self._threads:
            thread.join(timeout)
        self._threads.clear()

    def _laco(self, worker: Worker) -> None:
        while not self._parar.is_set():
            try:
                ocupado = worker.process_next()
            except Exception:
                # Erro de banco não pode matar a thread: registra e tenta de novo depois.
                _registra_falha("erro no worker; nova tentativa em %s s", self._intervalo)
                ocupado = False
            if not ocupado:
                self._parar.wait(self._intervalo)
