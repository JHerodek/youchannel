"""Despacho no horário, regra de atraso e handler de publicação (RF-15, RN-07, RF-08, RN-11)."""

from __future__ import annotations

import threading
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from sqlalchemy import Engine, select, update
from sqlalchemy.orm import Session

from youchannel_engine import settings_store
from youchannel_engine.db.models import (
    Account,
    Base,
    Derivative,
    Item,
    ItemMetadata,
    Job,
    Publication,
    PublicationAttempt,
)
from youchannel_engine.db.session import create_sqlite_engine
from youchannel_engine.jobs.errors import QuotaExceededError, TemporaryJobError
from youchannel_engine.jobs.queue import JobQueue
from youchannel_engine.jobs.retry import MAX_RETRIES
from youchannel_engine.jobs.worker import JobContext
from youchannel_engine.publishers.base import (
    EstadoPublicacao,
    PedidoPublicacao,
    ResultadoEnvio,
    Retomada,
)
from youchannel_engine.publishers.youtube import PublisherRejectedError
from youchannel_engine.scheduler import dispatch
from youchannel_engine.scheduler.dispatch import (
    AGENDADO,
    AGUARDANDO_QUOTA,
    ATRASADO,
    ENFILEIRADA,
    FALHOU,
    PUBLICADO,
    criar_handler_publicacao,
    enfileira_vencidas,
    publicar_agora,
    remarcar,
)

AGORA = datetime(2026, 12, 15, 12, 0, tzinfo=UTC)


class PublisherFalso:
    """Adaptador de teste: registra as chamadas e responde sem rede."""

    network = "tiktok"

    def __init__(self, erro: Exception | None = None, sessao: str | None = None) -> None:
        self.chamadas: list[tuple[str, str, str]] = []
        self.sessoes_recebidas: list[str | None] = []
        self._erro = erro
        self._sessao = sessao

    def upload(
        self,
        token: str,
        pedido: PedidoPublicacao,
        arquivo: Path,
        retomada: Retomada | None = None,
    ) -> ResultadoEnvio:
        self.chamadas.append(("upload", token, pedido.privacidade))
        self.sessoes_recebidas.append(retomada.sessao if retomada is not None else None)
        if retomada is not None and self._sessao is not None:
            retomada.ao_criar_sessao(self._sessao)
        if self._erro is not None:
            raise self._erro
        return ResultadoEnvio("vid1")

    def schedule(
        self,
        token: str,
        pedido: PedidoPublicacao,
        arquivo: Path,
        publicar_em: datetime,
        retomada: Retomada | None = None,
    ) -> ResultadoEnvio:
        self.chamadas.append(("schedule", token, pedido.privacidade))
        if self._erro is not None:
            raise self._erro
        return ResultadoEnvio("vid-nativo")

    def status(self, token: str, external_id: str) -> EstadoPublicacao:
        return EstadoPublicacao(existe=True)


class _FilaFalsa:
    def mark_progress(self, job_id: int, progresso: int) -> None:
        return None

    def save_result(self, job_id: int, resultado: dict[str, object]) -> None:
        return None


@pytest.fixture
def banco(tmp_path: Path) -> Iterator[Engine]:
    engine = create_sqlite_engine(tmp_path / "d.db")
    Base.metadata.create_all(engine)
    yield engine
    engine.dispose()


def _publicacao(
    engine: Engine,
    tmp_path: Path,
    rede: str = "tiktok",
    agendada: datetime | None = None,
    estado: str = AGENDADO,
) -> int:
    """Cria item, conta, derivado, metadados e publicação. Devolve o ID da publicação."""
    arquivo = tmp_path / f"{rede}-{estado}.mp4"
    arquivo.write_bytes(b"video de teste")
    with Session(engine) as session:
        item = Item(
            source_path=str(tmp_path / "bruto.mp4"),
            file_hash="b" * 64,
            state="pronto",
            warnings=[],
            created_at=AGORA,
        )
        session.add(item)
        session.flush()
        conta = session.scalars(
            select(Account).where(Account.network == rede, Account.external_id == f"ext-{rede}")
        ).one_or_none()
        if conta is None:
            conta = Account(
                network=rede,
                display_name="Conta de teste",
                external_id=f"ext-{rede}",
                state="conectada",
                created_at=AGORA,
            )
            session.add(conta)
            session.flush()
        derivado = Derivative(
            item_id=item.id, kind="9x16", path=str(arquivo), params=None, created_at=AGORA
        )
        session.add(derivado)
        meta = ItemMetadata(
            item_id=item.id,
            network=rede,
            title="Título",
            description="Descrição",
            hashtags=["#teste"],
            tags=["teste"],
            adjusted=False,
            created_at=AGORA,
        )
        session.add(meta)
        session.flush()
        publicacao = Publication(
            item_id=item.id,
            account_id=conta.id,
            derivative_id=derivado.id,
            metadata_id=meta.id,
            network=rede,
            scheduled_for=agendada,
            state=estado,
            created_at=AGORA,
            updated_at=AGORA,
        )
        session.add(publicacao)
        session.commit()
        return publicacao.id


def _estado(engine: Engine, publicacao_id: int) -> tuple[str, str | None, str | None]:
    with Session(engine) as session:
        pub = session.get(Publication, publicacao_id)
        assert pub is not None
        return pub.state, pub.external_id, pub.upload_url


def _jobs(engine: Engine) -> list[Job]:
    with Session(engine) as session:
        return list(session.scalars(select(Job)).all())


