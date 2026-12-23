"""Configurações do usuário (RF-22) na tabela `settings`, em chave-valor.

Só as chaves de `DEFAULTS` são gravadas. A chave do LLM não entra aqui (RN-08).
"""

from __future__ import annotations

from datetime import UTC, datetime, time, timedelta
from pathlib import Path
from uuid import uuid4
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from youchannel_engine.db.models import Appointment, Setting

TRANSCRIPTION_MODELS: tuple[str, ...] = ("tiny", "base", "small", "medium", "large-v3")
REVIEW_MODES: tuple[str, ...] = ("revisao", "automatico")
PROVEDORES_LLM: tuple[str, ...] = ("anthropic", "openai", "gemini")
LANGUAGE_AUTO = "auto"
DERIVADOS_DIRNAME = "derivados"
VISIBILIDADES_YOUTUBE: tuple[str, ...] = ("public", "unlisted", "private")

DEFAULTS: dict[str, str] = {
    "work_folder": "",
    "llm_provider": "anthropic",
    "llm_model": "",
    "transcription_model": "small",
    "transcription_language": LANGUAGE_AUTO,
    "metadata_language": LANGUAGE_AUTO,
    "timezone": "America/Sao_Paulo",
    "review_mode": "revisao",
    "start_with_windows": "true",
    # Corte de silêncios (RF-18): desligado por padrão até a tela de etapas (F4-T06).
    "silence_cut_enabled": "false",
    "silence_threshold_db": "-35",
    "silence_min_duration_s": "0.5",
    # Quadros e capa (RF-20): desligados por padrão até a tela de etapas (F4-T06).
    "thumbnails_enabled": "false",
    # Reenquadramento 9:16 (RF-19) e legendas (RF-17): desligados por padrão (F4-T06).
    "reframe_enabled": "false",
    "captions_enabled": "false",
    # Limpeza pós-publicação (RN-05, RF-21): guardada como "1"/"0", que é o que jobs/cleanup.py lê.
    "cleanup_enabled": "1",
    "cleanup_raw_to_trash": "0",
    # Visibilidade do vídeo no YouTube (R2-A8): a mesma no envio imediato e no agendado.
    # Padrão público: só com `public` o agendamento nativo do YouTube vale (FC2-T12).
    "youtube_visibility": "public",
}


# IDs OAuth por tela (FP-T03): o main usa estes valores quando não estão vazios.
CHAVES_DOS_IDS_OAUTH = (
    "oauth_google_client_id",
    "oauth_meta_app_id",
    "oauth_tiktok_client_key",
    "oauth_callback_url",
)


def _numero(valor: str, nome: str) -> float:
    try:
        return float(valor.strip().replace(",", "."))
    except ValueError as erro:
        raise ValueError(f"{nome} deve ser um número") from erro


def _exige_pasta_gravavel(pasta: Path) -> None:
    """RF-22: testa a escrita com um arquivo próprio, sem listar a pasta do usuário."""
    if not pasta.is_absolute():
        raise ValueError("a pasta de trabalho deve ser o caminho completo de uma pasta")
    if not pasta.is_dir():
        try:
            pasta.mkdir(parents=True)
        except OSError as erro:
            raise ValueError("o app não consegue criar a pasta de trabalho escolhida") from erro
    derivados = pasta / DERIVADOS_DIRNAME
    sonda = (derivados if derivados.exists() else pasta) / f".youchannel-{uuid4().hex}"
    try:
        sonda.touch(exist_ok=False)
        sonda.unlink()
    except OSError as erro:
        raise ValueError("o app não consegue gravar na pasta de trabalho escolhida") from erro


def pasta_de_derivados(engine: Engine, data_dir: Path) -> Path:
    """Onde gravar os derivados novos; os antigos ficam no caminho guardado no banco."""
    trabalho = valor(engine, "work_folder")
    return (Path(trabalho) if trabalho else data_dir) / DERIVADOS_DIRNAME


