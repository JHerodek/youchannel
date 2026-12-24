"""R7-2: edição que falha não deixa derivado truncado, e a publicação não o envia."""

from __future__ import annotations

import sys
from collections.abc import Callable, Iterator
from datetime import UTC, datetime
from pathlib import Path

import pytest
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from youchannel_engine.db.models import (
    Account,
    Base,
    Derivative,
    Item,
    ItemMetadata,
    Job,
    Publication,
    Transcript,
)
from youchannel_engine.db.session import create_sqlite_engine
from youchannel_engine.jobs.errors import TemporaryJobError
from youchannel_engine.jobs.queue import JobQueue, JobState
from youchannel_engine.jobs.worker import JobContext
from youchannel_engine.pipeline.edit import reframe
from youchannel_engine.pipeline.edit.handler_legendas import criar_handler_legendar
from youchannel_engine.pipeline.edit.silence import SilenceError, cortar_silencios
from youchannel_engine.publishers.base import PedidoPublicacao, ResultadoEnvio, Retomada
from youchannel_engine.scheduler.dispatch import (
    ENFILEIRADA,
    FALHOU,
    PUBLICADO,
    criar_handler_publicacao,
)

AGORA = datetime(2026, 12, 15, 12, 0, tzinfo=UTC)
BOM = b"derivado anterior valido"


def _ffmpeg_falso(pasta: Path, saida: int) -> str:
    """Grava parte do arquivo de saída (último argumento) e sai com o código `saida`.

    No Windows não há script sh: um `.cmd` chama o Python, que faz o mesmo trabalho.
    """
    if sys.platform == "win32":
        ajudante = pasta / f"ffmpeg-falso-{saida}.py"
        ajudante.write_text(
            "import pathlib, sys\n"
            "pathlib.Path(sys.argv[-1]).write_bytes(b'parcial')\n"
            f"sys.exit({saida})\n",
            encoding="utf-8",
        )
        script = pasta / f"ffmpeg-falso-{saida}.cmd"
        script.write_text(f'@echo off\r\n"{sys.executable}" "{ajudante}" %*\r\n', encoding="utf-8")
        return str(script)
    script = pasta / f"ffmpeg-falso-{saida}"
    script.write_text(
        f'#!/bin/sh\nfor a; do ultimo=$a; done\nprintf parcial > "$ultimo"\nexit {saida}\n'
    )
    script.chmod(0o755)
    return str(script)


def _cortar(origem: Path, destino: Path, ffmpeg: str) -> None:
    cortar_silencios(origem, [(0.0, 1.0)], destino, True, ffmpeg)


def _reenquadrar(origem: Path, destino: Path, ffmpeg: str) -> None:
    reframe.reenquadrar(origem, destino, ffmpeg)


@pytest.mark.parametrize("etapa", [_cortar, _reenquadrar])
def test_r7_2_falha_do_ffmpeg_mantem_o_arquivo_anterior(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    etapa: Callable[[Path, Path, str], None],
) -> None:
    monkeypatch.setattr(reframe, "le_cabecalho", lambda *_: reframe.Cabecalho(1.0, 640, 360, True))
    monkeypatch.setattr(reframe, "_amostra_rostos", lambda *_: [(0.0, 0.5)])
    pasta = tmp_path / "derivados"
    pasta.mkdir()
    destino = pasta / "item-1-saida.mp4"
    destino.write_bytes(BOM)

    with pytest.raises(SilenceError):
        etapa(tmp_path / "bruto.mp4", destino, _ffmpeg_falso(tmp_path, 1))

    assert destino.read_bytes() == BOM
    assert list(pasta.iterdir()) == [destino]

    etapa(tmp_path / "bruto.mp4", destino, _ffmpeg_falso(tmp_path, 0))

    assert destino.read_bytes() == b"parcial"
    assert list(pasta.iterdir()) == [destino]


class _Publicador:
    network = "tiktok"

    def __init__(self) -> None:
        self.arquivos: list[Path] = []

    def upload(
        self,
        token: str,
        pedido: PedidoPublicacao,
        arquivo: Path,
        retomada: Retomada | None = None,
    ) -> ResultadoEnvio:
        self.arquivos.append(arquivo)
        return ResultadoEnvio("vid1")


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


