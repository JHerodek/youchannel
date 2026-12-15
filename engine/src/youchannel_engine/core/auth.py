"""Autenticação das rotas da API com o token de sessão (RNF-06)."""

from __future__ import annotations

import secrets

from fastapi import HTTPException, Request

from youchannel_engine.core.config import Settings


def require_session_token(request: Request) -> None:
    settings: Settings = request.app.state.settings
    scheme, _, token = request.headers.get("authorization", "").partition(" ")
    valid = scheme.lower() == "bearer" and secrets.compare_digest(
        token.encode("utf-8"), settings.session_token.encode("utf-8")
    )
    if not valid:
        raise HTTPException(
            status_code=401,
            detail="Missing or invalid session token",
            headers={"WWW-Authenticate": "Bearer"},
        )