def _ctx(engine: Engine, publicacao_id: int, tentativas: int = 1) -> JobContext:
    item_id = None
    with Session(engine) as session:
        pub = session.get(Publication, publicacao_id)
        assert pub is not None
        item_id = pub.item_id
    return JobContext(
        job_id=1,
        item_id=item_id,
        kind="publicar",
        attempts=tentativas,
        payload={"publication_id": publicacao_id, "atraso_s": 0},
        _queue=_FilaFalsa(),  # type: ignore[arg-type]
    )


def test_rn07_atraso_ate_2h_publica(banco: Engine, tmp_path: Path) -> None:
    pid = _publicacao(banco, tmp_path, agendada=AGORA - timedelta(hours=1))
    ids = enfileira_vencidas(banco, JobQueue(banco), AGORA)

    assert ids == [pid]
    assert _estado(banco, pid)[0] == ENFILEIRADA
    [job] = _jobs(banco)
    assert job.payload == {"publication_id": pid, "atraso_s": 3600}  # atraso registrado no log


def test_rn07_atraso_maior_pergunta(banco: Engine, tmp_path: Path) -> None:
    pid = _publicacao(banco, tmp_path, agendada=AGORA - timedelta(hours=3))
    assert enfileira_vencidas(banco, JobQueue(banco), AGORA) == []
    assert _estado(banco, pid)[0] == ATRASADO
    assert _jobs(banco) == []  # não publica sem decisão do usuário


def test_rn07_publicar_agora_e_remarcar(banco: Engine, tmp_path: Path) -> None:
    pid = _publicacao(banco, tmp_path, agendada=AGORA - timedelta(hours=3), estado=ATRASADO)

    publicar_agora(banco, pid, AGORA)
    assert _estado(banco, pid)[0] == AGENDADO
    assert enfileira_vencidas(banco, JobQueue(banco), AGORA) == [pid]

    with pytest.raises(ValueError, match="atrasada"):
        remarcar(banco, pid, AGORA + timedelta(days=1), AGORA)

    outra = _publicacao(banco, tmp_path, agendada=AGORA - timedelta(hours=5), estado=ATRASADO)
    remarcar(banco, outra, AGORA + timedelta(days=1), AGORA)
    with Session(banco) as session:
        assert session.get(Publication, outra).scheduled_for == AGORA + timedelta(days=1)  # type: ignore[union-attr]


def test_rf15_rede_nativa_antecipa_ate_24h(banco: Engine, tmp_path: Path) -> None:
    from youchannel_engine import settings_store

    settings_store.gravar(banco, {"youtube_visibility": "public"})
    perto = _publicacao(banco, tmp_path, rede="youtube", agendada=AGORA + timedelta(hours=10))
    longe = _publicacao(banco, tmp_path, rede="youtube", agendada=AGORA + timedelta(hours=30))
    antigo = _publicacao(banco, tmp_path, rede="youtube", agendada=AGORA - timedelta(hours=1))

    ids = enfileira_vencidas(banco, JobQueue(banco), AGORA)

    assert perto in ids and antigo in ids  # vencida dentro da tolerância de 2 h (RN-07)
    assert longe not in ids
    assert _estado(banco, longe)[0] == AGENDADO


def test_rf08_handler_publica_e_grava_id(banco: Engine, tmp_path: Path) -> None:
    pid = _publicacao(
        banco, tmp_path, agendada=datetime.now(UTC) - timedelta(minutes=5), estado=ENFILEIRADA
    )
    adaptador = PublisherFalso()
    handler = criar_handler_publicacao(banco, {"tiktok": adaptador}, lambda rede: "tok-teste")

    handler(_ctx(banco, pid))

    assert _estado(banco, pid)[:2] == (PUBLICADO, "vid1")
    assert adaptador.chamadas == [("upload", "tok-teste", "private")]  # privado por padrão


def test_rn11_job_duplicado_nao_publica_de_novo(banco: Engine, tmp_path: Path) -> None:
    pid = _publicacao(banco, tmp_path, estado=PUBLICADO)
    adaptador = PublisherFalso()
    criar_handler_publicacao(banco, {"tiktok": adaptador}, lambda rede: "t")(_ctx(banco, pid))
    assert adaptador.chamadas == []


def test_rf27_sessao_de_upload_fica_na_publicacao(banco: Engine, tmp_path: Path) -> None:
    pid = _publicacao(banco, tmp_path, estado=ENFILEIRADA)
    adaptador = PublisherFalso(
        erro=TemporaryJobError("rede caiu"), sessao="https://upload.example/s1"
    )
    with pytest.raises(TemporaryJobError):
        criar_handler_publicacao(banco, {"tiktok": adaptador}, lambda rede: "t")(_ctx(banco, pid))
    assert _estado(banco, pid) == (ENFILEIRADA, None, "https://upload.example/s1")


def test_rf27_publicando_apos_queda_retoma_do_upload_url(banco: Engine, tmp_path: Path) -> None:
    """FC1-T04: job recuperado após queda com a publicação em `publicando` retoma a sessão."""
    from youchannel_engine.scheduler.dispatch import PUBLICANDO

    pid = _publicacao(banco, tmp_path, estado=PUBLICANDO)
    with Session(banco) as session:
        pub = session.get(Publication, pid)
        assert pub is not None
        pub.upload_url = "https://upload.example/s1"
        session.commit()
    adaptador = PublisherFalso()
    criar_handler_publicacao(banco, {"tiktok": adaptador}, lambda rede: "t")(_ctx(banco, pid))
    assert adaptador.sessoes_recebidas == ["https://upload.example/s1"]
    assert _estado(banco, pid)[0] == PUBLICADO