def _semeia(engine: Engine, pasta: Path) -> tuple[int, int, Path]:
    """Item aprovado e agendado com derivado legendado bom. Devolve (item, publicação, arquivo)."""
    pasta.mkdir(exist_ok=True)
    with Session(engine) as session:
        item = Item(
            source_path=str(pasta / "bruto.mp4"),
            file_hash="c" * 64,
            state="aprovado",
            warnings=[],
            etapas={"corte": False, "reenquadramento": False, "legendas": True},
            created_at=AGORA,
        )
        conta = Account(
            network="tiktok",
            display_name="c",
            external_id="id",
            state="conectada",
            created_at=AGORA,
        )
        session.add_all([item, conta])
        session.flush()
        arquivo = pasta / f"item-{item.id}-legendado.mp4"
        arquivo.write_bytes(BOM)
        derivado = Derivative(item_id=item.id, kind="legendado", path=str(arquivo))
        meta = ItemMetadata(
            item_id=item.id,
            network="tiktok",
            title="t",
            description="d",
            hashtags=[],
            tags=[],
            adjusted=False,
            created_at=AGORA,
        )
        transcricao = Transcript(
            item_id=item.id,
            language="pt",
            text="oi",
            segments=[{"start": 0.0, "end": 1.0, "text": "oi"}],
        )
        session.add_all([derivado, meta, transcricao])
        session.flush()
        publicacao = Publication(
            item_id=item.id,
            account_id=conta.id,
            derivative_id=derivado.id,
            metadata_id=meta.id,
            network="tiktok",
            state=ENFILEIRADA,
            created_at=AGORA,
            updated_at=AGORA,
        )
        session.add(publicacao)
        session.commit()
        return item.id, publicacao.id, arquivo


def _ctx(kind: str, item_id: int, pid: int) -> JobContext:
    return JobContext(
        job_id=99,
        item_id=item_id,
        kind=kind,
        attempts=1,
        payload={"publication_id": pid},
        _queue=_FilaFalsa(),  # type: ignore[arg-type]
    )


def _job(engine: Engine, item_id: int, kind: str, estado: str) -> None:
    job_id = JobQueue(engine).enqueue(item_id, kind, {"so_edicao": True})
    with Session(engine) as session:
        job = session.get(Job, job_id)
        assert job is not None
        job.state = estado
        session.commit()


def _estado(engine: Engine, pid: int) -> str:
    with Session(engine) as session:
        publicacao = session.get(Publication, pid)
        assert publicacao is not None
        return publicacao.state


@pytest.mark.parametrize("estado_do_job", [JobState.FALHOU, JobState.CANCELADO])
def test_r7_2_publicacao_nao_envia_apos_edicao_que_nao_terminou(
    banco: Engine, tmp_path: Path, estado_do_job: str
) -> None:
    pasta = tmp_path / "derivados"
    item_id, pid, arquivo = _semeia(banco, pasta)
    legendar = criar_handler_legendar(banco, pasta, _ffmpeg_falso(tmp_path, 1))
    with pytest.raises(TemporaryJobError):
        legendar(_ctx("legendar", item_id, pid))
    _job(banco, item_id, "legendar", estado_do_job)
    assert arquivo.read_bytes() == BOM
    adaptador = _Publicador()
    publicar = criar_handler_publicacao(banco, {"tiktok": adaptador}, lambda _: "t")  # type: ignore[dict-item]

    with pytest.raises(ValueError, match="edição"):
        publicar(_ctx("publicar", item_id, pid))

    assert adaptador.arquivos == []
    assert _estado(banco, pid) == FALHOU

    # A edição é refeita com sucesso: repetir a publicação envia o derivado.
    _job(banco, item_id, "legendar", JobState.CONCLUIDO)
    publicar(_ctx("publicar", item_id, pid))
    assert adaptador.arquivos == [arquivo]
    assert _estado(banco, pid) == PUBLICADO


def test_r7_2_falha_dos_quadros_nao_impede_a_publicacao(banco: Engine, tmp_path: Path) -> None:
    item_id, pid, arquivo = _semeia(banco, tmp_path / "derivados")
    _job(banco, item_id, "legendar", JobState.CONCLUIDO)
    _job(banco, item_id, "gerar_thumbnails", JobState.FALHOU)
    adaptador = _Publicador()

    criar_handler_publicacao(banco, {"tiktok": adaptador}, lambda _: "t")(  # type: ignore[dict-item]
        _ctx("publicar", item_id, pid)
    )

    assert adaptador.arquivos == [arquivo]
