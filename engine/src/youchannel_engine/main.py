"""Aplicação FastAPI do motor e ponto de entrada (`python -m youchannel_engine`)."""

from __future__ import annotations

import asyncio
import logging
import os
import subprocess
import sys
import threading
from collections.abc import AsyncIterator, Callable, Mapping
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import IO

import uvicorn
from fastapi import FastAPI
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from youchannel_engine import __version__, settings_store
from youchannel_engine.api.v1.router import api_router
from youchannel_engine.comments.analysis.fake import LLMFalsoDeComentarios
from youchannel_engine.comments.analysis.job import (
    KIND_ANALISAR_COMENTARIOS,
    criar_handler_analisar_comentarios,
)
from youchannel_engine.comments.coleta import (
    CONTA_CONECTADA,
    KIND_COLETAR_COMENTARIOS,
    REDE_INSTAGRAM,
    FonteDoInstagram,
    canal_do_youtube,
    criar_handler_coletar_comentarios,
    ig_user_id_conectado,
)
from youchannel_engine.comments.instagram import (
    ColetorDeComentariosInstagram,
    avisando_revogacao,
)
from youchannel_engine.comments.youtube import ColetorDeComentariosYouTube
from youchannel_engine.core.config import HOST, ConfigError, Settings
from youchannel_engine.core.errors import install_problem_handlers
from youchannel_engine.core.logging import configure_logging
from youchannel_engine.core.segredos import SegredosEmMemoria
from youchannel_engine.db.migrate import MigrationError, migrate_database
from youchannel_engine.db.models import Account
from youchannel_engine.db.session import create_sqlite_engine, database_path
from youchannel_engine.jobs.chain import (
    KIND_CORTAR_SILENCIOS,
    KIND_LEGENDAR,
    KIND_QUADROS,
    KIND_REENQUADRAR,
    arquivo_em_uso_e_temporario,
    depois_da_importacao,
    depois_da_legendagem,
    depois_da_transcricao,
    depois_do_corte,
    depois_do_reenquadramento,
)
from youchannel_engine.jobs.cleanup import (
    KINDS_DE_EDICAO,
    limpar_apos_edicao,
    repetir_limpezas_pendentes,
)
from youchannel_engine.jobs.errors import TemporaryJobError
from youchannel_engine.jobs.metricas import KIND_COLETAR_METRICAS, criar_handler_coletar_metricas
from youchannel_engine.jobs.queue import ClaimedJob, JobQueue
from youchannel_engine.jobs.rotinas import KIND_ANALISAR_COMENTARIOS_SEMANAL, enfileira_rotinas
from youchannel_engine.jobs.worker import Handler, JobContext, WorkerPool
from youchannel_engine.pipeline.automatico import aplica_modo_automatico
from youchannel_engine.pipeline.edit.handler import criar_handler_cortar_silencios
from youchannel_engine.pipeline.edit.handler_legendas import criar_handler_legendar
from youchannel_engine.pipeline.edit.handler_reenquadrar import criar_handler_reenquadrar
from youchannel_engine.pipeline.edit.silence import apagar_parciais_orfaos
from youchannel_engine.pipeline.fakes import LLMFalso, transcritor_falso
from youchannel_engine.pipeline.importer.handler import criar_handler_importar
from youchannel_engine.pipeline.metadata.factory import configuracao_llm, criar_cliente
from youchannel_engine.pipeline.metadata.handler import criar_handler_metadados
from youchannel_engine.pipeline.metadata.http import post_urllib
from youchannel_engine.pipeline.metadata.types import LLMClient
from youchannel_engine.pipeline.thumbnails.handler import criar_handler_thumbnails
from youchannel_engine.pipeline.transcribe.handler import criar_handler_transcrever
from youchannel_engine.pipeline.transcribe.modelo import (
    KIND_BAIXAR_MODELO,
    criar_handler_baixar_modelo,
)
from youchannel_engine.pipeline.transcribe.types import Transcriber, TranscriptResult
from youchannel_engine.pipeline.transcribe.whisper import MODELS_DIRNAME, make_whisper_transcriber
from youchannel_engine.publishers.base import Publisher
from youchannel_engine.publishers.falso import (
    REDES_DE_TESTE,
    ColetorFalsoDeMetricas,
    PublicadorFalso,
    preparar_derivado_de_teste,
    semear_picos_de_teste,
    semear_publicacao_de_teste,
    semear_regra_de_teste,
)
from youchannel_engine.publishers.google_calendar import (
    criar_agenda_falsa,
    criar_agenda_real,
    http_json,
)
from youchannel_engine.publishers.instagram import InstagramPublisher
from youchannel_engine.publishers.tiktok import TikTokPublisher
from youchannel_engine.publishers.youtube import YouTubePublisher
from youchannel_engine.scheduler.calendar_sync.api import ClienteDaAgenda
from youchannel_engine.scheduler.calendar_sync.fake import AgendaFalsaDoGoogle
from youchannel_engine.scheduler.dispatch import (
    KIND_PUBLICAR,
    conta_requer_acao,
    criar_handler_publicacao,
    enfileira_vencidas,
)