@pytest.mark.parametrize(
    ("erro", "estado_final"),
    [
        (QuotaExceededError("quota"), AGUARDANDO_QUOTA),
        (PublisherRejectedError("recusado"), FALHOU),
    ],
)
def test_erros_do_adaptador_mudam_o_estado(
    banco: Engine, tmp_path: Path, erro: Exception, estado_final: str
) -> None:
    pid = _publicacao(banco, tmp_path, estado=ENFILEIRADA)
    adaptador = PublisherFalso(erro=erro)
    with pytest.raises(type(erro)):
        criar_handler_publicacao(banco, {"tiktok": adaptador}, lambda rede: "t")(_ctx(banco, pid))
    assert _estado(banco, pid)[0] == estado_final


def test_rf14_historico_tentativas(banco: Engine, tmp_path: Path) -> None:
    """Cada envio gera uma tentativa: quota, erro temporário e, por fim, a publicação."""
    pid = _publicacao(
        banco, tmp_path, agendada=datetime.now(UTC) - timedelta(minutes=5), estado=ENFILEIRADA
    )
    cota = PublisherFalso(erro=QuotaExceededError("cota diária da rede"))
    with pytest.raises(QuotaExceededError):
        criar_handler_publicacao(banco, {"tiktok": cota}, lambda rede: "t")(_ctx(banco, pid))
    rede_caiu = PublisherFalso(erro=TemporaryJobError("rede caiu"))
    with pytest.raises(TemporaryJobError):
        criar_handler_publicacao(banco, {"tiktok": rede_caiu}, lambda rede: "t")(_ctx(banco, pid))
    criar_handler_publicacao(banco, {"tiktok": PublisherFalso()}, lambda rede: "t")(
        _ctx(banco, pid)
    )

    with Session(banco) as session:
        tentativas = session.scalars(
            select(PublicationAttempt)
            .where(PublicationAttempt.publication_id == pid)
            .order_by(PublicationAttempt.id)
        ).all()
    assert [(t.result, t.error_code) for t in tentativas] == [
        ("aguardando_quota", "quota"),
        ("erro_temporario", "temporario"),
        ("publicado", None),
    ]
    assert tentativas[0].error_message == "cota diária da rede"
    assert all(t.finished_at is not None and t.finished_at >= t.started_at for t in tentativas)


def test_rn06_erro_generico_do_adaptador_deixa_a_publicacao_falhou(
    banco: Engine, tmp_path: Path
) -> None:
    """R1-B7: OSError (rede, arquivo) não pode deixar a publicação presa em `publicando`."""
    pid = _publicacao(banco, tmp_path, estado=ENFILEIRADA)
    adaptador = PublisherFalso(erro=OSError("conexão reiniciada"))
    with pytest.raises(OSError):
        criar_handler_publicacao(banco, {"tiktok": adaptador}, lambda rede: "t")(_ctx(banco, pid))
    assert _estado(banco, pid)[0] == FALHOU


def test_rn06_erro_ao_obter_o_token_deixa_a_publicacao_falhou(
    banco: Engine, tmp_path: Path
) -> None:
    pid = _publicacao(banco, tmp_path, estado=ENFILEIRADA)

    def token_quebrado(conta: int) -> str:
        raise RuntimeError("cofre indisponível")

    with pytest.raises(RuntimeError):
        criar_handler_publicacao(banco, {"tiktok": PublisherFalso()}, token_quebrado)(
            _ctx(banco, pid)
        )
    assert _estado(banco, pid)[0] == FALHOU


def test_rn06_tentativas_esgotadas_deixam_a_publicacao_falhou(
    banco: Engine, tmp_path: Path
) -> None:
    """R1-L3: após a última retentativa o job falha e a publicação também (RF-16 avisa)."""
    pid = _publicacao(banco, tmp_path, estado=ENFILEIRADA)
    adaptador = PublisherFalso(erro=TemporaryJobError("rede caiu"))
    with pytest.raises(TemporaryJobError):
        criar_handler_publicacao(banco, {"tiktok": adaptador}, lambda rede: "t")(
            _ctx(banco, pid, tentativas=MAX_RETRIES)
        )
    assert _estado(banco, pid)[0] == FALHOU


def test_rn06_antes_do_limite_a_publicacao_segue_enfileirada(banco: Engine, tmp_path: Path) -> None:
    pid = _publicacao(banco, tmp_path, estado=ENFILEIRADA)
    adaptador = PublisherFalso(erro=TemporaryJobError("rede caiu"))
    with pytest.raises(TemporaryJobError):
        criar_handler_publicacao(banco, {"tiktok": adaptador}, lambda rede: "t")(
            _ctx(banco, pid, tentativas=MAX_RETRIES - 1)
        )
    assert _estado(banco, pid)[0] == ENFILEIRADA


def test_rn06_sem_token_a_publicacao_volta_a_enfileirada_fora_da_ultima_tentativa(
    banco: Engine, tmp_path: Path
) -> None:
    """Token ausente espera o reenvio enquanto o job ainda tem tentativas (FC1-T01)."""
    pid = _publicacao(banco, tmp_path, estado=ENFILEIRADA)

    def sem_token(conta: int) -> str:
        raise TemporaryJobError("sem token")

    with pytest.raises(TemporaryJobError):
        criar_handler_publicacao(banco, {"tiktok": PublisherFalso()}, sem_token)(
            _ctx(banco, pid, tentativas=1)
        )
    assert _estado(banco, pid)[0] == ENFILEIRADA


