"""Job `coletar_metricas`: grava as métricas do YouTube com a data da coleta (RF-26).

Banco SQLite real; o coletor do YouTube é falso, sem chamada à rede.
"""

from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, date, datetime
from pathlib import Path

import pytest
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from youchannel_engine.db.models import Account, Base, Item, MetricaDaPublicacao, Publication
from youchannel_engine.db.session import create_sqlite_engine
from youchannel_engine.jobs.errors import QuotaExceededError
from youchannel_engine.jobs.metricas import (
    KIND_COLETAR_METRICAS,
    criar_handler_coletar_metricas,
    enfileira_coleta,
)
from youchannel_engine.jobs.queue import JobQueue
from youchannel_engine.jobs.worker import JobContext
from youchannel_engine.publishers.youtube import MetricasDoVideo, PublisherRejectedError

AGORA = datetime(2026, 12, 16, 9, 0, tzinfo=UTC)
VALORES = {"views": 10.0, "likes": 1.0}


class ColetorFalso:
    def __init__(self, erros: dict[str, Exception] | None = None) -> None:
        self.chamadas: list[tuple[str, str, date, date]] = []
        self._erros = erros or {}

    def metricas(
        self,
        token: str,
        video_id: str,
        inicio: date,
        fim: date,
        coletado_em: datetime | None = None,
    ) -> MetricasDoVideo:
        self.chamadas.append((token, video_id, inicio, fim))
        if video_id in self._erros:
            raise self._erros[video_id]
        return MetricasDoVideo(
            video_id,
            inicio.isoformat(),
            fim.isoformat(),
            (coletado_em or AGORA).isoformat(),
            VALORES,
        )


@pytest.fixture
def engine(tmp_path: Path) -> Iterator[Engine]:
    motor = create_sqlite_engine(tmp_path / "banco.sqlite")
    Base.metadata.create_all(motor)
    yield motor
    motor.dispose()


def _publicacao(
    engine: Engine,
    tmp_path: Path,
    video: str | None,
    rede: str = "youtube",
    estado: str = "publicado",
) -> int:
    nome = video or f"sem-video-{rede}-{estado}"
    with Session(engine) as session:
        item = Item(
            source_path=str(tmp_path / f"{nome}.mp4"),
            file_hash=nome.ljust(64, "0"),
            state="pronto",
            warnings=[],
            created_at=AGORA,
        )
        session.add(item)
        session.flush()
        conta = Account(
            network=rede,
            display_name="Conta de teste",
            external_id=f"ext-{rede}-{video}",
            state="conectada",
            created_at=AGORA,
        )
        session.add(conta)
        session.flush()
        publicacao = Publication(
            item_id=item.id,
            account_id=conta.id,
            network=rede,
            state=estado,
            external_id=video,
            created_at=AGORA,
            updated_at=AGORA,
        )
        session.add(publicacao)
        session.commit()
        return publicacao.id


def _ctx(engine: Engine) -> tuple[JobContext, JobQueue]:
    fila = JobQueue(engine)
    job_id = enfileira_coleta(fila, AGORA)
    ctx = JobContext(
        job_id=job_id,
        item_id=None,
        kind=KIND_COLETAR_METRICAS,
        attempts=1,
        payload=None,
        _queue=fila,
    )
    return ctx, fila


def _linhas(engine: Engine) -> list[MetricaDaPublicacao]:
    with Session(engine) as session:
        return list(session.scalars(select(MetricaDaPublicacao)).all())


def test_rf26_coleta_grava_metricas_com_data_da_coleta(engine: Engine, tmp_path: Path) -> None:
    _publicacao(engine, tmp_path, "vid00000001")
    _publicacao(engine, tmp_path, "vid00000002")
    coletor = ColetorFalso()
    ctx, _fila = _ctx(engine)

    criar_handler_coletar_metricas(
        engine, coletor, lambda conta: f"token-{conta}", agora=lambda: AGORA
    )(ctx)

    linhas = _linhas(engine)
    assert len(linhas) == 2
    for linha in linhas:
        assert linha.valores == VALORES
        assert linha.coletado_em.replace(tzinfo=UTC) == AGORA
        assert linha.fim == date(2026, 12, 15)
        assert linha.inicio == date(2026, 11, 16)
    assert {chamada[0] for chamada in coletor.chamadas} == {
        "token-1",
        "token-2",
    }  # um token por conta (FC2-T10)


def test_rf26_so_coleta_publicacao_publicada_no_youtube(engine: Engine, tmp_path: Path) -> None:
    _publicacao(engine, tmp_path, "vid00000003", rede="tiktok")
    _publicacao(engine, tmp_path, "vid00000004", estado="agendado")
    _publicacao(engine, tmp_path, None)
    coletor = ColetorFalso()
    ctx, _fila = _ctx(engine)

    criar_handler_coletar_metricas(engine, coletor, lambda _r: "t", agora=lambda: AGORA)(ctx)

    assert coletor.chamadas == []
    assert _linhas(engine) == []


def test_rf26_recusa_de_uma_publicacao_nao_para_as_outras(engine: Engine, tmp_path: Path) -> None:
    _publicacao(engine, tmp_path, "vid00000005")
    _publicacao(engine, tmp_path, "vid00000006")
    coletor = ColetorFalso({"vid00000005": PublisherRejectedError("recusado")})
    ctx, _fila = _ctx(engine)

    criar_handler_coletar_metricas(engine, coletor, lambda _r: "t", agora=lambda: AGORA)(ctx)

    assert [linha.publication_id for linha in _linhas(engine)] == [2]


def test_rf26_quota_sobe_para_a_fila_e_mantem_o_que_ja_foi_gravado(
    engine: Engine, tmp_path: Path
) -> None:
    _publicacao(engine, tmp_path, "vid00000007")
    _publicacao(engine, tmp_path, "vid00000008")
    coletor = ColetorFalso({"vid00000008": QuotaExceededError("quota", None)})
    ctx, _fila = _ctx(engine)

    with pytest.raises(QuotaExceededError):
        criar_handler_coletar_metricas(engine, coletor, lambda _r: "t", agora=lambda: AGORA)(ctx)

    assert [linha.publication_id for linha in _linhas(engine)] == [1]


def test_fc3_t06_metricas_pula_conta_desconectada_e_coleta_as_outras(
    engine: Engine, tmp_path: Path
) -> None:
    from youchannel_engine.jobs.errors import TemporaryJobError

    conta_a_pub = _publicacao(engine, tmp_path, "vid00000009")
    _publicacao(engine, tmp_path, "vid00000010")
    with Session(engine) as session:
        session.get(Account, 2).state = "desconectada"  # type: ignore[union-attr]
        session.commit()
    coletor = ColetorFalso()
    ctx, _fila = _ctx(engine)

    def token_de(conta: int) -> str:
        if conta == 2:
            raise TemporaryJobError("token da conta 2 ainda não entregue pelo app")
        return f"token-{conta}"

    criar_handler_coletar_metricas(engine, coletor, token_de, agora=lambda: AGORA)(ctx)

    assert [linha.publication_id for linha in _linhas(engine)] == [conta_a_pub]
    assert [chamada[0] for chamada in coletor.chamadas] == ["token-1"]
