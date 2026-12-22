"""Ciclo de sincronização com a agenda "YouChannel" (RF-31, RN-19, F6-1-T06).

Ordem: primeiro lê o que mudou no Google (incremental, com syncToken), depois envia o que
mudou no app. Regras de RN-19:

- só eventos com a propriedade `youchannel_id` da agenda "YouChannel" são lidos; evento novo
  criado no Google vira compromisso;
- conflito: prevalece a edição mais recente (instante remoto contra `updated_at` local);
- compromisso apagado num lado é apagado no outro;
- publicação: mudar o horário no Google reagenda se ela ainda não foi enviada; se já foi
  enviada ou está em envio, o horário volta e a pessoa é avisada;
- apagar o evento de publicação no Google não cancela a publicação: o evento é recriado e
  entra uma pergunta "Cancelar a publicação?".

`CalendarLink.synced_at` nulo quer dizer "pendente de envio".
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from datetime import UTC, datetime, time, timedelta
from hashlib import sha256
from pathlib import Path
from typing import Any, Protocol, TypeGuard, cast
from zoneinfo import ZoneInfo

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from youchannel_engine import settings_store
from youchannel_engine.db.models import Appointment, CalendarLink, Item, Publication, Setting
from youchannel_engine.publishers.google_calendar import ErroDaAgenda, ErroHttpDaAgenda
from youchannel_engine.review import HORARIO_JA_PASSOU
from youchannel_engine.scheduler.calendar_sync.api import SyncTokenExpirada
from youchannel_engine.scheduler.dispatch import (
    JobEmExecucaoError,
    cancela_jobs_pendentes,
    valores_da_sessao_ao_reagendar,
)

_log = logging.getLogger(__name__)

CHAVE_SYNC_TOKEN = "google_calendar_sync_token"
CHAVE_DA_SINCRONIZACAO = "google_calendar_sync"
# Eventos de publicação cuja exclusão remota já virou pergunta (R12-34).
CHAVE_EVENTOS_APAGADOS = "google_calendar_deleted_events"
# Mesma regra da rota de reagendar (api/v1/publicacoes.py): `falhou` também pode ser reagendada.
ESTADOS_REAGENDAVEIS = frozenset(
    {"agendado", "atrasado", "aguardando_quota", "falhou", "requer_acao"}
)
ESTADOS_JA_ENVIADOS = frozenset({"publicando", "publicado"})
FUSO_PADRAO = settings_store.DEFAULTS["timezone"]
ESTADO_AGENDADO = "agendado"
ESTADO_CANCELADO_COMPROMISSO = "cancelado"
ESTADO_CANCELADO_PUBLICACAO = "cancelado"
# Cada evento apagado no Google deixa o ID ocupado; a recriação usa a versão seguinte (R12-22).
MAX_VERSOES_DO_EVENTO = 1000
# Eventos recorrentes do Google já vistos (ID -> título): só a primeira ocorrência entra (R18-06).
CHAVE_RECORRENTES = "google_calendar_recurring"


class ClienteRemoto(Protocol):
    def listar(self, sync_token: str | None) -> tuple[list[dict[str, Any]], str]: ...

    def inserir(self, corpo: dict[str, Any]) -> dict[str, Any]: ...

    def obter(self, evento_id: str) -> dict[str, Any]: ...

    def atualizar(self, evento_id: str, corpo: dict[str, Any]) -> dict[str, Any]: ...

    def apagar(self, evento_id: str) -> None: ...


@dataclass
class Resultado:
    enviados: int = 0
    recebidos: int = 0
    perguntas: list[str] = field(default_factory=list)
    avisos: list[str] = field(default_factory=list)
    agenda_ausente: bool = False
    # Erro que interrompeu o envio de um ciclo que tinha o que avisar (R12-27).
    falha: str | None = None


class EventoSemIntervalo(ErroDaAgenda):
    """Evento remoto com início ausente ou fim não posterior ao início."""


MODO_TUDO = "tudo"
ESCOPOS_DO_MODO = {
    "tudo": frozenset({"compromisso", "publicacao"}),
    "compromissos": frozenset({"compromisso"}),
    "publicacoes": frozenset({"publicacao"}),
}


def sincronizar(
    session: Session,
    remoto: ClienteRemoto,
    agora: datetime,
    modo: str = MODO_TUDO,
) -> Resultado:
    """Roda um ciclo completo. Falha na leitura propaga `ErroDaAgenda` sem gravar o syncToken.

    Falha no envio vem depois do syncToken gravado, que não traz as mudanças de novo: havendo
    pergunta ou aviso, ela vai em `falha` junto deles; sem nenhum, propaga (R12-27).

    `modo` vem da escolha do usuário (RF-31): só os tipos do modo são lidos e enviados.
    """
    escopo = ESCOPOS_DO_MODO[modo]
    resultado = Resultado()
    try:
        mudancas, novo_token = _listar(session, remoto)
    except ErroHttpDaAgenda as erro:
        if erro.status == 404:
            # A agenda sumiu do Google: a pergunta de recriar fica com o usuário (F6-1-T06).
            resultado.agenda_ausente = True
            return resultado
        raise
    # Sem transação aberta durante a rede: a leitura acima não segura lock do SQLite (FC1-T19).
    session.commit()
    _resgatar_vinculos(session, mudancas, escopo)
    marcar: set[int] = set()
    _registrar_recorrentes(session, mudancas, escopo, resultado)
    for evento in mudancas:
        _aplicar_remoto(session, evento, agora, resultado, escopo, marcar)
    # Modo trocado durante o ciclo: sem gravar o token, o próximo ciclo lista tudo (R10-3).
    escolha = session.get(Setting, CHAVE_DA_SINCRONIZACAO)
    if escolha is None or escolha.value == modo:
        _gravar_token(session, novo_token)
    # A escrita local do que veio do Google é uma transação só, sem nenhuma chamada de rede.
    session.commit()
    try:
        _enviar_locais(session, remoto, agora, resultado, escopo, marcar)
    except ErroDaAgenda as erro:
        if not (resultado.perguntas or resultado.avisos):
            raise
        _log.warning("calendar send failed after remote changes were applied: %s", erro)
        resultado.falha = str(erro)
    return resultado


def _listar(session: Session, remoto: ClienteRemoto) -> tuple[list[dict[str, Any]], str]:
    registro = session.get(Setting, CHAVE_SYNC_TOKEN)
    token = registro.value if registro is not None else None
    try:
        return remoto.listar(token)
    except SyncTokenExpirada:
        return remoto.listar(None)


def _gravar_token(session: Session, token: str) -> None:
    registro = session.get(Setting, CHAVE_SYNC_TOKEN)
    if registro is None:
        session.add(Setting(key=CHAVE_SYNC_TOKEN, value=token))
    else:
        registro.value = token


# --- Leitura do Google ---------------------------------------------------------------------


def _aplicar_remoto(
    session: Session,
    evento: dict[str, Any],
    agora: datetime,
    resultado: Resultado,
    escopo: frozenset[str],
    marcar: set[int],
) -> None:
    chave = _chave_do_app(evento) or _chave_do_vinculo(session, evento)
    if chave is None:
        if evento.get("recurringEventId"):
            return  # ocorrência seguinte de um evento recorrente: não entra (R18-06)
        if "compromisso" in escopo and evento.get("status") != "cancelled":
            try:
                _criar_compromisso_do_remoto(session, evento, agora, resultado, marcar)
            except EventoSemIntervalo:
                _avisar_evento_invalido(evento, resultado)
        return
    tipo, ident = chave
    if tipo not in escopo:
        return
    try:
        if tipo == "compromisso":
            _remoto_do_compromisso(session, evento, ident, agora, resultado)
        elif tipo == "publicacao":
            _remoto_da_publicacao(session, evento, ident, agora, resultado)
    except EventoSemIntervalo:
        _avisar_evento_invalido(evento, resultado)


def eventos_recorrentes(session: Session) -> dict[str, str]:
    registro = session.get(Setting, CHAVE_RECORRENTES)
    return cast("dict[str, str]", json.loads(registro.value)) if registro is not None else {}


def _registrar_recorrentes(
    session: Session,
    mudancas: list[dict[str, Any]],
    escopo: frozenset[str],
    resultado: Resultado,
) -> None:
    """Guarda os eventos recorrentes para o aviso da tela e avisa uma vez cada um (R18-06).

    A listagem não pede `singleEvents`: o evento principal traz `recurrence` e representa a
    primeira ocorrência. Apagado ou sem a repetição, ele sai da lista.
    """
    recorrentes = eventos_recorrentes(session)
    antes = dict(recorrentes)
    for evento in mudancas:
        evento_id = str(evento.get("id"))
        if evento.get("status") == "cancelled" or not evento.get("recurrence"):
            recorrentes.pop(evento_id, None)
            continue
        chave = _chave_do_app(evento) or _chave_do_vinculo(session, evento)
        if (chave[0] if chave else "compromisso") not in escopo:
            continue
        titulo = str(evento.get("summary") or "(sem título)")[:200]
        if evento_id not in recorrentes:
            resultado.avisos.append(
                f'O evento "{titulo}" do Google é recorrente: só a primeira ocorrência entra '
                "no app; as seguintes não."
            )
        recorrentes[evento_id] = titulo
    if recorrentes == antes:
        return
    registro = session.get(Setting, CHAVE_RECORRENTES)
    if registro is None:
        session.add(Setting(key=CHAVE_RECORRENTES, value=json.dumps(recorrentes)))
    else:
        registro.value = json.dumps(recorrentes)


def _avisar_evento_invalido(evento: dict[str, Any], resultado: Resultado) -> None:
    """Evento sem intervalo válido não trava o ciclo: é ignorado e a pessoa é avisada (R5-B4)."""
    titulo = str(evento.get("summary") or "(sem título)")
    resultado.avisos.append(
        f'O evento "{titulo}" do Google foi ignorado: ele não tem um intervalo válido.'
    )


def _chave_do_app(evento: dict[str, Any]) -> tuple[str, int] | None:
    propriedades = (evento.get("extendedProperties") or {}).get("private") or {}
    bruto = propriedades.get("youchannel_id")
    if not isinstance(bruto, str):
        return None
    tipo, _, ident = bruto.partition(":")
    if tipo not in {"compromisso", "publicacao"} or not ident.isdigit():
        return None
    return tipo, int(ident)


def _chave_do_vinculo(session: Session, evento: dict[str, Any]) -> tuple[str, int] | None:
    """Evento sem o ID do app, mas já vinculado: a marcação falhou num ciclo anterior (FC1-T23).

    Sem isso, uma listagem completa devolveria o evento como novo e o ciclo criaria um
    segundo compromisso (e quebraria na unicidade de `google_event_id`).
    """
    link = session.scalar(
        select(CalendarLink).where(CalendarLink.google_event_id == str(evento.get("id")))
    )
    if link is None:
        return None
    if link.appointment_id is not None:
        return "compromisso", link.appointment_id
    if link.publication_id is not None:
        return "publicacao", link.publication_id
    return None


def _e_o_evento_vinculado(
    link: CalendarLink | None, evento: dict[str, Any]
) -> TypeGuard[CalendarLink]:
    return link is not None and link.google_event_id == str(evento.get("id"))


def _resgatar_vinculos(
    session: Session, mudancas: list[dict[str, Any]], escopo: frozenset[str]
) -> None:
    """Registro ativo sem vínculo cujo evento já está no Google (resposta perdida): vincula
    antes das regras de RN-19, para a edição e a exclusão remotas valerem (R12-24).

    Só o ID calculado identifica o evento. Entre versões, vale a mais nova lida. Evento que
    ainda está como o app o enviaria não tem o que aplicar e segue pelo 409 do envio (R12-22).
    """
    vinculados = set(session.scalars(select(CalendarLink.google_event_id)))
    soltos = {str(e.get("id")): e for e in mudancas if str(e.get("id")) not in vinculados}
    if not soltos:
        return
    fuso = _fuso_do_usuario(session)
    tratados = _eventos_apagados(session)
    if "compromisso" in escopo:
        for compromisso in session.scalars(select(Appointment)).all():
            if (
                compromisso.state == ESTADO_CANCELADO_COMPROMISSO
                or _link_do_compromisso(session, compromisso.id) is not None
            ):
                continue
            evento = _evento_do_registro(soltos, f"compromisso:{compromisso.id}")
            if evento is not None and not _como_enviado(
                evento, _corpo_compromisso(compromisso, fuso), fuso
            ):
                session.add(_vinculo_resgatado(evento, compromisso_id=compromisso.id))
    if "publicacao" in escopo:
        for publicacao in session.scalars(select(Publication)).all():
            if (
                publicacao.state == ESTADO_CANCELADO_PUBLICACAO
                or publicacao.scheduled_for is None
                or _link_da_publicacao(session, publicacao.id) is not None
            ):
                continue
            evento = _evento_do_registro(soltos, f"publicacao:{publicacao.id}")
            if evento is None:
                continue
            # A listagem completa devolve de novo a exclusão que já virou pergunta (R12-34).
            if evento.get("status") == "cancelled" and str(evento["id"]) in tratados:
                continue
            # Na publicação, só o horário e a exclusão mudam algo no app.
            if evento.get("status") == "cancelled" or _inicio(evento, fuso) != _utc(
                publicacao.scheduled_for
            ):
                session.add(_vinculo_resgatado(evento, publicacao_id=publicacao.id))


def _eventos_apagados(session: Session) -> set[str]:
    registro = session.get(Setting, CHAVE_EVENTOS_APAGADOS)
    return set(json.loads(registro.value)) if registro is not None else set()


def _lembrar_evento_apagado(session: Session, evento_id: str) -> None:
    valor = json.dumps(sorted(_eventos_apagados(session) | {evento_id}))
    registro = session.get(Setting, CHAVE_EVENTOS_APAGADOS)
    if registro is None:
        session.add(Setting(key=CHAVE_EVENTOS_APAGADOS, value=valor))
    else:
        registro.value = valor


def _evento_do_registro(eventos: dict[str, dict[str, Any]], chave: str) -> dict[str, Any] | None:
    for versao in reversed(range(MAX_VERSOES_DO_EVENTO)):
        evento = eventos.get(_id_do_evento(chave, versao))
        if evento is not None:
            return evento
    return None


def _como_enviado(evento: dict[str, Any], corpo: dict[str, Any], fuso: str) -> bool:
    if evento.get("status") == "cancelled":
        return False
    textos = ("summary", "location", "description")
    if any((evento.get(campo) or "") != corpo[campo] for campo in textos):
        return False
    try:
        return _intervalo(evento, fuso) == _intervalo(corpo, fuso)
    except EventoSemIntervalo:
        return False


def _inicio(evento: dict[str, Any], fuso: str) -> datetime | None:
    try:
        return _intervalo(evento, fuso)[0]
    except EventoSemIntervalo:
        return None


def _vinculo_resgatado(
    evento: dict[str, Any], compromisso_id: int | None = None, publicacao_id: int | None = None
) -> CalendarLink:
    """Sem `etag`, para o evento não passar por eco; pendente, para o envio levar o local."""
    return CalendarLink(
        appointment_id=compromisso_id,
        publication_id=publicacao_id,
        google_event_id=str(evento["id"]),
        remote_etag=None,
        synced_at=None,
    )


def _vincular_orfao(
    session: Session,
    evento: dict[str, Any],
    compromisso_id: int | None = None,
    publicacao_id: int | None = None,
) -> None:
    """Evento inserido pelo app sem vínculo (resposta perdida) de um registro já cancelado:
    vincula para o envio do ciclo apagá-lo (R12-22). Cópias têm outro ID e ficam de fora.
    """
    chave = _chave_do_app(evento)
    evento_id = str(evento.get("id"))
    if evento.get("status") == "cancelled" or chave is None:
        return
    texto = f"{chave[0]}:{chave[1]}"
    if all(evento_id != _id_do_evento(texto, v) for v in range(MAX_VERSOES_DO_EVENTO)):
        return
    session.add(
        CalendarLink(
            appointment_id=compromisso_id,
            publication_id=publicacao_id,
            google_event_id=evento_id,
            remote_etag=evento.get("etag"),
            synced_at=None,
        )
    )


def _criar_compromisso_do_remoto(
    session: Session,
    evento: dict[str, Any],
    agora: datetime,
    resultado: Resultado,
    marcar: set[int],
) -> None:
    inicio, fim, dia_inteiro = _intervalo(evento, _fuso_do_usuario(session))
    instante = _instante(evento.get("updated")) or agora
    compromisso = Appointment(
        kind="outro",
        title=str(evento.get("summary") or "(sem título)")[:200],
        all_day=dia_inteiro,
        starts_at=inicio,
        ends_at=fim,
        location=evento.get("location") or None,
        notes=evento.get("description") or None,
        state="ativo",
        created_at=instante,
        updated_at=instante,
    )
    session.add(compromisso)
    session.flush()
    # O vínculo nasce pendente (`synced_at` nulo): o envio do mesmo ciclo marca o evento com
    # o ID do app, fora da transação, e uma falha ali deixa o vínculo para o ciclo seguinte.
    session.add(
        CalendarLink(
            appointment_id=compromisso.id,
            google_event_id=str(evento["id"]),
            remote_etag=evento.get("etag"),
            synced_at=None,
        )
    )
    marcar.add(compromisso.id)
    resultado.recebidos += 1


def _remoto_do_compromisso(
    session: Session,
    evento: dict[str, Any],
    ident: int,
    agora: datetime,
    resultado: Resultado,
) -> None:
    compromisso = session.get(Appointment, ident)
    if compromisso is None:
        return
    link = _link_do_compromisso(session, ident)
    if link is None and compromisso.state == ESTADO_CANCELADO_COMPROMISSO:
        _vincular_orfao(session, evento, compromisso_id=ident)
        return
    if evento.get("status") == "cancelled":
        if not _e_o_evento_vinculado(link, evento):
            return  # evento antigo, que a listagem completa devolve de novo
        if compromisso.state != ESTADO_CANCELADO_COMPROMISSO:
            compromisso.state = ESTADO_CANCELADO_COMPROMISSO
            compromisso.updated_at = agora
            resultado.recebidos += 1
        session.delete(link)
        return
    if not _e_o_evento_vinculado(link, evento):
        return  # cópia do evento: só o vinculado altera o original (R10-13)
    if link is not None and evento.get("etag") == link.remote_etag:
        return  # eco da nossa própria escrita: nada mudou no Google desde o último envio
    instante_remoto = _instante(evento.get("updated"))
    if instante_remoto is None or instante_remoto <= _utc(compromisso.updated_at):
        return  # a edição local é mais recente: o envio do ciclo vence (RN-19)
    inicio, fim, dia_inteiro = _intervalo(evento, _fuso_do_usuario(session))
    compromisso.title = str(evento.get("summary") or compromisso.title)[:200]
    compromisso.all_day = dia_inteiro
    if _utc(compromisso.starts_at) != inicio:
        compromisso.reminder_fired_at = None  # remarcado: o lembrete vale para o novo horário
    compromisso.starts_at = inicio
    compromisso.ends_at = fim
    compromisso.location, compromisso.notes = _local_e_notas(evento, compromisso)
    compromisso.updated_at = instante_remoto
    if link is not None:
        link.remote_etag = evento.get("etag")
        link.synced_at = agora
    resultado.recebidos += 1


def _remoto_da_publicacao(
    session: Session,
    evento: dict[str, Any],
    ident: int,
    agora: datetime,
    resultado: Resultado,
) -> None:
    publicacao = session.get(Publication, ident)
    if publicacao is None:
        return
    link = _link_da_publicacao(session, ident)
    if link is None and publicacao.state == ESTADO_CANCELADO_PUBLICACAO:
        _vincular_orfao(session, evento, publicacao_id=ident)
        return
    if evento.get("status") == "cancelled":
        # Só vale o evento hoje vinculado: a exclusão feita pelo próprio app (cancelamento) ou a
        # de um evento antigo ou copiado não pergunta nem mexe no vínculo.
        if link is None or link.google_event_id != str(evento.get("id")):
            return
        session.delete(link)
        if publicacao.state == ESTADO_CANCELADO_PUBLICACAO:
            return
        # Apagar o evento não cancela a publicação: sai o vínculo, o envio recria e pergunta.
        _lembrar_evento_apagado(session, str(evento["id"]))
        resultado.perguntas.append(f"Cancelar a publicação {ident}?")
        return
    if not _e_o_evento_vinculado(link, evento):
        return  # cópia do evento: só o vinculado reagenda a publicação (R10-13)
    if link is not None and evento.get("etag") == link.remote_etag:
        return  # eco da nossa própria escrita
    inicio, _fim, _dia = _intervalo(evento, _fuso_do_usuario(session))
    if publicacao.scheduled_for is None or _utc(publicacao.scheduled_for) == inicio:
        return
    if publicacao.state in ESTADOS_REAGENDAVEIS:
        instante_remoto = _instante(evento.get("updated"))
        if instante_remoto is None or instante_remoto <= _utc(publicacao.updated_at):
            return  # a edição local é mais recente: o envio do ciclo vence (RN-19)
        if inicio <= agora:
            # R11-7: mesma recusa da rota; o envio do ciclo devolve o evento ao horário do app.
            if link is not None:
                link.synced_at = None
            resultado.avisos.append(
                f"O horário da publicação {ident} não mudou: {HORARIO_JA_PASSOU}."
            )
            return
        estado_lido = publicacao.state
        horario_lido = publicacao.scheduled_for
        atualizado_lido = publicacao.updated_at
        sessao_lida = publicacao.upload_url
        anterior_lida = publicacao.previous_upload_url
        # UPDATE condicional (FC3-T10): o tique do agendador pode ter marcado `enfileirada` (e
        # criado o job) depois da leitura acima; nesse caso o estado dele vale e nada muda aqui.
        # Gravar antes de cancelar os jobs também impede que o tique enfileire de novo: a
        # transição dele é condicional ao horário que acabou de mudar.
        gravou = session.execute(
            update(Publication)
            .where(
                Publication.id == ident,
                Publication.state == estado_lido,
                Publication.scheduled_for == horario_lido,
            )
            .values(
                state=ESTADO_AGENDADO,
                scheduled_for=inicio,
                updated_at=instante_remoto,
                **valores_da_sessao_ao_reagendar(publicacao.network),
            )
        )
        session.expire(publicacao)
        if int(cast(Any, gravou).rowcount) != 1:
            if link is not None:
                link.synced_at = None
            resultado.avisos.append(
                f"O horário da publicação {ident} não mudou: o envio está em andamento."
            )
            return
        try:
            # Mesmo efeito de reagendar pela API: tira o job de quota/fila do horário velho.
            cancela_jobs_pendentes(session, ident)
        except JobEmExecucaoError:
            session.execute(
                update(Publication)
                .where(Publication.id == ident)
                .values(
                    state=estado_lido,
                    scheduled_for=horario_lido,
                    upload_url=sessao_lida,
                    previous_upload_url=anterior_lida,
                    updated_at=atualizado_lido,
                )
            )
            session.expire(publicacao)
            if link is not None:
                link.synced_at = None
            resultado.avisos.append(
                f"O horário da publicação {ident} não mudou: o envio está em andamento."
            )
            return
        if link is not None:
            link.remote_etag = evento.get("etag")
            link.synced_at = agora
        resultado.recebidos += 1
        return
    # Já enviada ou em envio: o horário volta e a pessoa é avisada (RN-19).
    if link is not None:
        link.synced_at = None
    if publicacao.state in ESTADOS_JA_ENVIADOS:
        motivo = "ela já foi enviada ou está em envio"
    else:
        motivo = f"ela não pode ser reagendada no estado {publicacao.state}"
    resultado.avisos.append(f"O horário da publicação {ident} não mudou: {motivo}.")


# --- Envio ao Google -----------------------------------------------------------------------


@dataclass
class _Envio:
    """Uma chamada ao Google planejada a partir do estado local."""

    acao: str  # "inserir", "atualizar" ou "apagar"
    compromisso_id: int | None
    publicacao_id: int | None
    link_id: int | None
    evento_id: str | None
    corpo: dict[str, Any]
    conta: bool


def _planejar_envios(session: Session, escopo: frozenset[str], marcar: set[int]) -> list[_Envio]:
    envios: list[_Envio] = []
    fuso = _fuso_do_usuario(session)
    for compromisso in (
        session.scalars(select(Appointment)).all() if "compromisso" in escopo else []
    ):
        link = _link_do_compromisso(session, compromisso.id)
        if compromisso.state == ESTADO_CANCELADO_COMPROMISSO:
            if link is not None:
                envios.append(
                    _Envio("apagar", compromisso.id, None, link.id, link.google_event_id, {}, True)
                )
            continue
        corpo = _corpo_compromisso(compromisso, fuso)
        conta = compromisso.id not in marcar
        if link is None:
            envios.append(_Envio("inserir", compromisso.id, None, None, None, corpo, conta))
        elif link.synced_at is None or _utc(compromisso.updated_at) > _utc(link.synced_at):
            envios.append(
                _Envio(
                    "atualizar", compromisso.id, None, link.id, link.google_event_id, corpo, conta
                )
            )

    for publicacao in session.scalars(select(Publication)).all() if "publicacao" in escopo else []:
        link = _link_da_publicacao(session, publicacao.id)
        if publicacao.state == ESTADO_CANCELADO_PUBLICACAO:
            if link is not None:
                envios.append(
                    _Envio("apagar", None, publicacao.id, link.id, link.google_event_id, {}, True)
                )
            continue
        if publicacao.scheduled_for is None:
            continue
        corpo = _corpo_publicacao(session, publicacao)
        if link is None:
            envios.append(_Envio("inserir", None, publicacao.id, None, None, corpo, True))
        elif link.synced_at is None or _utc(publicacao.updated_at) > _utc(link.synced_at):
            envios.append(
                _Envio("atualizar", None, publicacao.id, link.id, link.google_event_id, corpo, True)
            )
    return envios


def _enviar_locais(
    session: Session,
    remoto: ClienteRemoto,
    agora: datetime,
    resultado: Resultado,
    escopo: frozenset[str],
    marcar: set[int],
) -> None:
    """Planeja com leitura, chama o Google sem transação aberta e grava cada retorno atômico.

    Gravar o retorno logo após cada chamada evita perder o vínculo (e duplicar o evento no
    ciclo seguinte) se uma chamada posterior falhar.
    """
    envios = _planejar_envios(session, escopo, marcar)
    session.commit()  # encerra a transação de leitura antes da rede
    for envio in envios:
        evento: dict[str, Any] = {}
        ja_inserido = False
        if envio.acao == "apagar":
            assert envio.evento_id is not None
            _apagar(remoto, envio.evento_id)
        elif envio.acao == "inserir":
            try:
                evento, ja_inserido = _inserir(remoto, envio.corpo)
            except ErroHttpDaAgenda as erro:
                if erro.status != 400:
                    raise
                _avisar_envio_recusado(envio)
                continue
        else:
            assert envio.evento_id is not None
            try:
                evento = remoto.atualizar(envio.evento_id, envio.corpo)
            except ErroHttpDaAgenda as erro:
                if erro.status == 400:
                    _avisar_envio_recusado(envio)
                elif erro.status not in {404, 410}:
                    raise
                # 404/410: o evento não existe mais no Google; o vínculo fica, para o ciclo
                # seguinte ver o evento como cancelado (R12-18). Nenhum dos casos trava os envios.
                continue
        # Evento achado de um POST anterior: o vínculo nasce pendente, e o ciclo seguinte envia
        # o conteúdo local atual.
        _gravar_envio(session, envio, evento, None if ja_inserido else agora)
        session.commit()
        if envio.conta and not ja_inserido:
            resultado.enviados += 1


def _avisar_envio_recusado(envio: _Envio) -> None:
    """400: o Google recusou a requisição. O envio fica pendente e os demais seguem (R12-23)."""
    _log.warning(
        "calendar send rejected with HTTP 400: action=%s appointment_id=%s publication_id=%s",
        envio.acao,
        envio.compromisso_id,
        envio.publicacao_id,
    )


def _id_do_evento(chave: str, versao: int) -> str:
    """ID estável do evento no Google; o hexadecimal cabe no base32hex exigido (a-v e 0-9)."""
    return sha256(f"youchannel:{chave}:{versao}".encode()).hexdigest()


def _inserir(remoto: ClienteRemoto, corpo: dict[str, Any]) -> tuple[dict[str, Any], bool]:
    """Insere com ID determinístico (R12-22). O segundo valor indica que o evento já existia.

    409 com o evento ativo: um POST anterior chegou e a resposta se perdeu. Com o evento
    apagado, o ID segue ocupado no Google e a versão seguinte é usada.
    """
    chave = corpo["extendedProperties"]["private"]["youchannel_id"]
    for versao in range(MAX_VERSOES_DO_EVENTO):
        evento_id = _id_do_evento(chave, versao)
        try:
            return remoto.inserir({**corpo, "id": evento_id}), False
        except ErroHttpDaAgenda as erro:
            if erro.status != 409:
                raise
        try:
            existente = remoto.obter(evento_id)
        except ErroHttpDaAgenda as erro:
            if erro.status not in {404, 410}:
                raise
            continue
        if existente.get("status") != "cancelled" and _chave_do_app(existente) == _chave_do_app(
            corpo
        ):
            return existente, True
    raise ErroDaAgenda("O Google Agenda recusou todos os IDs deste evento.")


def _gravar_envio(
    session: Session, envio: _Envio, evento: dict[str, Any], agora: datetime | None
) -> None:
    if envio.acao == "inserir":
        session.add(
            CalendarLink(
                appointment_id=envio.compromisso_id,
                publication_id=envio.publicacao_id,
                google_event_id=str(evento["id"]),
                remote_etag=evento.get("etag"),
                synced_at=agora,
            )
        )
        return
    link = session.get(CalendarLink, envio.link_id)
    if link is None:
        return
    if envio.acao == "apagar":
        session.delete(link)
    else:
        link.remote_etag = evento.get("etag")
        link.synced_at = agora


def _apagar(remoto: ClienteRemoto, evento_id: str) -> None:
    try:
        remoto.apagar(evento_id)
    except ErroHttpDaAgenda as erro:
        if erro.status not in {404, 410}:
            raise


def _corpo_compromisso(compromisso: Appointment, fuso: str = FUSO_PADRAO) -> dict[str, Any]:
    """Sem local, o link vai no local do evento; com local, na última linha da descrição
    (RF-31). `_local_e_notas` desfaz isso na volta.
    """
    local = compromisso.location or ""
    descricao = compromisso.notes or ""
    if compromisso.link:
        if not local:
            local = compromisso.link
        else:
            descricao = f"{descricao}\n\n{compromisso.link}" if descricao else compromisso.link
    return {
        "summary": compromisso.title,
        "location": local,
        "description": descricao,
        **_datas(compromisso.starts_at, compromisso.ends_at, compromisso.all_day, fuso),
        "extendedProperties": {
            "private": {"youchannel_id": f"compromisso:{compromisso.id}"},
        },
    }


def _local_e_notas(
    evento: dict[str, Any], compromisso: Appointment
) -> tuple[str | None, str | None]:
    """Local e notas vindos do Google, sem o link que o app pôs neles (R15-06).

    O link do app continua no campo próprio. Nas notas, só sai a linha que exceder as que a
    pessoa já tinha escrito com o mesmo link.
    """
    local = evento.get("location") or ""
    descricao = evento.get("description") or ""
    link = compromisso.link
    if link:
        if local == link and compromisso.location != link:
            local = ""
        linhas = descricao.split("\n")
        if linhas.count(link) > (compromisso.notes or "").split("\n").count(link):
            posicao = max(i for i, linha in enumerate(linhas) if linha == link)
            inicio = posicao - 1 if posicao and not linhas[posicao - 1] else posicao
            del linhas[inicio : posicao + 1]
            descricao = "\n".join(linhas)
    return local or None, descricao or None


def _corpo_publicacao(session: Session, publicacao: Publication) -> dict[str, Any]:
    item = session.get(Item, publicacao.item_id)
    nome = Path(item.source_path).stem if item is not None else f"item {publicacao.item_id}"
    inicio = _utc(publicacao.scheduled_for) if publicacao.scheduled_for is not None else None
    assert inicio is not None
    fim = inicio + timedelta(minutes=30)
    return {
        "summary": f"Publicação {publicacao.network}: {nome}",
        "description": "Evento de publicação do YouChannel. Não edite aqui: mude o horário no app.",
        **_datas(inicio, fim, False),
        "extendedProperties": {
            "private": {"youchannel_id": f"publicacao:{publicacao.id}"},
        },
    }


# --- Datas ---------------------------------------------------------------------------------


def _fuso_do_usuario(session: Session) -> str:
    registro = session.get(Setting, "timezone")
    return registro.value if registro is not None and registro.value else FUSO_PADRAO


def _datas(
    inicio: datetime, fim: datetime, dia_inteiro: bool, fuso: str = FUSO_PADRAO
) -> dict[str, Any]:
    if dia_inteiro:
        # Dia inteiro é data civil no fuso do usuário (RN-09), sem deslocamento.
        zona = ZoneInfo(fuso)
        return {
            "start": {"date": _utc(inicio).astimezone(zona).date().isoformat()},
            "end": {"date": _utc(fim).astimezone(zona).date().isoformat()},
        }
    return {
        "start": {"dateTime": _utc(inicio).isoformat(), "timeZone": "UTC"},
        "end": {"dateTime": _utc(fim).isoformat(), "timeZone": "UTC"},
    }


def _intervalo(evento: dict[str, Any], fuso: str = FUSO_PADRAO) -> tuple[datetime, datetime, bool]:
    inicio_bruto = evento.get("start") or {}
    fim_bruto = evento.get("end") or {}
    if "date" in inicio_bruto:
        zona = ZoneInfo(fuso)
        inicio_local = datetime.combine(
            datetime.fromisoformat(inicio_bruto["date"]).date(), time(0), zona
        )
        fim_local = datetime.combine(
            datetime.fromisoformat(fim_bruto["date"]).date(), time(0), zona
        )
        return inicio_local.astimezone(UTC), fim_local.astimezone(UTC), True
    inicio_com_hora = _instante(inicio_bruto.get("dateTime"))
    fim_com_hora = _instante(fim_bruto.get("dateTime"))
    if inicio_com_hora is None or fim_com_hora is None or fim_com_hora <= inicio_com_hora:
        raise EventoSemIntervalo("O Google devolveu um evento sem intervalo válido.")
    inicio, fim = inicio_com_hora, fim_com_hora
    return inicio, fim, False


def _instante(texto: Any) -> datetime | None:
    if not isinstance(texto, str) or texto == "":
        return None
    return datetime.fromisoformat(texto.replace("Z", "+00:00")).astimezone(UTC)


def _utc(valor: datetime) -> datetime:
    return valor.replace(tzinfo=UTC) if valor.tzinfo is None else valor.astimezone(UTC)


def _link_do_compromisso(session: Session, compromisso_id: int) -> CalendarLink | None:
    return session.scalar(select(CalendarLink).where(CalendarLink.appointment_id == compromisso_id))


def _link_da_publicacao(session: Session, publicacao_id: int) -> CalendarLink | None:
    return session.scalar(select(CalendarLink).where(CalendarLink.publication_id == publicacao_id))