def test_fc2_t01_sem_token_na_ultima_tentativa_a_publicacao_falha(
    banco: Engine, tmp_path: Path
) -> None:
    """Token ausente em todas as tentativas: o job falha e a publicação vai a `falhou`
    (RN-06, RF-16), e não fica `enfileirada` sem job vivo."""
    pid = _publicacao(banco, tmp_path, estado=ENFILEIRADA)

    def sem_token(conta: int) -> str:
        raise TemporaryJobError("sem token")

    with pytest.raises(TemporaryJobError):
        criar_handler_publicacao(banco, {"tiktok": PublisherFalso()}, sem_token)(
            _ctx(banco, pid, tentativas=MAX_RETRIES)
        )
    assert _estado(banco, pid)[0] == FALHOU


class _PublisherQueGravaArquivo(PublisherFalso):
    def __init__(self) -> None:
        super().__init__()
        self.arquivos: list[Path] = []

    def upload(
        self,
        token: str,
        pedido: PedidoPublicacao,
        arquivo: Path,
        retomada: Retomada | None = None,
    ) -> ResultadoEnvio:
        self.arquivos.append(arquivo)
        return super().upload(token, pedido, arquivo, retomada)


def _refaz_edicao(engine: Engine, pid: int, etapas: dict[str, bool], novo: Path) -> None:
    """Simula a Revisão: troca etapas e o motor refaz a edição (derivado antigo some)."""
    with Session(engine) as session:
        pub = session.get(Publication, pid)
        assert pub is not None
        item = session.get(Item, pub.item_id)
        assert item is not None
        item.etapas = etapas
        antigo = session.get(Derivative, pub.derivative_id)
        assert antigo is not None
        antigo.kind = "reenquadrado"
        session.commit()
        session.delete(antigo)
        session.add(Derivative(item_id=item.id, kind="legendado", path=str(novo), params=None))
        session.commit()


def test_fc1_t17_publicacao_envia_o_derivado_final_apos_mudar_etapas(
    banco: Engine, tmp_path: Path
) -> None:
    pid = _publicacao(banco, tmp_path, estado=ENFILEIRADA)
    novo = tmp_path / "legendado-novo.mp4"
    novo.write_bytes(b"novo")
    _refaz_edicao(banco, pid, {"legendas": True, "reenquadramento": False, "corte": False}, novo)
    adaptador = _PublisherQueGravaArquivo()
    criar_handler_publicacao(banco, {"tiktok": adaptador}, lambda rede: "t")(_ctx(banco, pid))
    assert adaptador.arquivos == [novo]


def test_fc1_t17_etapas_desligadas_publicam_o_bruto(banco: Engine, tmp_path: Path) -> None:
    pid = _publicacao(banco, tmp_path, estado=ENFILEIRADA)
    novo = tmp_path / "legendado-novo.mp4"
    novo.write_bytes(b"novo")
    _refaz_edicao(banco, pid, {"legendas": False, "reenquadramento": False, "corte": False}, novo)
    adaptador = _PublisherQueGravaArquivo()
    criar_handler_publicacao(banco, {"tiktok": adaptador}, lambda rede: "t")(_ctx(banco, pid))
    assert adaptador.arquivos == [tmp_path / "bruto.mp4"]


class _PublisherQueEspera(PublisherFalso):
    """Segura o envio no `upload` até ser liberado, para sobrepor dois jobs."""

    def __init__(self) -> None:
        super().__init__()
        self.em_envio = threading.Event()
        self.liberar = threading.Event()

    def upload(
        self,
        token: str,
        pedido: PedidoPublicacao,
        arquivo: Path,
        retomada: Retomada | None = None,
    ) -> ResultadoEnvio:
        self.em_envio.set()
        assert self.liberar.wait(timeout=10)
        return super().upload(token, pedido, arquivo, retomada)


def test_fc1_t26_dois_jobs_publicar_concorrentes_nao_enviam_em_duplicidade(
    banco: Engine, tmp_path: Path
) -> None:
    """RN-11: com dois jobs `publicar` vivos da mesma publicação, só um envia ao adaptador."""
    pid = _publicacao(banco, tmp_path, estado=ENFILEIRADA)
    fila = JobQueue(banco)
    with Session(banco) as session:
        pub = session.get(Publication, pid)
        assert pub is not None
        item_id = pub.item_id
    payload = {"publication_id": pid, "atraso_s": 0}
    for _ in range(2):
        fila.enqueue(item_id, "publicar", payload, now=AGORA)
    primeiro = fila.claim_next(now=AGORA)
    segundo = fila.claim_next(now=AGORA)
    assert primeiro is not None and segundo is not None and primeiro.id != segundo.id

    def contexto(job: object) -> JobContext:
        return JobContext(
            job_id=job.id,  # type: ignore[attr-defined]
            item_id=item_id,
            kind="publicar",
            attempts=1,
            payload=payload,
            _queue=fila,
        )

    adaptador = _PublisherQueEspera()
    handler = criar_handler_publicacao(banco, {"tiktok": adaptador}, lambda rede: "t")
    erros: list[BaseException] = []

    def roda_primeiro() -> None:
        try:
            handler(contexto(primeiro))
        except BaseException as erro:  # noqa: BLE001
            erros.append(erro)

    fio = threading.Thread(target=roda_primeiro)
    fio.start()
    try:
        assert adaptador.em_envio.wait(timeout=10)
        # O primeiro job está no meio do envio; o segundo chega e não pode enviar de novo.
        handler(contexto(segundo))
    finally:
        adaptador.liberar.set()
        fio.join(timeout=10)

    assert erros == []
    assert adaptador.chamadas == [("upload", "t", "private")]
    assert _estado(banco, pid)[:2] == (PUBLICADO, "vid1")