def valida(chave: str, valor: str) -> str:
    """Devolve o valor normalizado ou levanta ValueError com a mensagem para o usuário."""
    if chave == "work_folder":
        pasta = valor.strip()
        if pasta:
            _exige_pasta_gravavel(Path(pasta))
        return pasta
    if chave == "llm_model":
        return valor.strip()
    if chave == "llm_provider":
        if valor not in PROVEDORES_LLM:
            raise ValueError(f"provedor de LLM desconhecido: {valor!r}")
        return valor
    if chave == "transcription_model":
        if valor not in TRANSCRIPTION_MODELS:
            raise ValueError(f"modelo de transcrição desconhecido: {valor!r}")
        return valor
    if chave in ("transcription_language", "metadata_language"):
        normalizado = valor.strip().lower()
        if normalizado != LANGUAGE_AUTO and not (
            len(normalizado) in (2, 3) and normalizado.isalpha()
        ):
            raise ValueError("idioma deve ser 'auto' ou um código de idioma, como 'pt'")
        return normalizado
    if chave == "timezone":
        try:
            ZoneInfo(valor)
        except (ZoneInfoNotFoundError, ValueError) as erro:
            raise ValueError(f"fuso horário desconhecido: {valor!r}") from erro
        return valor
    if chave == "review_mode":
        if valor not in REVIEW_MODES:
            raise ValueError(f"modo desconhecido: {valor!r}")
        return valor
    if chave == "start_with_windows":
        if valor not in ("true", "false"):
            raise ValueError("valor booleano inválido")
        return valor
    if chave in (
        "silence_cut_enabled",
        "thumbnails_enabled",
        "reframe_enabled",
        "captions_enabled",
    ):
        if valor not in ("true", "false"):
            raise ValueError("valor booleano inválido")
        return valor
    if chave in ("cleanup_enabled", "cleanup_raw_to_trash"):
        if valor in ("1", "true"):
            return "1"
        if valor in ("0", "false"):
            return "0"
        raise ValueError("valor booleano inválido")
    if chave == "youtube_visibility":
        if valor not in VISIBILIDADES_YOUTUBE:
            raise ValueError(f"visibilidade do YouTube desconhecida: {valor!r}")
        return valor
    if chave in CHAVES_DOS_IDS_OAUTH:
        # IDs públicos dos apps nas redes (não são segredo). Vazio = usa o do build.
        ajustado = valor.strip()
        if len(ajustado) > 200:
            raise ValueError("ID OAuth muito longo (máximo 200 caracteres)")
        if chave == "oauth_callback_url" and ajustado and not ajustado.startswith("https://"):
            raise ValueError("a URL de callback precisa começar com https://")
        return ajustado
    if chave == "silence_threshold_db":
        limiar = _numero(valor, "limiar de silêncio")
        if not -90 <= limiar <= 0:
            raise ValueError("limiar de silêncio deve estar entre -90 e 0 dB")
        return f"{limiar:g}"
    if chave == "silence_min_duration_s":
        duracao = _numero(valor, "duração mínima do silêncio")
        if not 0.1 <= duracao <= 60:
            raise ValueError("duração mínima do silêncio deve estar entre 0,1 e 60 s")
        return f"{duracao:g}"
    raise ValueError(f"configuração não persistida: {chave!r}")


def ler(engine: Engine) -> dict[str, str]:
    """Todas as configurações persistidas, com o padrão para as que ainda não foram gravadas."""
    valores = dict(DEFAULTS)
    with Session(engine) as session:
        for linha in session.query(Setting).filter(Setting.key.in_(DEFAULTS)).all():
            valores[linha.key] = linha.value
    return valores


def valor(engine: Engine, chave: str) -> str:
    return ler(engine)[chave]


def gravar(engine: Engine, mudancas: dict[str, str]) -> dict[str, str]:
    """Valida tudo antes de gravar: se uma chave falhar, nada é gravado."""
    normalizadas = {chave: valida(chave, valor_) for chave, valor_ in mudancas.items()}
    with Session(engine) as session:
        if "timezone" in normalizadas:
            _mover_dia_inteiro(session, normalizadas["timezone"])
        for chave, valor_ in normalizadas.items():
            linha = session.get(Setting, chave)
            if linha is None:
                session.add(Setting(key=chave, value=valor_))
            else:
                linha.value = valor_
        session.commit()
    return ler(engine)


def _mover_dia_inteiro(session: Session, novo: str) -> None:
    """Mantém a data civil dos compromissos de dia inteiro no fuso novo (RN-09, RF-30).

    Roda na transação que grava o fuso. `updated_at` e o lembrete não mudam: o compromisso
    continua nos mesmos dias, então não é edição do usuário (RN-19) nem remarcação.
    """
    registro = session.get(Setting, "timezone")
    antigo = registro.value if registro is not None else DEFAULTS["timezone"]
    if antigo == novo:
        return
    zona_antiga, zona_nova = ZoneInfo(antigo), ZoneInfo(novo)
    consulta = select(Appointment).where(Appointment.all_day)
    for compromisso in session.scalars(consulta):
        primeiro = compromisso.starts_at.astimezone(zona_antiga).date()
        # O fim é a meia-noite seguinte: o último dia é o do instante anterior.
        ultimo = (compromisso.ends_at - timedelta(microseconds=1)).astimezone(zona_antiga).date()
        compromisso.starts_at = datetime.combine(primeiro, time(0), zona_nova).astimezone(UTC)
        compromisso.ends_at = datetime.combine(
            ultimo + timedelta(days=1), time(0), zona_nova
        ).astimezone(UTC)
