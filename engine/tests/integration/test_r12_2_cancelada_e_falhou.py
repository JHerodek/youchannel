"""R12-2: marca recusada não volta pela cancelada antiga; `falhou` ocupa o pico."""

from __future__ import annotations

from sqlalchemy import Engine, select
from sqlalchemy.orm import Session
from test_r11_8_picos_ocupados import (
    AGORA,
    DOMINGO,
    SEMANA,
    _conta,
    _horarios,
    _item,
    _publicacao,
    engine,
)

from youchannel_engine.db.models import ItemMetadata, Publication
from youchannel_engine.pipeline.automatico import (
    alvos_de_publicacao,
    aplica_modo_automatico,
    cria_publicacoes,
)
from youchannel_engine.publishers.tiktok import ULTIMA_PARTE_ENVIADA
from youchannel_engine.scheduler.crosspost import Regra

__all__ = ["engine"]


def test_r12_2a_cancelada_mais_recente_sem_marca_nao_herda_a_de_uma_anterior(
    engine: Engine,
) -> None:
    conta = _conta(engine, "tiktok", "tt1")
    item = _item(engine, "v", ("youtube",))
    with Session(engine) as session:
        metadados = session.scalars(select(ItemMetadata).where(ItemMetadata.item_id == item)).one()
        metadados.network = "tiktok"
        # A antiga guarda o publish_id; a recriada o teve recusado (R9-3), ficou sem marca e foi
        # cancelada.
        for marca in (f"{ULTIMA_PARTE_ENVIADA}recusado", None):
            session.add(
                Publication(
                    item_id=item,
                    account_id=conta,
                    metadata_id=metadados.id,
                    network="tiktok",
                    scheduled_for=AGORA,
                    previous_upload_url=marca,
                    upload_size=None if marca is None else 10,
                    state="cancelado",
                    created_at=AGORA,
                    updated_at=AGORA,
                )
            )
        session.commit()
    with Session(engine) as session:
        regra = Regra(nome="tiktok", redes=("tiktok",))
        contas, por_rede = alvos_de_publicacao(session, item, regra)
        cria_publicacoes(session, item, regra, contas, por_rede, DOMINGO, AGORA)

    with Session(engine) as session:
        nova = session.scalars(select(Publication).where(Publication.state == "agendado")).one()
        assert nova.previous_upload_url is None
        assert nova.upload_size is None


def test_r12_2b_publicacao_que_falhou_ocupa_o_pico(engine: Engine) -> None:
    conta = _conta(engine)
    _publicacao(engine, conta, "falhou", DOMINGO)
    item = _item(engine, "novo")

    aplica_modo_automatico(engine, item, AGORA)

    assert _horarios(engine, item)["youtube"] == DOMINGO + SEMANA
