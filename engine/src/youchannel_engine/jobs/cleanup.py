"""Limpeza após a confirmação de publicação em todas as redes agendadas (RF-21, RN-05).

Regras:
- Só age quando toda publicação não cancelada do item está `publicado`.
- Apaga os derivados do item (linhas em `derivatives` e os arquivos delas).
- O vídeo bruto fica no lugar, a menos que a opção "mandar o bruto para a Lixeira" esteja
  ligada; nesse caso vai à Lixeira do Windows, nunca é apagado em definitivo (RN-05).
- Ao terminar, o item fica `concluido`.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from send2trash import send2trash
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from youchannel_engine.db.models import Derivative, Item, Publication, Setting

ITEM_CONCLUIDO = "concluido"
PUBLICACAO_CANCELADA = "cancelado"
PUBLICACAO_PUBLICADA = "publicado"

SETTING_CLEANUP_ENABLED = "cleanup_enabled"
SETTING_RAW_TO_TRASH = "cleanup_raw_to_trash"

Lixeira = Callable[[Path], None]


def enviar_para_lixeira(caminho: Path) -> None:
    """Envia o arquivo à Lixeira do Windows (ou à lixeira do sistema em outros sistemas)."""
    send2trash(str(caminho))


def _ligado(session: Session, chave: str, padrao: bool) -> bool:
    linha = session.get(Setting, chave)
    if linha is None:
        return padrao
    return linha.value == "1"


def limpar_se_concluido(
    engine: Engine,
    item_id: int,
    lixeira: Lixeira = enviar_para_lixeira,
    *,
    manter_estado: bool = False,
) -> bool:
    """Roda a limpeza do item se todas as redes agendadas confirmaram. Devolve se limpou.

    Com `manter_estado`, o estado do item não vira `concluido` (item descartado, FC3-T02).
    """
    with Session(engine) as session:
        if not _ligado(session, SETTING_CLEANUP_ENABLED, padrao=True):
            return False
        item = session.get(Item, item_id)
        if item is None:
            return False
        publicacoes = session.scalars(
            select(Publication).where(Publication.item_id == item_id)
        ).all()
        ativas = [p for p in publicacoes if p.state != PUBLICACAO_CANCELADA]
        if not ativas or any(p.state != PUBLICACAO_PUBLICADA for p in ativas):
            return False

        derivados = session.scalars(select(Derivative).where(Derivative.item_id == item_id)).all()
        for derivado in derivados:
            # RN-05: o bruto nunca é apagado como derivado. No modo de teste o derivado é o bruto.
            if Path(derivado.path) == Path(item.source_path):
                continue
            Path(derivado.path).unlink(missing_ok=True)
            session.delete(derivado)

        if _ligado(session, SETTING_RAW_TO_TRASH, padrao=False):
            lixeira(Path(item.source_path))

        if not manter_estado:
            item.state = ITEM_CONCLUIDO
        session.commit()
        return True