class _FilaQueReagendaNoMeio(JobQueue):
    """Injeta o reagendamento do usuário entre a leitura e a gravação do tique (FC2-T08)."""

    def __init__(self, engine: Engine, publicacao_id: int, novo_horario: datetime) -> None:
        super().__init__(engine)
        self._engine_db = engine
        self._publicacao_id = publicacao_id
        self._novo_horario = novo_horario

    def enqueue(self, *args, **kwargs) -> int:  # type: ignore[no-untyped-def]
        with Session(self._engine_db) as session:
            pub = session.get(Publication, self._publicacao_id)
            assert pub is not None
            pub.scheduled_for = self._novo_horario
            session.commit()
        return super().enqueue(*args, **kwargs)


def test_fc2_t08_reagendar_no_meio_do_tique_nao_e_sobrescrito(
    banco: Engine, tmp_path: Path
) -> None:
    pid = _publicacao(banco, tmp_path, agendada=AGORA - timedelta(minutes=5))
    novo = AGORA + timedelta(days=2)
    fila = _FilaQueReagendaNoMeio(banco, pid, novo)

    assert enfileira_vencidas(banco, fila, AGORA) == []

    assert _estado(banco, pid)[0] == AGENDADO  # o tique não derruba o reagendamento
    with Session(banco) as session:
        pub = session.get(Publication, pid)
        assert pub is not None
        assert pub.scheduled_for == novo
        jobs = session.scalars(select(Job)).all()
    assert all(j.state == "cancelado" for j in jobs)  # nenhum job vivo no horário antigo


def test_fc2_t11_visibilidade_configurada_vale_no_agendado_e_no_imediato(
    banco: Engine, tmp_path: Path
) -> None:
    from youchannel_engine import settings_store

    settings_store.gravar(banco, {"youtube_visibility": "unlisted"})
    imediata = _publicacao(banco, tmp_path, rede="youtube", estado=ENFILEIRADA)
    futura = datetime.now(UTC) - timedelta(minutes=1)  # horário já chegado (FC3-T09)
    agendada = _publicacao(banco, tmp_path, rede="youtube", agendada=futura, estado=ENFILEIRADA)
    adaptador = PublisherFalso()
    handler = criar_handler_publicacao(banco, {"youtube": adaptador}, lambda rede: "t")
    handler(_ctx(banco, imediata))
    handler(_ctx(banco, agendada))
    # FC2-T12: fora de `public` não há agendamento nativo; os dois caminhos fazem upload.
    assert adaptador.chamadas == [("upload", "t", "unlisted"), ("upload", "t", "unlisted")]


@pytest.mark.parametrize("visibilidade", ["unlisted", "private"])
def test_fc2_t12_fora_de_public_o_youtube_publica_no_horario_sem_publish_at(
    banco: Engine, tmp_path: Path, visibilidade: str
) -> None:
    from youchannel_engine import settings_store

    settings_store.gravar(banco, {"youtube_visibility": visibilidade})
    perto = _publicacao(banco, tmp_path, rede="youtube", agendada=AGORA + timedelta(hours=10))
    # Antes do horário: não antecipa (sem agendamento nativo).
    assert enfileira_vencidas(banco, JobQueue(banco), AGORA) == []
    assert _estado(banco, perto)[0] == AGENDADO
    # No horário: enfileira.
    assert enfileira_vencidas(banco, JobQueue(banco), AGORA + timedelta(hours=10)) == [perto]
    # O handler envia na hora (upload, sem `publishAt`) com a visibilidade configurada; o job
    # roda com o horário já chegado (antes dele o handler devolve a `agendado`, FC3-T09).
    with Session(banco) as session:
        pub = session.get(Publication, perto)
        assert pub is not None
        pub.scheduled_for = datetime.now(UTC) - timedelta(minutes=1)
        session.commit()
    adaptador = PublisherFalso()
    criar_handler_publicacao(banco, {"youtube": adaptador}, lambda rede: "t")(_ctx(banco, perto))
    assert adaptador.chamadas == [("upload", "t", visibilidade)]


@pytest.mark.parametrize("visibilidade", ["unlisted", "private"])
def test_fc3_t09_visibilidade_nao_publica_devolve_envio_antecipado_a_agendado(
    banco: Engine, tmp_path: Path, visibilidade: str
) -> None:
    from youchannel_engine import settings_store

    settings_store.gravar(banco, {"youtube_visibility": "public"})
    futura = datetime.now(UTC) + timedelta(hours=3)
    pub_id = _publicacao(banco, tmp_path, rede="youtube", agendada=futura, estado=ENFILEIRADA)
    # A visibilidade muda depois de o envio antecipado (nativo) ser enfileirado.
    settings_store.gravar(banco, {"youtube_visibility": visibilidade})
    adaptador = PublisherFalso()
    criar_handler_publicacao(banco, {"youtube": adaptador}, lambda rede: "t")(_ctx(banco, pub_id))
    assert adaptador.chamadas == []  # nada sai antes do horário
    assert _estado(banco, pub_id)[0] == AGENDADO


