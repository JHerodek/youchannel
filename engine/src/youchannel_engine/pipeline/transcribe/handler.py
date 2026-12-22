"""Handler do job `transcrever`: transcreve o vídeo do item e grava a transcrição (RF-03)."""

from __future__ import annotations

from dataclasses import asdict
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import Engine, delete, update
from sqlalchemy.orm import Session

from youchannel_engine.db.models import Item, Setting, Transcript
from youchannel_engine.jobs.worker import Handler, JobContext
from youchannel_engine.pipeline.transcribe.types import SEM_FALA_MSG, Transcriber

ITEM_IMPORTADO = "importado"
ITEM_TRANSCRITO = "transcrito"
SETTING_LANGUAGE = "transcription_language"
LANGUAGE_AUTO = "auto"


def _language(engine: Engine) -> str | None:
    with Session(engine) as session:
        setting = session.get(Setting, SETTING_LANGUAGE)
    if setting is None or setting.value in ("", LANGUAGE_AUTO):
        return None
    return setting.value


def criar_handler_transcrever(engine: Engine, transcriber: Transcriber) -> Handler:
    def transcrever(ctx: JobContext) -> None:
        if ctx.item_id is None:
            raise ValueError("job transcrever sem item")
        with Session(engine) as session:
            item = session.get(Item, ctx.item_id)
            if item is None:
                raise LookupError(f"item {ctx.item_id} não existe")
            video = Path(item.source_path)
        ctx.report_progress(5)
        # Sem sessão aberta durante a transcrição: ela é longa e não deve segurar o SQLite.
        resultado = transcriber(video, _language(engine))
        segmentos = [asdict(segmento) for segmento in resultado.segments]
        texto = " ".join(s.text for s in resultado.segments if s.text)
        if not texto:
            # Sem áudio ou sem fala: não há o que gerar de metadados; a cadeia não segue.
            raise ValueError(SEM_FALA_MSG)
        with Session(engine) as session:
            # Idempotente: uma retentativa substitui a transcrição anterior.
            session.execute(delete(Transcript).where(Transcript.item_id == ctx.item_id))
            session.add(
                Transcript(
                    item_id=ctx.item_id,
                    language=resultado.language,
                    text=texto,
                    segments=segmentos,
                    created_at=datetime.now(UTC),
                )
            )
            # Condicional: um descarte feito durante a transcrição não é desfeito.
            session.execute(
                update(Item)
                .where(Item.id == ctx.item_id, Item.state == ITEM_IMPORTADO)
                .values(state=ITEM_TRANSCRITO)
            )
            session.commit()

    return transcrever