# Redes de destino dos metadados gerados após a transcrição. Instagram e TikTok entram com a
# F3-3-T07; gerar para todas custa chamadas ao LLM mesmo sem conta (pendência registrada no plano).
REDES_DOS_METADADOS = ["youtube", "instagram", "tiktok"]


def _transcritor_da_configuracao(
    engine: Engine, models_dir: Path, ffmpeg: str = "ffmpeg"
) -> Transcriber:
    """Lê o modelo escolhido nas Configurações a cada job; cada modelo é carregado uma vez."""
    carregados: dict[str, Transcriber] = {}

    def transcreve(video: Path, idioma: str | None) -> TranscriptResult:
        nome = settings_store.valor(engine, "transcription_model")
        if nome not in carregados:
            carregados[nome] = make_whisper_transcriber(models_dir, nome, ffmpeg=ffmpeg)
        return carregados[nome](video, idioma)

    return transcreve


def _cliente_do_llm(engine: Engine, segredos: SegredosEmMemoria) -> Callable[[], LLMClient]:
    """A chave vem da memória do motor, entregue pelo main; nunca do banco ou do payload."""

    def fabrica() -> LLMClient:
        provedor, modelo = configuracao_llm(engine)
        chave = segredos.llm(provedor)
        if not chave:
            raise TemporaryJobError("chave do LLM não configurada: informe em Configurações")
        return criar_cliente(provedor, chave, modelo)

    return fabrica