def test_fc2_t12_public_mantem_o_agendamento_nativo(banco: Engine, tmp_path: Path) -> None:
    from youchannel_engine import settings_store

    settings_store.gravar(banco, {"youtube_visibility": "public"})
    perto = _publicacao(banco, tmp_path, rede="youtube", agendada=AGORA + timedelta(hours=10))
    assert enfileira_vencidas(banco, JobQueue(banco), AGORA) == [perto]
    with Session(banco) as session:
        pub = session.get(Publication, perto)
        assert pub is not None
        pub.scheduled_for = datetime.now(UTC) + timedelta(hours=3)
        pub.state = ENFILEIRADA
        session.commit()
    adaptador = PublisherFalso()
    criar_handler_publicacao(banco, {"youtube": adaptador}, lambda rede: "t")(_ctx(banco, perto))
    assert adaptador.chamadas == [("schedule", "t", "public")]


def test_fc2_t11_visibilidade_padrao_e_publica_e_so_vale_para_o_youtube(
    banco: Engine, tmp_path: Path
) -> None:
    from youchannel_engine import settings_store

    assert settings_store.valor(banco, "youtube_visibility") == "public"
    with pytest.raises(ValueError):
        settings_store.valida("youtube_visibility", "publico")
    settings_store.gravar(banco, {"youtube_visibility": "unlisted"})
    pid = _publicacao(banco, tmp_path, rede="tiktok", estado=ENFILEIRADA)
    adaptador = PublisherFalso()
    criar_handler_publicacao(banco, {"tiktok": adaptador}, lambda rede: "t")(_ctx(banco, pid))
    assert adaptador.chamadas == [("upload", "t", "private")]


def test_fc3_t11_youtube_nativo_vencido_alem_de_2h_vai_a_atrasado(
    banco: Engine, tmp_path: Path
) -> None:
    from youchannel_engine import settings_store

    settings_store.gravar(banco, {"youtube_visibility": "public"})
    velha = _publicacao(banco, tmp_path, rede="youtube", agendada=AGORA - timedelta(hours=5))
    assert enfileira_vencidas(banco, JobQueue(banco), AGORA) == []
    assert _estado(banco, velha)[0] == ATRASADO


def test_fc3_t11_handler_nativo_enfileirado_e_vencido_alem_de_2h_nao_publica(
    banco: Engine, tmp_path: Path
) -> None:
    from youchannel_engine import settings_store

    settings_store.gravar(banco, {"youtube_visibility": "public"})
    antiga = datetime.now(UTC) - timedelta(hours=5)
    pid = _publicacao(banco, tmp_path, rede="youtube", agendada=antiga, estado=ENFILEIRADA)
    adaptador = PublisherFalso()
    criar_handler_publicacao(banco, {"youtube": adaptador}, lambda rede: "t")(_ctx(banco, pid))
    assert adaptador.chamadas == []
    assert _estado(banco, pid)[0] == ATRASADO


def test_fc3_t08_edicao_em_andamento_adia_o_envio_sem_enviar_derivado_parcial(
    banco: Engine, tmp_path: Path
) -> None:
    pid = _publicacao(banco, tmp_path, estado=ENFILEIRADA)
    with Session(banco) as session:
        pub = session.get(Publication, pid)
        assert pub is not None
        item_id = pub.item_id
    JobQueue(banco).enqueue(item_id, "legendar", {"so_edicao": True})
    adaptador = _PublisherQueGravaArquivo()
    handler = criar_handler_publicacao(banco, {"tiktok": adaptador}, lambda rede: "t")

    with pytest.raises(QuotaExceededError):
        handler(_ctx(banco, pid))

    assert adaptador.arquivos == []
    assert _estado(banco, pid)[0] == ENFILEIRADA  # segue na fila, sem mudar de estado

    with Session(banco) as session:  # a edição termina: o envio segue com o derivado final
        for job in session.scalars(select(Job).where(Job.kind == "legendar")):
            job.state = "concluido"
        session.commit()
    handler(_ctx(banco, pid))
    assert len(adaptador.arquivos) == 1


@pytest.mark.parametrize("estado", [ENFILEIRADA, AGUARDANDO_QUOTA])
def test_fc4_t01_handler_sem_nativo_vencido_alem_de_2h_nao_publica(
    banco: Engine, tmp_path: Path, estado: str
) -> None:
    antiga = datetime.now(UTC) - timedelta(hours=5)
    pid = _publicacao(banco, tmp_path, rede="tiktok", agendada=antiga, estado=estado)
    adaptador = PublisherFalso()
    criar_handler_publicacao(banco, {"tiktok": adaptador}, lambda rede: "t")(_ctx(banco, pid))
    assert adaptador.chamadas == []
    assert _estado(banco, pid)[0] == ATRASADO


