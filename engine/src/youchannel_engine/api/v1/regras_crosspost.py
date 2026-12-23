"""Rotas da regra de cross-posting (RF-12, RN-10): ler e gravar a regra vigente.

Há uma só regra, a mesma que `regra_ativa` usa no agendamento. Nada aqui publica: a mudança
vale para os agendamentos feitos depois dela.
"""

from __future__ import annotations

from fastapi import APIRouter, HTTPException
from sqlalchemy import delete

from youchannel_engine.api.v1.deps import SessionDep
from youchannel_engine.api.v1.schemas import RegraCrosspost
from youchannel_engine.db.models import CrosspostRule
from youchannel_engine.pipeline.automatico import regra_ativa
from youchannel_engine.scheduler.crosspost import Regra

router = APIRouter(prefix="/regras-cross-posting", tags=["regras-de-cross-posting"])

NOME_DA_REGRA = "usuario"


@router.get("", response_model=RegraCrosspost)
def ler(session: SessionDep) -> RegraCrosspost:
    regra = regra_ativa(session)
    return RegraCrosspost(networks=list(regra.redes), interval_minutes=regra.intervalo_minutos)


@router.put("", response_model=RegraCrosspost)
def gravar(corpo: RegraCrosspost, session: SessionDep) -> RegraCrosspost:
    try:
        Regra(
            nome=NOME_DA_REGRA,
            redes=tuple(corpo.networks),
            intervalo_minutos=corpo.interval_minutes,
        )
    except ValueError as erro:
        raise HTTPException(status_code=422, detail=str(erro)) from erro
    session.execute(delete(CrosspostRule))
    session.add(
        CrosspostRule(
            name=NOME_DA_REGRA,
            networks=corpo.networks,
            interval_minutes=corpo.interval_minutes,
        )
    )
    session.commit()
    return corpo
