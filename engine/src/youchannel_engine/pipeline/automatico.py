"""Modo automático (RF-06, RN-03): aprova sozinho e agenda as publicações nas redes da regra.

Só age com o modo automático ligado, um item transcrito com metadados e uma conta conectada
nas redes da regra. Sem conta, o item fica para revisão, sem agendamento.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from threading import Lock
from typing import Any, cast
from zoneinfo import ZoneInfo

from sqlalchemy import Engine, func, select, true, update
from sqlalchemy.orm import Session

from youchannel_engine import review, settings_store
from youchannel_engine.db.models import Account, CrosspostRule, Item, ItemMetadata, Publication
from youchannel_engine.pipeline.edit.etapas import derivado_final
from youchannel_engine.scheduler import peaks
from youchannel_engine.scheduler.crosspost import Regra, de_linha, horarios
from youchannel_engine.scheduler.dispatch import REDES_COM_SESSAO_ANTERIOR

# Sem regra de cross-posting, o modo automático publica só no YouTube, no mesmo horário.
REGRA_PADRAO = Regra(nome="padrao", redes=("youtube",), intervalo_minutos=0)
ESTADO_AGENDADO = "agendado"
ESTADO_CONTA_CONECTADA = "conectada"
# Publicação nestes estados ocupa o horário na conta (R11-8). `publicado` entra pelo envio
# antecipado do YouTube, que já vale como publicado antes do horário (`publishAt`). `falhou`
# mantém o horário reservado: "Repetir" a recoloca nele (R12-2).
ESTADOS_QUE_OCUPAM_HORARIO = (
    ESTADO_AGENDADO,
    "enfileirada",
    "publicando",
    "aguardando_quota",
    "atrasado",
    "publicado",
    "falhou",
)
# Um lote roda em mais de um worker: escolher o horário e gravar é um passo só (R11-8).
trava_de_agendamento = Lock()


def proxima_hora_cheia(agora: datetime, fuso: ZoneInfo) -> datetime:
    """Próxima hora cheia no fuso do usuário, devolvida em UTC (RN-09)."""
    local = agora.astimezone(fuso)
    proxima = local.replace(minute=0, second=0, microsecond=0) + timedelta(hours=1)
    return proxima.astimezone(UTC)


def proximo_horario(
    engine: Engine, regra: Regra, agora: datetime, fuso: str, *, exige_pico: bool = False
) -> datetime:
    """Média dos próximos picos das redes da regra (RF-11); sem pico, a próxima hora cheia.

    Só entram na média as redes com tabela de picos. O resultado é a base do cross-posting:
    as redes saem nos horários da regra a partir dele. Com `exige_pico`, a falta de pico
    levanta `LookupError`.
    """
    picos = _proximos_picos(engine, regra, agora, fuso)
    if not picos:
        if exige_pico:
            raise LookupError("nenhuma rede com horário de pico cadastrado")
        return proxima_hora_cheia(agora, ZoneInfo(fuso))
    return _media(picos)


def _proximos_picos(engine: Engine, regra: Regra, agora: datetime, fuso: str) -> list[datetime]:
    picos: list[datetime] = []
    for rede in regra.redes:
        try:
            pico = peaks.proximo_pico(engine, rede, agora, fuso)
        except LookupError:
            continue
        if pico is not None:
            picos.append(pico)
    return picos


def _media(picos: list[datetime]) -> datetime:
    referencia = picos[0]
    media = sum(((pico - referencia) for pico in picos), timedelta()) // len(picos)
    return referencia + media


def proximo_horario_livre(
    engine: Engine,
    session: Session,
    regra: Regra,
    contas: list[Account],
    agora: datetime,
    fuso: str,
    *,
    base: Regra | None = None,
    ignorar_publicacao: int | None = None,
    ignorar_item: int | None = None,
    exige_pico: bool = False,
) -> datetime:
    """Primeiro horário-base em que nenhuma das contas tem publicação no mesmo instante (R11-8).

    Com a média dos picos livre, vale a média (FC1-T24). Ocupada, a base passa a ser os picos
    da primeira rede da regra que tem tabela (sem nenhuma, as horas cheias), pois a média das
    semanas seguintes cairia fora de qualquer pico (R12-2c). A busca parte da média, nunca
    antes dela (R12-10). Sem limite: as publicações são finitas, então sempre há um horário
    livre.

    `base` é a regra cujos picos formam o horário-base (sem ela, a própria `regra`), e
    `ignorar_publicacao` é a que está sendo remarcada: ela não ocupa o horário contra si.
    Com `ignorar_item`, nenhuma publicação desse item ocupa (sugestão feita para ele, R12-11).
    """
    base = base or regra
    ocupados = {
        (conta_id, horario)
        for conta_id, horario in session.execute(
            select(Publication.account_id, Publication.scheduled_for).where(
                Publication.account_id.in_([conta.id for conta in contas]),
                Publication.state.in_(ESTADOS_QUE_OCUPAM_HORARIO),
                Publication.scheduled_for > agora,
                Publication.id != ignorar_publicacao if ignorar_publicacao is not None else true(),
                Publication.item_id != ignorar_item if ignorar_item is not None else true(),
            )
        ).all()
    }
    horario = proximo_horario(engine, base, agora, fuso, exige_pico=exige_pico)
    desde = horario
    while True:
        da_rede = dict(horarios(regra, horario))
        if not any((conta.id, da_rede[conta.network]) in ocupados for conta in contas):
            return horario
        picos = _proximos_picos(engine, base, desde, fuso)
        horario = picos[0] if picos else proxima_hora_cheia(desde, ZoneInfo(fuso))
        desde = horario


def proximo_pico_livre(
    engine: Engine,
    session: Session,
    rede: str,
    regra: Regra,
    contas: list[Account],
    agora: datetime,
    fuso: str,
    *,
    ignorar_publicacao: int | None = None,
) -> datetime | None:
    """Próximo pico da `rede` livre nas `contas` (R12-8); `None` se a rede não tem pico."""
    try:
        return proximo_horario_livre(
            engine,
            session,
            regra,
            contas,
            agora,
            fuso,
            base=Regra(nome=rede, redes=(rede,)),
            ignorar_publicacao=ignorar_publicacao,
            exige_pico=True,
        )
    except LookupError:
        return None


def regra_ativa(session: Session) -> Regra:
    """Primeira regra de cross-posting cadastrada (RF-12); sem regra, a padrão."""
    linha = session.scalars(select(CrosspostRule).order_by(CrosspostRule.id)).first()
    return de_linha(linha) if linha is not None else REGRA_PADRAO


def alvos_de_publicacao(
    session: Session, item_id: int, regra: Regra
) -> tuple[list[Account], dict[str, ItemMetadata]]:
    """Contas conectadas nas redes da regra e metadados do item, só das redes com ambos."""
    contas = session.scalars(
        select(Account).where(
            Account.network.in_(regra.redes),
            Account.state == ESTADO_CONTA_CONECTADA,
        )
    ).all()
    metadados = {
        m.network: m
        for m in session.scalars(
            select(ItemMetadata).where(
                ItemMetadata.item_id == item_id, ItemMetadata.network.in_(regra.redes)
            )
        ).all()
    }
    return [c for c in contas if c.network in metadados], metadados


def _sessao_da_cancelada(
    session: Session, item_id: int, conta: Account
) -> tuple[str | None, int | None, datetime | None, str | None, str | None]:
    """Sessão, contêiner ou publish_id da última cancelada do mesmo item e conta (R8-2).

    Só a mais recente vale: sem marca (nunca enviada, ou marca recusada pela rede), não se
    volta a uma anterior, que traria de novo o ID já recusado (R12-2).

    A rede pode ter aceitado aquele envio: o novo confere antes de enviar de novo. Vem com o
    tamanho com que a sessão foi aberta, o único total que ela aceita numa consulta (R9-1),
    e com o horário público dela, para o aviso de horário antigo (R10-16), e com a
    visibilidade, para o aviso de visibilidade antiga (R12-4), e com a impressão do texto, para
    o aviso de texto antigo (R12-36).
    """
    if conta.network not in REDES_COM_SESSAO_ANTERIOR:
        return None, None, None, None, None
    sessao = func.coalesce(Publication.upload_url, Publication.previous_upload_url)
    linha = session.execute(
        select(
            sessao,
            Publication.upload_size,
            Publication.upload_public_at,
            Publication.upload_visibility,
            Publication.upload_text_hash,
        )
        .where(
            Publication.item_id == item_id,
            Publication.account_id == conta.id,
            Publication.state == "cancelado",
        )
        .order_by(Publication.id.desc())
        .limit(1)
    ).first()
    if linha is None or linha[0] is None:
        return None, None, None, None, None
    return linha[0], linha[1], linha[2], linha[3], linha[4]


def cria_publicacoes(
    session: Session,
    item_id: int,
    regra: Regra,
    contas: list[Account],
    metadados: dict[str, ItemMetadata],
    horario: datetime,
    agora: datetime,
) -> None:
    """Cria uma publicação agendada por conta, ligada aos metadados (já editados) da rede."""
    horario_da_rede = dict(horarios(regra, horario))
    # O vídeo publicado é o final da cadeia de edição (F4-T06); sem etapa, o bruto.
    final = derivado_final(cast(Engine, session.get_bind()), item_id)
    derivado_id = final.id if final is not None else None
    for conta in contas:
        sessao_anterior, tamanho_sessao, publico_em, visibilidade, texto = _sessao_da_cancelada(
            session, item_id, conta
        )
        session.add(
            Publication(
                item_id=item_id,
                account_id=conta.id,
                derivative_id=derivado_id,
                metadata_id=metadados[conta.network].id,
                network=conta.network,
                scheduled_for=horario_da_rede[conta.network],
                previous_upload_url=sessao_anterior,
                upload_size=tamanho_sessao,
                upload_public_at=publico_em,
                upload_visibility=visibilidade,
                upload_text_hash=texto,
                state=ESTADO_AGENDADO,
                created_at=agora,
                updated_at=agora,
            )
        )
    session.commit()


def agenda_na_revisao(
    session: Session, item_id: int, horario: datetime, agora: datetime
) -> list[str]:
    """Depois de aprovar na Revisão, agenda nas redes da regra com conta conectada (RF-05).

    Devolve as redes da regra com metadados e sem conta conectada, que ficaram sem agendar
    (o usuário é avisado; a aprovação não se perde em silêncio, RN-03).
    """
    regra = regra_ativa(session)
    contas, metadados = alvos_de_publicacao(session, item_id, regra)
    # Item que voltou à Revisão (R12-30): quem já tem publicação ativa não ganha outra.
    novas = contas_que_faltam(session, item_id, regra, contas)
    cria_publicacoes(session, item_id, regra, novas, metadados, horario, agora)
    com_conta = {conta.network for conta in contas}
    return [rede for rede in regra.redes if rede in metadados and rede not in com_conta]


def redes_a_agendar(session: Session, item_id: int, *, cancelada_ocupa: bool = False) -> list[str]:
    """Redes da regra com metadados e conta conectada, sem publicação ativa do item (D4-2).

    Com `cancelada_ocupa`, a conta com publicação cancelada não conta como faltante: só a que
    nunca teve publicação do item (limpeza, RF-21).
    """
    regra = regra_ativa(session)
    contas, _ = alvos_de_publicacao(session, item_id, regra)
    ocupadas = _contas_com_publicacao(session, item_id, cancelada_ocupa=cancelada_ocupa)
    com_conta = {conta.network for conta in contas if conta.id not in ocupadas}
    return [rede for rede in regra.redes if rede in com_conta]


def _contas_com_publicacao(
    session: Session, item_id: int, *, cancelada_ocupa: bool = False
) -> set[int]:
    consulta = select(Publication.account_id).where(Publication.item_id == item_id)
    if not cancelada_ocupa:
        consulta = consulta.where(Publication.state != "cancelado")
    return set(session.scalars(consulta).all())


def contas_que_faltam(
    session: Session, item_id: int, regra: Regra, contas: list[Account]
) -> list[Account]:
    """Das `contas`, as que receberiam publicação nova do item (R12-12).

    Saem as que já têm publicação ativa dele e as de rede sem metadados. Item sem metadado
    nenhum não permite separar por rede: ficam todas as sem publicação.
    """
    ocupadas = _contas_com_publicacao(session, item_id)
    _, metadados = alvos_de_publicacao(session, item_id, regra)
    return [
        conta
        for conta in contas
        if conta.id not in ocupadas and (not metadados or conta.network in metadados)
    ]


def agenda_redes_faltantes(
    session: Session, item_id: int, horario: datetime, agora: datetime
) -> list[str]:
    """Num item aprovado, cria as publicações das redes que faltam, com os metadados aprovados.

    Não mexe nas publicações que já existem. Devolve as redes da regra com metadados e sem
    conta conectada, que continuam sem agendar.
    """
    item = session.get(Item, item_id)
    if item is None:
        raise LookupError(f"item {item_id} não existe")
    if item.state != review.ITEM_APROVADO:
        raise review.AcaoInvalidaError(
            f"item está em '{item.state}'; só um item aprovado agenda as redes que faltam"
        )
    if horario <= agora:
        raise review.DadosInvalidosError("o horário escolhido já passou")
    # Trava de escrita antes de checar: dois cliques seguidos não leem "falta" ao mesmo tempo.
    travado = session.execute(
        update(Item)
        .where(Item.id == item_id, Item.state == review.ITEM_APROVADO)
        .values(state=Item.state)
    )
    if int(cast(Any, travado).rowcount) == 0:
        session.rollback()
        raise review.AcaoInvalidaError("item mudou de estado; tente de novo em instantes")
    regra = regra_ativa(session)
    contas, metadados = alvos_de_publicacao(session, item_id, regra)
    novas = contas_que_faltam(session, item_id, regra, contas)
    if novas:
        cria_publicacoes(session, item_id, regra, novas, metadados, horario, agora)
    com_conta = {conta.network for conta in contas}
    return [rede for rede in regra.redes if rede in metadados and rede not in com_conta]


def _sem_o_mesmo_video(session: Session, item: Item, contas: list[Account]) -> list[Account]:
    """Das `contas`, as sem publicação ativa de outro item com o mesmo arquivo (RN-11)."""
    ocupadas = set(
        session.scalars(
            select(Publication.account_id)
            .join(Item, Item.id == Publication.item_id)
            .where(Item.file_hash == item.file_hash, Publication.state != "cancelado")
        )
    )
    return [conta for conta in contas if conta.id not in ocupadas]


def aplica_modo_automatico(engine: Engine, item_id: int, agora: datetime) -> bool:
    """Aprova e agenda o item nas redes da regra (RF-06, RF-12). Devolve se agendou."""
    with trava_de_agendamento, Session(engine) as session:
        if settings_store.valor(engine, "review_mode") != "automatico":
            return False
        item = session.get(Item, item_id)
        if item is None or item.state != "transcrito":
            return False
        regra = regra_ativa(session)
        # Só agenda numa rede com conta conectada e metadados gerados para ela.
        contas, metadados = alvos_de_publicacao(session, item_id, regra)
        contas = contas_que_faltam(session, item_id, regra, contas)
        # Reimportado: não publica sozinho o mesmo vídeo de novo; fica para a revisão.
        contas = _sem_o_mesmo_video(session, item, contas)
        if not contas:
            return False
        fuso = settings_store.valor(engine, "timezone")
        horario = proximo_horario_livre(engine, session, regra, contas, agora, fuso)
        try:
            review.aprova(session, item_id, horario, agora=agora)
        except review.AcaoInvalidaError:
            return False  # aprovado ou descartado pelo usuário no meio (R10-7)
        cria_publicacoes(session, item_id, regra, contas, metadados, horario, agora)
        return True