def test_fc4_t03_recusa_no_processamento_apaga_o_id_e_a_repeticao_reenvia(
    banco: Engine, tmp_path: Path
) -> None:
    pid = _publicacao(banco, tmp_path, rede="tiktok", estado=ENFILEIRADA)
    with Session(banco) as session:
        session.execute(update(Publication).where(Publication.id == pid).values(external_id="pub1"))
        session.commit()

    class _RecusaNoProcessamento(PublisherFalso):
        def upload(
            self,
            token: str,
            pedido: PedidoPublicacao,
            arquivo: Path,
            retomada: Retomada | None = None,
        ) -> ResultadoEnvio:
            assert retomada is not None
            self.video_recebido = retomada.video_id
            if retomada.video_id is not None:
                retomada.ao_descartar_video()
                raise PublisherRejectedError("o TikTok não publicou o vídeo")
            return super().upload(token, pedido, arquivo, retomada)

    adaptador = _RecusaNoProcessamento()
    handler = criar_handler_publicacao(banco, {"tiktok": adaptador}, lambda rede: "t")
    with pytest.raises(PublisherRejectedError):
        handler(_ctx(banco, pid))
    with Session(banco) as session:
        publicacao = session.get(Publication, pid)
        assert publicacao is not None
        assert publicacao.state == FALHOU
        assert publicacao.external_id is None
        publicacao.state = ENFILEIRADA  # "Repetir"
        session.commit()
    handler(_ctx(banco, pid))
    assert adaptador.video_recebido is None
    assert _estado(banco, pid)[0] == PUBLICADO


@pytest.mark.parametrize("estado", [ENFILEIRADA, AGENDADO, AGUARDANDO_QUOTA])
def test_fc4_t05_handler_com_conta_desconectada_vai_a_requer_acao_sem_publicar(
    banco: Engine, tmp_path: Path, estado: str
) -> None:
    """R4-A4 (D4-1): conta desconectada não publica; a publicação vai a `requer_acao`."""
    pid = _publicacao(
        banco, tmp_path, agendada=datetime.now(UTC) - timedelta(minutes=1), estado=estado
    )
    with Session(banco) as session:
        conta = session.scalars(select(Account)).one()
        conta.state = "desconectada"
        session.commit()
    adaptador = PublisherFalso()
    tokens: list[int] = []

    def token_de(conta_id: int) -> str:
        tokens.append(conta_id)
        return "token-em-memoria"

    criar_handler_publicacao(banco, {"tiktok": adaptador}, token_de)(_ctx(banco, pid))

    assert adaptador.chamadas == []
    assert tokens == []
    assert _estado(banco, pid)[0] == "requer_acao"


def test_r5_b1_publicando_apos_queda_com_conta_desconectada_vai_a_requer_acao(
    banco: Engine, tmp_path: Path
) -> None:
    """R5-B1: `publicando` resto de queda, com a conta desconectada, não fica preso."""
    pid = _publicacao(banco, tmp_path, estado="publicando")
    with Session(banco) as session:
        conta = session.scalars(select(Account)).one()
        conta.state = "desconectada"
        session.commit()
    adaptador = PublisherFalso()
    criar_handler_publicacao(banco, {"tiktok": adaptador}, lambda conta_id: "t")(_ctx(banco, pid))

    assert adaptador.chamadas == []
    assert _estado(banco, pid)[0] == "requer_acao"


def test_r5_b5_handler_com_conta_requer_acao_nao_publica_e_vai_a_requer_acao(
    banco: Engine, tmp_path: Path
) -> None:
    """R5-B5: conta marcada `requer_acao` (token revogado) não publica nem gasta tentativas."""
    pid = _publicacao(
        banco, tmp_path, agendada=datetime.now(UTC) - timedelta(minutes=1), estado="enfileirada"
    )
    with Session(banco) as session:
        session.scalars(select(Account)).one().state = "requer_acao"
        session.commit()
    adaptador = PublisherFalso()

    criar_handler_publicacao(banco, {"tiktok": adaptador}, lambda _c: "tok")(_ctx(banco, pid))

    assert adaptador.chamadas == []
    assert _estado(banco, pid)[0] == "requer_acao"


@pytest.mark.parametrize(
    ("rede", "estado", "estado_apos_mudanca"),
    [
        ("tiktok", ENFILEIRADA, AGENDADO),
        ("tiktok", AGUARDANDO_QUOTA, AGENDADO),
        ("tiktok", ENFILEIRADA, ENFILEIRADA),
        ("youtube", ENFILEIRADA, AGENDADO),
    ],
)
def test_r6_2_reagendar_durante_o_handler_nao_envia_no_horario_antigo(
    banco: Engine,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    rede: str,
    estado: str,
    estado_apos_mudanca: str,
) -> None:
    """R6-2: horário mudado entre a checagem e a transição para `publicando` não envia."""
    settings_store.gravar(banco, {"youtube_visibility": "public"})
    pid = _publicacao(
        banco,
        tmp_path,
        rede=rede,
        agendada=datetime.now(UTC) - timedelta(minutes=1),
        estado=estado,
    )
    novo_horario = datetime.now(UTC) + timedelta(days=3)

    def reagenda_no_meio(engine: Engine, item_id: int) -> bool:
        with Session(engine) as session:
            session.execute(
                update(Publication)
                .where(Publication.id == pid)
                .values(state=estado_apos_mudanca, scheduled_for=novo_horario)
            )
            session.commit()
        return False

    monkeypatch.setattr(dispatch, "_edicao_pendente", reagenda_no_meio)
    adaptador = PublisherFalso()

    criar_handler_publicacao(banco, {rede: adaptador}, lambda _c: "tok")(_ctx(banco, pid))

    assert adaptador.chamadas == []
    assert _estado(banco, pid)[0] == AGENDADO
    with Session(banco) as session:
        assert session.scalars(select(PublicationAttempt)).all() == []


