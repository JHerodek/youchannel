"""Rotas de Configurações (RF-22): ler e gravar, chave do LLM (só em memória) e download do modelo.

Nenhuma rota aqui chama a rede, exceto o teste da chave, que faz uma única chamada de teste
ao provedor escolhido. Download de modelo vira job da fila.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException, Request, Response, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import Engine

from youchannel_engine import settings_store
from youchannel_engine.api.v1.deps import QueueDep
from youchannel_engine.pipeline.metadata.factory import (
    PROVEDORES,
    configuracao_llm,
    criar_cliente,
)
from youchannel_engine.pipeline.transcribe.modelo import KIND_BAIXAR_MODELO

router = APIRouter(prefix="/settings", tags=["configuracoes"])


class ConfiguracoesIn(BaseModel):
    # Campo fora da lista é recusado: só o que o fluxo usa é gravado (decisão de F2-4-T04).
    model_config = ConfigDict(extra="forbid")

    work_folder: str | None = None
    llm_provider: str | None = None
    llm_model: str | None = None
    transcription_model: str | None = None
    transcription_language: str | None = None
    metadata_language: str | None = None
    timezone: str | None = None
    review_mode: str | None = None
    start_with_windows: bool | None = None
    silence_cut_enabled: bool | None = None
    # Texto ou número: a faixa é validada no settings_store, que aceita vírgula decimal (RF-18).
    silence_threshold_db: float | str | None = None
    silence_min_duration_s: float | str | None = None
    reframe_enabled: bool | None = None
    captions_enabled: bool | None = None
    thumbnails_enabled: bool | None = None
    cleanup_enabled: bool | None = None
    cleanup_raw_to_trash: bool | None = None
    youtube_visibility: str | None = None
    oauth_google_client_id: str | None = None
    oauth_meta_app_id: str | None = None
    oauth_tiktok_client_key: str | None = None
    oauth_callback_url: str | None = None


class ConfiguracoesOut(BaseModel):
    values: dict[str, str]


class ChaveLLMIn(BaseModel):
    api_key: str = Field(min_length=1, max_length=512)


class DefinirChaveLLMIn(ChaveLLMIn):
    # Sem provedor, a chave é a do provedor escolhido nas Configurações.
    provider: str | None = None


class TesteLLMIn(ChaveLLMIn):
    provider: str
    model: str | None = None


class BaixarModeloIn(BaseModel):
    model: str
    consent: bool


class JobAceitoOut(BaseModel):
    job_id: int


def _saida(engine: Engine) -> ConfiguracoesOut:
    return ConfiguracoesOut(values=settings_store.ler(engine))


@router.get("", response_model=ConfiguracoesOut)
def ler(request: Request) -> ConfiguracoesOut:
    return _saida(request.app.state.engine)


@router.put("", response_model=ConfiguracoesOut)
def gravar(corpo: ConfiguracoesIn, request: Request) -> ConfiguracoesOut:
    mudancas: dict[str, str] = {}
    for chave, valor in corpo.model_dump(exclude_none=True).items():
        mudancas[chave] = ("true" if valor else "false") if isinstance(valor, bool) else str(valor)
    try:
        settings_store.gravar(request.app.state.engine, mudancas)
    except ValueError as erro:
        raise HTTPException(status_code=422, detail=str(erro)) from erro
    return _saida(request.app.state.engine)


@router.put("/llm-key", status_code=status.HTTP_204_NO_CONTENT)
def definir_chave_llm(corpo: DefinirChaveLLMIn, request: Request) -> Response:
    provedor = corpo.provider or configuracao_llm(request.app.state.engine)[0]
    if provedor not in PROVEDORES:
        raise HTTPException(status_code=422, detail="provedor de LLM desconhecido")
    request.app.state.segredos.definir_llm(corpo.api_key, provedor)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/llm-key/teste")
def testar_chave_llm(corpo: TesteLLMIn, request: Request) -> dict[str, Any]:
    """Uma chamada de teste ao provedor. A chave não é gravada, nem em memória, aqui."""
    try:
        cliente = criar_cliente(
            corpo.provider, corpo.api_key, corpo.model, post=request.app.state.llm_post
        )
        # A OpenAI só aceita `response_format` json_object se uma mensagem citar "json".
        cliente.complete("Responda apenas com a palavra ok, em JSON.", "teste de conexão")
    except ValueError as erro:
        raise HTTPException(status_code=422, detail=str(erro)) from erro
    except Exception as erro:
        # Mensagem genérica: detalhes do provedor podem trazer trechos da chave.
        raise HTTPException(
            status_code=422,
            detail="A chave não foi aceita pelo provedor ou ele não respondeu.",
        ) from erro
    return {"ok": True}


@router.post(
    "/transcription-model/download",
    status_code=status.HTTP_202_ACCEPTED,
    response_model=JobAceitoOut,
)
def baixar_modelo(corpo: BaixarModeloIn, queue: QueueDep) -> JobAceitoOut:
    if not corpo.consent:
        raise HTTPException(status_code=422, detail="o download precisa do seu consentimento")
    if corpo.model not in settings_store.TRANSCRIPTION_MODELS:
        raise HTTPException(status_code=422, detail="modelo de transcrição desconhecido")
    job_id = queue.enqueue(None, KIND_BAIXAR_MODELO, {"model": corpo.model})
    return JobAceitoOut(job_id=job_id)