def handlers_do_pipeline(
    settings: Settings,
    engine: Engine,
    fila: JobQueue,
    segredos: SegredosEmMemoria | None = None,
    publicadores: Mapping[str, Publisher] | None = None,
) -> dict[str, Handler]:
    """Handlers padrão com o encadeamento importar → transcrever → metadados (RF-04, RF-06).

    Modo de teste (`fake_pipeline`): transcrição e LLM falsos. Fora dele, o LLM usa a chave
    entregue pelo main e o Whisper usa o modelo das Configurações.
    """
    segredos = segredos or SegredosEmMemoria()
    models_dir = settings.data_dir / MODELS_DIRNAME
    transcritor: Transcriber
    fabrica: Callable[[], LLMClient]
    if settings.fake_pipeline:
        transcritor = transcritor_falso
        fabrica = LLMFalso
    else:
        transcritor = _transcritor_da_configuracao(engine, models_dir, settings.ffmpeg)
        fabrica = _cliente_do_llm(engine, segredos)
    metadados = criar_handler_metadados(engine, fabrica)
    analise_de_comentarios = criar_handler_analisar_comentarios(
        engine,
        (lambda: LLMFalsoDeComentarios()) if settings.fake_pipeline else fabrica,
        semanal=False,
    )

    def metadados_e_modo_automatico(ctx: JobContext) -> None:
        metadados(ctx)
        if ctx.item_id is None:
            return
        agendou = aplica_modo_automatico(engine, ctx.item_id, datetime.now(UTC))
        if agendou and settings.fake_pipeline:
            preparar_derivado_de_teste(engine, ctx.item_id)
        # Quadros e capa leem os metadados (título da capa), então vêm depois deles (F4-T06).
        fila.enqueue(ctx.item_id, KIND_QUADROS)

    def na_pasta_de_derivados(criar: Callable[..., Handler]) -> Handler:
        # A pasta é lida a cada job: a troca nas Configurações vale sem reiniciar (RF-22).
        def rodar(ctx: JobContext) -> None:
            pasta = settings_store.pasta_de_derivados(engine, settings.data_dir)
            criar(engine, pasta, ffmpeg=settings.ffmpeg)(ctx)

        return rodar

    transcrever = criar_handler_transcrever(engine, transcritor)
    transcrever = depois_da_transcricao(fila, transcrever)
    cortar = na_pasta_de_derivados(criar_handler_cortar_silencios)
    cortar = depois_do_corte(fila, arquivo_em_uso_e_temporario(cortar))
    reenquadrar = depois_do_reenquadramento(
        fila,
        arquivo_em_uso_e_temporario(na_pasta_de_derivados(criar_handler_reenquadrar)),
    )
    legendar = depois_da_legendagem(
        fila,
        arquivo_em_uso_e_temporario(na_pasta_de_derivados(criar_handler_legendar)),
        REDES_DOS_METADADOS,
    )
    tipos: dict[str, Handler] = {}
    tipos["metadados"] = metadados_e_modo_automatico
    tipos[KIND_ANALISAR_COMENTARIOS] = analise_de_comentarios
    tipos[KIND_BAIXAR_MODELO] = criar_handler_baixar_modelo(models_dir)
    tipos["importar"] = depois_da_importacao(
        engine, fila, criar_handler_importar(engine, ffprobe=settings.ffprobe)
    )
    tipos["transcrever"] = transcrever
    tipos[KIND_CORTAR_SILENCIOS] = cortar
    tipos[KIND_REENQUADRAR] = reenquadrar
    tipos[KIND_LEGENDAR] = legendar
    tipos[KIND_QUADROS] = arquivo_em_uso_e_temporario(
        na_pasta_de_derivados(criar_handler_thumbnails)
    )
    if settings.fake_pipeline:
        # Métricas de teste, sem rede (RF-26): o job de coleta usa o coletor falso.
        tipos[KIND_COLETAR_METRICAS] = criar_handler_coletar_metricas(
            engine, ColetorFalsoDeMetricas(), lambda _conta: "token-de-teste"
        )
    if settings.fake_pipeline:
        # Sem rede: o publicador falso aceita o envio (F2-4-T06b, só no modo de teste).
        tipos[KIND_PUBLICAR] = criar_handler_publicacao(
            engine,
            publicadores or {rede: PublicadorFalso(rede) for rede in REDES_DE_TESTE},
            lambda _conta: "token-de-teste",
        )
    else:
        # Produção: adaptadores reais; o token vem da memória do motor, empurrado pelo main (RN-08).
        # Métricas (RF-26), coleta diária (RF-32) e análise semanal (RF-33) também ligam aqui.
        tipos[KIND_COLETAR_METRICAS] = criar_handler_coletar_metricas(
            engine, YouTubePublisher(), segredos.token_de
        )
        resolvedor_instagram = InstagramPublisher()

        def instagram_revogado() -> None:
            # A mesma conta que a coleta usa; o efeito é o da publicação (FL-01, R16-06).
            with Session(engine) as session:
                conta = session.scalar(
                    select(Account.id).where(
                        Account.network == REDE_INSTAGRAM, Account.state == CONTA_CONECTADA
                    )
                )
            if conta is not None:
                conta_requer_acao(engine, conta)

        ig_user_id = avisando_revogacao(resolvedor_instagram.ig_user_id, instagram_revogado)
        coletor_instagram = ColetorDeComentariosInstagram()
        coletor_instagram.ao_revogar = instagram_revogado
        tipos[KIND_COLETAR_COMENTARIOS] = criar_handler_coletar_comentarios(
            engine,
            ColetorDeComentariosYouTube(),
            segredos.token_de,
            lambda: canal_do_youtube(engine),
            instagram=FonteDoInstagram(
                coletor_instagram,
                segredos.token_de,
                lambda: ig_user_id_conectado(engine, segredos.token_de, ig_user_id),
            ),
        )
        tipos[KIND_ANALISAR_COMENTARIOS_SEMANAL] = criar_handler_analisar_comentarios(
            engine, fabrica, semanal=True
        )
        tipos[KIND_PUBLICAR] = criar_handler_publicacao(
            engine,
            publicadores or _publicadores_reais(),
            segredos.token_de,
            recusa_token=segredos.recusar_token,
        )
    return tipos


