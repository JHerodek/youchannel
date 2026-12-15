"""Job `metadados` com a fila e o banco reais e um LLM falso (RF-04, RN-14)."""

from __future__ import annotations

import json
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path

import pytest
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from youchannel_engine.db.models import Base, Item, ItemMetadata, Setting, Transcript
from youchannel_engine.db.session import create_sqlite_engine
from youchannel_engine.jobs.errors import TemporaryJobError
from youchannel_engine.jobs.worker import JobContext
from youchannel_engine.pipeline.metadata.handler import (
    SETTING_METADATA_LANGUAGE,
    criar_handler_metadados,
)
from youchannel_engine.pipeline.metadata.types import InvalidLLMOutputError


class LLMFalso:
    """Responde por rede e registra o que foi enviado. Nenhuma rede real é chamada."""

    def __init__(self, respostas: list[str] | None = None) -> None:
        self.enviados: list[tuple[str, str]] = []
        self._respostas = respostas

    def complete(self, system: str, user: str) -> str:
        self.enviados.append((system, user))
        if self._respostas is not None:
            return self._respostas.pop(0)
        rede = "YouTube" if "youtube" in system.lower() else "TikTok"
        return json.dumps(
            {
                "title": f"Título {rede}",
                "description": f"Descrição para {rede}",
                "hashtags": ["#teste"],
                "tags": ["teste"],
            }
        )


@pytest.fixture
def banco(tmp_path: Path) -> Iterator[Engine]:
    engine = create_sqlite_engine(tmp_path / "t.db")
    Base.metadata.create_all(engine)
    agora = datetime.now(UTC)
    with Session(engine) as session:
        session.add(
            Item(
                source_path=str(tmp_path / "bruto.mp4"),
                file_hash="a" * 64,
                state="transcrito",
                warnings=[],
                created_at=agora,
            )
        )
        session.flush()
        item_id = session.query(Item.id).scalar()
        session.add(
            Transcript(
                item_id=item_id, language="pt", text=TRANSCRICAO, segments=[], created_at=agora
            )
        )
        session.commit()
    yield engine
    engine.dispose()


TRANSCRICAO = "Um teste de transcrição em português."


def _ctx(engine: Engine, redes: list[str], job_id: int = 1) -> JobContext:
    with Session(engine) as session:
        item_id = session.query(Item.id).scalar()
    return JobContext(
        job_id=job_id,
        item_id=item_id,
        kind="metadados",
        attempts=1,
        payload={"networks": redes},
        _queue=_FilaFalsa(),  # type: ignore[arg-type]
    )


class _FilaFalsa:
    def mark_progress(self, job_id: int, progresso: int) -> None:
        return None

    def save_result(self, job_id: int, resultado: dict[str, object]) -> None:
        return None


def test_rf04_metadados_por_rede(banco: Engine) -> None:
    llm = LLMFalso()
    handler = criar_handler_metadados(banco, lambda: llm)

    handler(_ctx(banco, ["youtube", "tiktok"]))

    with Session(banco) as session:
        linhas = {m.network: m for m in session.query(ItemMetadata).all()}
    assert set(linhas) == {"youtube", "tiktok"}
    assert linhas["youtube"].title == "Título YouTube"
    assert linhas["tiktok"].hashtags == ["#teste"]
    assert len(llm.enviados) == 2


def test_rf04_idioma_da_transcricao_salvo_o_configurado(banco: Engine) -> None:
    with Session(banco) as session:
        session.add(Setting(key=SETTING_METADATA_LANGUAGE, value="en"))
        session.commit()
    llm = LLMFalso()
    criar_handler_metadados(banco, lambda: llm)(_ctx(banco, ["youtube"]))
    assert all("'en'" in system for system, _ in llm.enviados)


def test_rf04_retentativa_substitui_os_metadados(banco: Engine) -> None:
    handler = criar_handler_metadados(banco, LLMFalso)
    handler(_ctx(banco, ["youtube"]))
    handler(_ctx(banco, ["youtube"]))
    with Session(banco) as session:
        assert session.query(ItemMetadata).count() == 1


def test_rf04_resposta_invalida_do_llm_e_temporaria(banco: Engine) -> None:
    llm = LLMFalso(respostas=["isto não é json"])
    handler = criar_handler_metadados(banco, lambda: llm)
    with pytest.raises(TemporaryJobError):
        handler(_ctx(banco, ["youtube"]))


def test_rf04_redes_desconhecidas_falham_de_vez(banco: Engine) -> None:
    handler = criar_handler_metadados(banco, LLMFalso)
    with pytest.raises(ValueError, match="redes desconhecidas"):
        handler(_ctx(banco, ["myspace"]))


def test_rf04_item_sem_transcricao_falha(banco: Engine) -> None:
    with Session(banco) as session:
        session.query(Transcript).delete()
        session.commit()
    with pytest.raises(ValueError, match="sem transcrição"):
        criar_handler_metadados(banco, LLMFalso)(_ctx(banco, ["youtube"]))


def test_rf04_formato_invalido_e_erro_de_valor() -> None:
    from youchannel_engine.pipeline.metadata.generate import interpreta_resposta

    with pytest.raises(InvalidLLMOutputError):
        interpreta_resposta(
            json.dumps({"title": "", "description": "x", "hashtags": [], "tags": []})
        )


def test_rn04_handler_ajusta_e_marca_a_revisao(banco: Engine) -> None:
    longo = json.dumps({"title": "t" * 150, "description": "d", "hashtags": ["#a"], "tags": ["ok"]})
    llm = LLMFalso(respostas=[longo, longo])
    criar_handler_metadados(banco, lambda: llm)(_ctx(banco, ["youtube", "tiktok"]))
    with Session(banco) as session:
        linhas = {m.network: m for m in session.query(ItemMetadata).all()}
    assert len(linhas["youtube"].title) == 100 and linhas["youtube"].adjusted
    assert len(linhas["tiktok"].title) == 150 and not linhas["tiktok"].adjusted
