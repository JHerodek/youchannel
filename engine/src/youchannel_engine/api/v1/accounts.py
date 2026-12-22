"""Rotas de contas conectadas (RF-07).

O token OAuth fica no cofre do main; aqui fica só a conta (RN-08).
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Literal

from fastapi import APIRouter, HTTPException, Request, Response, status
from pydantic import BaseModel, Field
from sqlalchemy import select

from youchannel_engine.api.v1.deps import SessionDep
from youchannel_engine.db.models import Account
from youchannel_engine.scheduler.dispatch import marca_requer_acao_da_conta

router = APIRouter(prefix="/accounts", tags=["contas"])


class ContaIn(BaseModel):
    # Redes com conta aceita; o adaptador de publicação de cada uma vem em sua fase.
    network: Literal["youtube", "instagram", "tiktok"]
    display_name: str = Field(min_length=1, max_length=255)
    external_id: str = Field(min_length=1, max_length=255)


class TokenIn(BaseModel):
    access_token: str = Field(min_length=1)
    expira_em: datetime
    renovado: bool = False  # o main forçou a renovação antes de enviar (R17-03)


class ContaOut(BaseModel):
    id: int
    network: str
    display_name: str
    external_id: str
    state: str
    # A rede recusou o token (401): o main deve forçar a renovação (R17-03).
    renovar_acesso: bool = False


class ListaContas(BaseModel):
    items: list[ContaOut]


def _saida(conta: Account, renovar_acesso: bool = False) -> ContaOut:
    return ContaOut(
        id=conta.id,
        network=conta.network,
        display_name=conta.display_name,
        external_id=conta.external_id,
        state=conta.state,
        renovar_acesso=renovar_acesso,
    )


@router.get("", response_model=ListaContas)
def listar(session: SessionDep, request: Request) -> ListaContas:
    contas = session.scalars(select(Account).order_by(Account.id)).all()
    segredos = request.app.state.segredos
    return ListaContas(items=[_saida(c, segredos.token_recusado(c.id)) for c in contas])


@router.post("", status_code=status.HTTP_201_CREATED, response_model=ContaOut)
def conectar(corpo: ContaIn, session: SessionDep) -> ContaOut:
    """Cria a conta ou reconecta a que já existe (mesma rede e mesmo ID externo)."""
    conta = session.scalars(
        select(Account).where(
            Account.network == corpo.network, Account.external_id == corpo.external_id
        )
    ).first()
    if conta is None:
        conta = Account(
            network=corpo.network,
            display_name=corpo.display_name,
            external_id=corpo.external_id,
            state="conectada",
            created_at=datetime.now(UTC),
        )
        session.add(conta)
    else:
        conta.display_name = corpo.display_name
        conta.state = "conectada"
    session.commit()
    return _saida(conta)


@router.put("/{conta_id}/token", status_code=status.HTTP_204_NO_CONTENT)
def definir_token(conta_id: int, corpo: TokenIn, session: SessionDep, request: Request) -> Response:
    """O main empurra o access token da conta; fica só na memória do motor, por conta (RN-08)."""
    conta = session.get(Account, conta_id)
    if conta is None:
        raise HTTPException(status_code=404, detail="Account not found")
    request.app.state.segredos.definir_token(
        conta.id, corpo.access_token, corpo.expira_em, corpo.renovado
    )
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.delete("/{conta_id}", status_code=status.HTTP_204_NO_CONTENT)
def desconectar(conta_id: int, session: SessionDep, request: Request) -> Response:
    conta = session.get(Account, conta_id)
    if conta is None:
        raise HTTPException(status_code=404, detail="Account not found")
    # Mantém a linha: publicações antigas continuam apontando para a conta.
    conta.state = "desconectada"
    # D4-1: o token some da memória e as publicações pendentes pedem ação do usuário.
    request.app.state.segredos.descartar_token(conta.id)
    marca_requer_acao_da_conta(session, conta.id)
    session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/{conta_id}/requires-action", status_code=status.HTTP_204_NO_CONTENT)
def requer_acao(conta_id: int, session: SessionDep, request: Request) -> Response:
    """O main avisa que a renovação do token falhou de vez (revogado ou expirado, R5-B5).

    A conta fica `requer_acao` (sem desconectar nem revogar), o token some da memória e as
    publicações pendentes pedem ação do usuário, como na desconexão (D4-1).
    """
    conta = session.get(Account, conta_id)
    if conta is None:
        raise HTTPException(status_code=404, detail="Account not found")
    if conta.state == "conectada":
        conta.state = "requer_acao"
    request.app.state.segredos.descartar_token(conta.id)
    marca_requer_acao_da_conta(session, conta.id)
    session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