def _publicadores_reais() -> dict[str, Publisher]:
    return {
        "youtube": YouTubePublisher(),
        "instagram": InstagramPublisher(),
        "tiktok": TikTokPublisher(),
    }


logger = logging.getLogger(__name__)

INTERVALO_DO_AGENDADOR_S = 1.0
INTERVALO_DA_LIMPEZA_PENDENTE = timedelta(minutes=1)


async def _tique_do_agendador(engine: Engine, fila: JobQueue, rotinas: bool = False) -> None:
    """Enfileira as publicações vencidas a cada segundo (RN-07) e as rotinas devidas (RF-32/33).

    A cada minuto, tenta de novo a limpeza que ficou pendente por arquivo em uso (R18-12).
    """
    proxima_limpeza = datetime.now(UTC)
    while True:
        try:
            agora = datetime.now(UTC)
            await asyncio.to_thread(enfileira_vencidas, engine, fila, agora)
            if rotinas:
                await asyncio.to_thread(enfileira_rotinas, engine, fila, agora)
            if agora >= proxima_limpeza:
                proxima_limpeza = agora + INTERVALO_DA_LIMPEZA_PENDENTE
                await asyncio.to_thread(repetir_limpezas_pendentes, engine)
        except Exception:
            # Uma iteração com erro (ex.: banco travado) não pode matar o tique para sempre.
            logger.exception("scheduler tick failed; retrying in %s s", INTERVALO_DO_AGENDADOR_S)
        await asyncio.sleep(INTERVALO_DO_AGENDADOR_S)


def create_app(
    settings: Settings,
    handlers: Mapping[str, Handler] | None = None,
    publicadores: Mapping[str, Publisher] | None = None,
) -> FastAPI:
    """`handlers` liga o tipo de job à função que o executa; `publicadores`, a rede ao adaptador."""
    engine = create_sqlite_engine(database_path(settings.data_dir))
    fila = JobQueue(engine)
    segredos = SegredosEmMemoria()
    tipos = handlers_do_pipeline(settings, engine, fila, segredos, publicadores)
    tipos.update(handlers or {})

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        # Ordem: primeiro devolve os jobs interrompidos à fila, só depois sobem os workers.
        fila: JobQueue = app.state.queue
        fila.recover_interrupted()
        # A de dados guarda o que foi gerado antes de haver pasta de trabalho.
        apagar_parciais_orfaos(settings.data_dir / settings_store.DERIVADOS_DIRNAME)
        apagar_parciais_orfaos(settings_store.pasta_de_derivados(engine, settings.data_dir))

        def limpeza_adiada(job: ClaimedJob) -> None:
            # R17-02: a limpeza que esperava a edição roda quando o último job dela termina.
            if job.kind in KINDS_DE_EDICAO and job.item_id is not None:
                limpar_apos_edicao(engine, job.item_id)

        pool = WorkerPool(fila, tipos, ao_terminar=limpeza_adiada)
        pool.start()
        if settings.fake_pipeline:
            # Publicação de teste para o e2e do Calendário (F3-3-T03); fora do modo de teste não há.
            semear_regra_de_teste(engine)
            semear_picos_de_teste(engine)
            semear_publicacao_de_teste(engine, datetime.now(UTC))
        if settings.fake_pipeline and settings.fake_thumbnails:
            # Modo de teste do e2e de quadros e capa: liga a etapa no padrão das Configurações.
            settings_store.gravar(engine, {"thumbnails_enabled": "true"})
        # O agendador roda também em produção: sem ele, publicações não chegam à fila (RN-07).
        tique = asyncio.create_task(
            _tique_do_agendador(engine, fila, rotinas=not settings.fake_pipeline)
        )
        try:
            yield
        finally:
            tique.cancel()
            pool.stop()
            engine.dispose()

    # Sem /docs nem OpenAPI público: a documentação só é exposta com o cliente gerado (F2-1-T03).
    app = FastAPI(
        title="YouChannel Engine",
        version=__version__,
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
        lifespan=lifespan,
    )
    app.state.settings = settings
    app.state.engine = engine
    app.state.queue = fila
    app.state.segredos = segredos
    app.state.llm_post = post_urllib
    # Google Agenda (RF-31): sem rede no modo de teste; real fora dele.
    app.state.criar_agenda = criar_agenda_falsa if settings.fake_pipeline else criar_agenda_real
    if settings.fake_pipeline:
        agenda_falsa = AgendaFalsaDoGoogle()
        app.state.cliente_da_agenda = lambda _token, _calendario: agenda_falsa
    else:
        app.state.cliente_da_agenda = lambda token, calendario: ClienteDaAgenda(
            http_json, token, calendario
        )
    install_problem_handlers(app)
    app.include_router(api_router)
    return app


