"""Roteador da API v1. Todas as rotas exigem o token de sessão (RNF-06)."""

from __future__ import annotations

from fastapi import APIRouter, Depends

from youchannel_engine.api.v1 import (
    accounts,
    appointments,
    calendario,
    comentarios,
    etapas,
    health,
    jobs,
    metricas,
    miniaturas,
    peaks,
    publicacoes,
    regras_crosspost,
    revisao,
    settings,
    sugestoes_pico,
    videos,
)
from youchannel_engine.core.auth import require_session_token

api_router = APIRouter(prefix="/api/v1", dependencies=[Depends(require_session_token)])
api_router.include_router(health.router)
api_router.include_router(videos.router)
api_router.include_router(revisao.router)
api_router.include_router(etapas.router)
api_router.include_router(miniaturas.router)
api_router.include_router(jobs.router)
api_router.include_router(settings.router)
api_router.include_router(accounts.router)
api_router.include_router(peaks.router)
api_router.include_router(metricas.router)
api_router.include_router(sugestoes_pico.router)
api_router.include_router(appointments.router)
api_router.include_router(calendario.router)
api_router.include_router(publicacoes.router)
api_router.include_router(regras_crosspost.router)
api_router.include_router(comentarios.router)
