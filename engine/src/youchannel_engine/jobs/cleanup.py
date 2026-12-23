"""Limpeza após a confirmação de publicação em todas as redes agendadas (RF-21, RN-05).

Regras:
- Só age quando toda publicação não cancelada do item está `publicado`. Item descartado não
  espera publicação: os derivados saem ao descartar e o bruto fica (R18-04).
- Com a cadeia de edição do item pendente, espera: roda quando ela terminar (R17-02). Quadros e
  capa só seguram a limpeza enquanto em execução: na fila, saem sem gerar nada depois dela.
- O bruto não vai à Lixeira enquanto outro item não encerrado usar o mesmo arquivo (R17-02).
- Apaga os derivados do item (linhas em `derivatives` e os arquivos delas).
- O vídeo bruto fica no lugar, a menos que a opção "mandar o bruto para a Lixeira" esteja
  ligada; nesse caso vai à Lixeira do Windows, nunca é apagado em definitivo (RN-05).
- Ao terminar, o item fica `concluido`.
- Derivado que não pôde ser apagado (arquivo aberto ou pasta indisponível) mantém a linha e é
  tentado de novo por `repetir_limpezas_pendentes` (R18-12).
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from pathlib import Path

from send2trash import send2trash
from sqlalchemy import Engine, or_, select
from sqlalchemy.orm import Session

from youchannel_engine.db.models import Derivative, Item, Job, Publication, Setting
from youchannel_engine.jobs.chain import (
    KIND_CORTAR_SILENCIOS,
    KIND_LEGENDAR,
    KIND_QUADROS,
    KIND_REENQUADRAR,
)
from youchannel_engine.jobs.queue import JobState
from youchannel_engine.pipeline.edit.etapas import e_video_bruto

_log = logging.getLogger(__name__)

ITEM_CONCLUIDO = "concluido"
ITEM_DESCARTADO = "descartado"
# Item encerrado: nada mais é gerado nem refeito para ele.
ITEM_ENCERRADOS = (ITEM_CONCLUIDO, ITEM_DESCARTADO)
# Jobs que leem o bruto ou gravam derivados do item.
_KINDS_DA_CADEIA = (KIND_CORTAR_SILENCIOS, KIND_REENQUADRAR, KIND_LEGENDAR)
KINDS_DE_EDICAO = (*_KINDS_DA_CADEIA, KIND_QUADROS)
_EDICAO_PENDENTE = (
    JobState.NA_FILA,
    JobState.EM_EXECUCAO,
    JobState.AGUARDANDO_QUOTA,
    JobState.PAUSADO,
)
ITEM_EM_REVISAO = "transcrito"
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


def item_encerrado(engine: Engine, item_id: int) -> bool:
    with Session(engine) as session:
        item = session.get(Item, item_id)
        return item is not None and item.state in ITEM_ENCERRADOS


def _edicao_pendente(session: Session, item_id: int) -> bool:
    cadeia = Job.kind.in_(_KINDS_DA_CADEIA) & Job.state.in_(_EDICAO_PENDENTE)
    quadros = (Job.kind == KIND_QUADROS) & (Job.state == JobState.EM_EXECUCAO)
    consulta = select(Job.id).where(Job.item_id == item_id, or_(cadeia, quadros))
    return session.scalars(consulta).first() is not None


def _bruto_em_uso(session: Session, item: Item) -> bool:
    """Outro item não encerrado usa o mesmo arquivo (reimportação)."""
    outros = session.scalars(
        select(Item.source_path).where(Item.id != item.id, Item.state.not_in(ITEM_ENCERRADOS))
    )
    # Comparação por `Path`: no Windows ignora maiúsculas e o tipo de barra.
    return any(Path(caminho) == Path(item.source_path) for caminho in outros)


def _apaga_derivados(session: Session, item: Item) -> None:
    """Apaga arquivos e linhas dos derivados do item; a linha do que falhar fica."""
    derivados = session.scalars(select(Derivative).where(Derivative.item_id == item.id)).all()
    for derivado in derivados:
        # RN-05: o bruto nunca é apagado como derivado. No modo de teste o derivado é o bruto.
        if Path(derivado.path) == Path(item.source_path):
            continue
        # O bruto de outro item (derivado antigo importado) fica; só a linha sai.
        if e_video_bruto(session, Path(derivado.path)):
            session.delete(derivado)
            continue
        # Cada arquivo por conta própria: o que falhar (arquivo aberto, pasta de rede) fica
        # registrado e com a linha no lugar; o que já saiu não volta atrás.
        try:
            # Sem a pasta (disco ou rede offline), a ausência não prova que o arquivo saiu.
            if not Path(derivado.path).parent.is_dir():
                _log.warning(
                    "cleanup: folder unavailable, keeping %s (item %s)", derivado.path, item.id
                )
                continue
            Path(derivado.path).unlink(missing_ok=True)
        except OSError:
            _log.exception("cleanup: could not remove %s (item %s)", derivado.path, item.id)
            continue
        session.delete(derivado)


def repetir_limpezas_pendentes(engine: Engine) -> None:
    """Tenta de novo os derivados que a limpeza não conseguiu apagar (R18-12).

    A pendência é a própria linha de derivado num item já encerrado. Só os derivados: o bruto e
    o estado do item não são tocados.
    """
    with Session(engine) as session:
        if not _ligado(session, SETTING_CLEANUP_ENABLED, padrao=True):
            return
        pendentes = session.scalars(
            select(Item)
            .join(Derivative, Derivative.item_id == Item.id)
            .where(Item.state.in_(ITEM_ENCERRADOS), Derivative.path != Item.source_path)
            .distinct()
        ).all()
        for item in pendentes:
            if _edicao_pendente(session, item.id):
                continue
            _apaga_derivados(session, item)
            session.commit()


def limpar_apos_edicao(engine: Engine, item_id: int) -> None:
    """Roda a limpeza que ficou adiada enquanto havia job de edição do item (R17-02)."""
    with Session(engine) as session:
        item = session.get(Item, item_id)
        if item is None or item.state == ITEM_CONCLUIDO:
            return
        descartado = item.state == ITEM_DESCARTADO
    limpar_se_concluido(engine, item_id, manter_estado=descartado)


def limpar_se_concluido(
    engine: Engine,
    item_id: int,
    lixeira: Lixeira = enviar_para_lixeira,
    *,
    manter_estado: bool = False,
) -> bool:
    """Roda a limpeza do item se ele foi descartado ou se todas as redes agendadas confirmaram.

    Devolve se limpou. Com `manter_estado`, o estado do item não vira `concluido`
    (item descartado, FC3-T02).
    """
    with Session(engine) as session:
        if not _ligado(session, SETTING_CLEANUP_ENABLED, padrao=True):
            return False
        item = session.get(Item, item_id)
        if item is None or _edicao_pendente(session, item_id):
            return False
        # Item que voltou à Revisão (R12-30) não conclui antes da nova aprovação.
        if not manter_estado and item.state == ITEM_EM_REVISAO:
            return False
        publicacoes = session.scalars(
            select(Publication).where(Publication.item_id == item_id)
        ).all()
        ativas = [p for p in publicacoes if p.state != PUBLICACAO_CANCELADA]
        publicado = bool(ativas) and all(p.state == PUBLICACAO_PUBLICADA for p in ativas)
        if not publicado and item.state != ITEM_DESCARTADO:
            return False

        if not manter_estado:
            # Enquanto faltar rede da regra (com metadados e conta, que nunca teve publicação
            # do item), ele fica aberto: "Agendar nas redes que faltam" precisa dos derivados.
            # Rede cancelada pelo usuário não segura a limpeza.
            from youchannel_engine.pipeline.automatico import redes_a_agendar

            if redes_a_agendar(session, item_id, cancelada_ocupa=True):
                return False

        _apaga_derivados(session, item)

        # O bruto só vai à Lixeira depois de publicado; o descarte sozinho o mantém (R18-04).
        if (
            publicado
            and _ligado(session, SETTING_RAW_TO_TRASH, padrao=False)
            and not _bruto_em_uso(session, item)
        ):
            try:
                lixeira(Path(item.source_path))
            except Exception:
                _log.exception("cleanup: could not trash %s (item %s)", item.source_path, item_id)

        if not manter_estado:
            item.state = ITEM_CONCLUIDO
        session.commit()
        return True