# Variável que o main do Electron define para o motor encerrar ao perder o pipe de stdin.
EXIT_ON_STDIN_EOF_ENV = "YOUCHANNEL_EXIT_ON_STDIN_EOF"
TASKKILL_TIMEOUT_S = 10.0


def _executa_comando(comando: list[str], timeout: float) -> None:
    subprocess.run(comando, check=False, timeout=timeout, capture_output=True)


def encerrar_arvore_de_processos(
    pid: int,
    plataforma: str = sys.platform,
    executa: Callable[[list[str], float], None] = _executa_comando,
) -> None:
    """No Windows, mata o processo e seus filhos (FFmpeg em andamento) com `taskkill /T`.

    Sem isso, o FFmpeg lançado por um worker sobrevive ao motor como processo órfão (FC1-T22).
    """
    if plataforma != "win32":
        return
    try:
        executa(["taskkill", "/PID", str(pid), "/T", "/F"], TASKKILL_TIMEOUT_S)
    except (OSError, subprocess.SubprocessError):
        pass


def vigiar_stdin(entrada: IO[str], ao_fechar: Callable[[], None]) -> threading.Thread:
    """Chama `ao_fechar` quando o stdin chega ao fim: é o pedido de saída gracioso do main."""

    def laco() -> None:
        try:
            while entrada.readline():
                pass
        except (OSError, ValueError):
            pass
        ao_fechar()

    thread = threading.Thread(target=laco, name="stdin-watch", daemon=True)
    thread.start()
    return thread


def run() -> None:
    try:
        settings = Settings.from_env()
    except ConfigError as exc:
        raise SystemExit(f"youchannel-engine: {exc}") from exc
    configure_logging(settings.data_dir / "logs", [settings.session_token])
    try:
        migrate_database(settings.data_dir)
    except MigrationError as exc:
        raise SystemExit(f"youchannel-engine: {exc}") from exc
    config = uvicorn.Config(
        create_app(settings), host=HOST, port=settings.port, log_level="warning"
    )
    server = uvicorn.Server(config)
    if os.environ.get(EXIT_ON_STDIN_EOF_ENV) == "1":

        def pede_saida() -> None:
            server.should_exit = True

        vigiar_stdin(sys.stdin, pede_saida)
    try:
        server.run()
    finally:
        # Depois do encerramento gracioso (workers parados), nenhum FFmpeg filho fica para trás.
        encerrar_arvore_de_processos(os.getpid())