@pytest.mark.parametrize("sessao", [None, "https://upload.example/s1"])
def test_r10_15_publicando_sem_confirmacao_alem_de_2h_vai_a_atrasado(
    banco: Engine, tmp_path: Path, sessao: str | None
) -> None:
    """R10-15, RN-07: queda no meio do envio e reabertura tardia não retoma o envio."""
    pid = _publicacao(
        banco, tmp_path, agendada=datetime.now(UTC) - timedelta(hours=3), estado="publicando"
    )
    with Session(banco) as session:
        session.execute(update(Publication).where(Publication.id == pid).values(upload_url=sessao))
        session.commit()
    adaptador = PublisherFalso()

    criar_handler_publicacao(banco, {"tiktok": adaptador}, lambda _c: "t")(_ctx(banco, pid))

    assert adaptador.chamadas == []
    assert _estado(banco, pid) == (ATRASADO, None, sessao)  # a sessão fica para a conferência


def test_r10_15_publicando_com_envio_confirmado_alem_de_2h_nao_vai_a_atrasado(
    banco: Engine, tmp_path: Path
) -> None:
    """R10-15: com o ID da rede gravado o envio já aconteceu; só falta concluir."""
    pid = _publicacao(
        banco, tmp_path, agendada=datetime.now(UTC) - timedelta(hours=3), estado="publicando"
    )
    with Session(banco) as session:
        session.execute(update(Publication).where(Publication.id == pid).values(external_id="vid1"))
        session.commit()
    adaptador = PublisherFalso()

    criar_handler_publicacao(banco, {"tiktok": adaptador}, lambda _c: "t")(_ctx(banco, pid))

    assert _estado(banco, pid)[0] == PUBLICADO


def test_r10_15_publicando_com_outro_job_em_execucao_nao_muda(
    banco: Engine, tmp_path: Path
) -> None:
    """R10-15: envio vivo em outro job não é resto de queda; a RN-07 não o interrompe."""
    pid = _publicacao(
        banco, tmp_path, agendada=datetime.now(UTC) - timedelta(hours=3), estado="publicando"
    )
    ctx = _ctx(banco, pid)
    with Session(banco) as session:
        session.add(
            Job(
                id=ctx.job_id + 1,
                item_id=ctx.item_id,
                kind="publicar",
                payload={"publication_id": pid},
                state="em_execucao",
            )
        )
        session.commit()
    adaptador = PublisherFalso()

    criar_handler_publicacao(banco, {"tiktok": adaptador}, lambda _c: "t")(ctx)

    assert adaptador.chamadas == []
    assert _estado(banco, pid)[0] == "publicando"


@pytest.mark.parametrize("estado", [ENFILEIRADA, FALHOU])
def test_r11_2_envio_confirmado_alem_de_2h_nao_vai_a_atrasado(
    banco: Engine, tmp_path: Path, estado: str
) -> None:
    """R11-2: "TikTok ainda processa" deixa a publicação fora de `publicando` com o ID gravado."""
    pid = _publicacao(
        banco, tmp_path, agendada=datetime.now(UTC) - timedelta(hours=3), estado=estado
    )
    with Session(banco) as session:
        session.execute(update(Publication).where(Publication.id == pid).values(external_id="vid1"))
        session.commit()
    adaptador = PublisherFalso()

    criar_handler_publicacao(banco, {"tiktok": adaptador}, lambda _c: "t")(_ctx(banco, pid))

    assert [chamada[0] for chamada in adaptador.chamadas] == ["upload"]  # consulta a rede
    assert _estado(banco, pid)[0] == PUBLICADO


@pytest.mark.parametrize("estado", [ENFILEIRADA, FALHOU])
def test_r11_2_sem_envio_confirmado_alem_de_2h_continua_indo_a_atrasado(
    banco: Engine, tmp_path: Path, estado: str
) -> None:
    """R11-2, RN-07: sem o ID da rede a tolerância de 2 h continua valendo."""
    pid = _publicacao(
        banco, tmp_path, agendada=datetime.now(UTC) - timedelta(hours=3), estado=estado
    )
    adaptador = PublisherFalso()

    criar_handler_publicacao(banco, {"tiktok": adaptador}, lambda _c: "t")(_ctx(banco, pid))

    assert adaptador.chamadas == []
    assert _estado(banco, pid)[0] == ATRASADO


@pytest.mark.parametrize("rede", ["tiktok", "youtube"])
def test_r12_1_tique_nao_atrasa_publicacao_ja_recebida_pela_rede(
    banco: Engine, tmp_path: Path, rede: str
) -> None:
    """R12-1, RN-07: com o ID da rede o tique enfileira para concluir, em vez de atrasar."""
    pid = _publicacao(banco, tmp_path, rede=rede, agendada=AGORA - timedelta(hours=3))
    with Session(banco) as session:
        session.execute(update(Publication).where(Publication.id == pid).values(external_id="vid1"))
        session.commit()

    assert enfileira_vencidas(banco, JobQueue(banco), AGORA) == [pid]

    assert _estado(banco, pid)[0] == ENFILEIRADA
    [job] = _jobs(banco)
    assert job.payload == {"publication_id": pid, "atraso_s": 3 * 3600}


def test_r12_1_tique_sem_id_da_rede_continua_atrasando(banco: Engine, tmp_path: Path) -> None:
    """R12-1, RN-07: sem o ID da rede o atraso acima de 2 h segue indo a `atrasado`."""
    pid = _publicacao(banco, tmp_path, agendada=AGORA - timedelta(hours=3))

    assert enfileira_vencidas(banco, JobQueue(banco), AGORA) == []

    assert _estado(banco, pid)[0] == ATRASADO
    assert _jobs(banco) == []
