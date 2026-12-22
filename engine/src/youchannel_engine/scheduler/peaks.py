"""Horários de pico (RF-11, RF-22, RN-16).

A tabela guarda uma hora por linha em `peak_hours` (dia da semana 0 = segunda, hora 0 a 23).
Uma janela [inicio, fim) é gravada como as horas inicio a fim - 1. A sugestão de RF-11 usa o
início da janela, no fuso do usuário. Cada padrão de `PADROES` tem fonte registrada (RN-16);
valor sem fonte não entra no padrão.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import Engine, delete, select
from sqlalchemy.orm import Session

from youchannel_engine.db.models import PeakHour, Setting

DIAS_DA_SEMANA: tuple[str, ...] = (
    "segunda",
    "terça",
    "quarta",
    "quinta",
    "sexta",
    "sábado",
    "domingo",
)
_PREFIXO_MARCA = "peaks_seeded:"
_DIAS_DE_BUSCA = 8


@dataclass(frozen=True)
class Fonte:
    """Estudo público de onde saiu um padrão (RN-16): título, link, período e trecho citado."""

    titulo: str
    url: str
    periodo: str
    trecho: str


@dataclass(frozen=True)
class Janela:
    """Intervalo de horas num dia da semana: [inicio, fim), com fim até 24."""

    dia: int
    inicio: int
    fim: int

    def __post_init__(self) -> None:
        if not 0 <= self.dia <= 6:
            raise ValueError(f"dia da semana fora de 0 a 6: {self.dia}")
        if not 0 <= self.inicio < self.fim <= 24:
            raise ValueError(f"janela inválida: {self.inicio} a {self.fim}")


_FONTE_INSTAGRAM = Fonte(
    titulo="Best times to post on Instagram (Sprout Social)",
    url="https://sproutsocial.com/insights/best-times-to-post-on-instagram/",
    periodo="27/11/2025 a 27/02/2026 (análise de 2026, horário local)",
    trecho=(
        "The best times to post on Instagram are Mondays 2–4 p.m., Tuesdays 1–7 p.m., "
        "Wednesdays 12–9 p.m. and Thursdays 12–2 p.m."
    ),
)
_FONTE_TIKTOK = Fonte(
    titulo="Best times to post on TikTok (Sprout Social)",
    url="https://sproutsocial.com/insights/best-times-to-post-on-tiktok/",
    periodo="27/11/2025 a 27/02/2026 (análise de 2026, horário local)",
    trecho=(
        "The overall best times to post on TikTok are Tuesdays through Thursdays "
        "between 2 p.m. and 6 p.m. Local Time."
    ),
)
_FONTE_YOUTUBE = Fonte(
    titulo="The Best Time to Post on YouTube (Buffer)",
    url="https://buffer.com/resources/best-time-to-post-on-youtube/",
    periodo="publicado em 24/07/2026; mediana de engajamento de 1,8 milhão de vídeos",
    trecho="The best time to post long-form videos on YouTube is Sunday at 10 a.m.",
)

# Padrões de RF-11, um conjunto de janelas e uma fonte por rede. Os valores são os que a fonte
# cita; a conversão de "1–7 p.m." para [13, 19) é só da notação.
PADROES: dict[str, tuple[Fonte, tuple[Janela, ...]]] = {
    "instagram": (
        _FONTE_INSTAGRAM,
        (
            Janela(dia=0, inicio=14, fim=16),
            Janela(dia=1, inicio=13, fim=19),
            Janela(dia=2, inicio=12, fim=21),
            Janela(dia=3, inicio=12, fim=14),
        ),
    ),
    "tiktok": (
        _FONTE_TIKTOK,
        (
            Janela(dia=1, inicio=14, fim=18),
            Janela(dia=2, inicio=14, fim=18),
            Janela(dia=3, inicio=14, fim=18),
        ),
    ),
    "youtube": (_FONTE_YOUTUBE, (Janela(dia=6, inicio=10, fim=11),)),
}
REDES_COM_PICO: tuple[str, ...] = tuple(PADROES)


def fonte_da_rede(rede: str) -> Fonte:
    return _padrao(rede)[0]


def _padrao(rede: str) -> tuple[Fonte, tuple[Janela, ...]]:
    if rede not in PADROES:
        raise LookupError(f"rede sem tabela de pico: {rede!r}")
    return PADROES[rede]


def janelas_para_horas(janelas: Iterable[Janela]) -> set[tuple[int, int]]:
    return {(janela.dia, hora) for janela in janelas for hora in range(janela.inicio, janela.fim)}


def horas_para_janelas(horas: Iterable[tuple[int, int]]) -> list[Janela]:
    """Agrupa horas seguidas do mesmo dia em janelas, em ordem de dia e de hora."""
    por_dia: dict[int, list[int]] = {}
    for dia, hora in horas:
        por_dia.setdefault(dia, []).append(hora)
    janelas: list[Janela] = []
    for dia in sorted(por_dia):
        atual: list[int] = []
        for hora in sorted(por_dia[dia]):
            if atual and hora != atual[-1] + 1:
                janelas.append(Janela(dia=dia, inicio=atual[0], fim=atual[-1] + 1))
                atual = []
            atual.append(hora)
        if atual:
            janelas.append(Janela(dia=dia, inicio=atual[0], fim=atual[-1] + 1))
    return janelas


def _anterior(dia: int, hora: int) -> tuple[int, int]:
    if hora == 0:
        return ((dia - 1) % 7, 23)
    return (dia, hora - 1)


def proximo_inicio(horas: set[tuple[int, int]], agora: datetime, fuso: str) -> datetime | None:
    """RF-11: início da próxima janela depois de `agora`, no fuso do usuário, em UTC.

    Com a semana inteira marcada não há início de janela: toda hora de pico é candidata.
    Devolve None se a tabela estiver vazia.
    """
    if agora.tzinfo is None:
        raise ValueError("horário sem fuso (RN-09: datas em UTC)")
    if not horas:
        return None
    tz = ZoneInfo(fuso)
    local = agora.astimezone(tz)
    inicios = [(dia, hora) for dia, hora in horas if _anterior(dia, hora) not in horas]
    inicios = inicios or list(horas)
    for deslocamento in range(_DIAS_DE_BUSCA):
        dia_local = (local + timedelta(days=deslocamento)).date()
        candidatos = [
            datetime(dia_local.year, dia_local.month, dia_local.day, hora, tzinfo=tz)
            for dia, hora in inicios
            if dia == dia_local.weekday()
        ]
        futuros = [candidato for candidato in candidatos if candidato > local]
        if futuros:
            return min(futuros).astimezone(UTC)
    return None


def _marca(rede: str) -> str:
    return f"{_PREFIXO_MARCA}{rede}"


def _substitui(session: Session, rede: str, janelas: Iterable[Janela]) -> None:
    session.execute(delete(PeakHour).where(PeakHour.network == rede))
    for dia, hora in sorted(janelas_para_horas(janelas)):
        session.add(PeakHour(network=rede, weekday=dia, hour=hora))
    session.merge(Setting(key=_marca(rede), value="1"))


def _semeia(session: Session, rede: str) -> None:
    """Preenche o padrão da rede na primeira leitura; depois disso só o usuário altera."""
    if session.get(Setting, _marca(rede)) is None:
        _substitui(session, rede, _padrao(rede)[1])


def ler_janelas(engine: Engine, rede: str) -> list[Janela]:
    _padrao(rede)
    with Session(engine) as session:
        _semeia(session, rede)
        session.commit()
        horas = session.scalars(select(PeakHour).where(PeakHour.network == rede)).all()
        return horas_para_janelas((linha.weekday, linha.hour) for linha in horas)


def gravar_janelas(engine: Engine, rede: str, janelas: list[Janela]) -> list[Janela]:
    """Substitui a tabela da rede. Janelas que se sobrepõem são unidas."""
    _padrao(rede)
    with Session(engine) as session:
        _substitui(session, rede, janelas)
        session.commit()
    return ler_janelas(engine, rede)


def restaurar_padrao(engine: Engine, rede: str) -> list[Janela]:
    """RF-11: volta a tabela da rede aos valores das fontes."""
    return gravar_janelas(engine, rede, list(_padrao(rede)[1]))


def proximo_pico(engine: Engine, rede: str, agora: datetime, fuso: str) -> datetime | None:
    horas = janelas_para_horas(ler_janelas(engine, rede))
    return proximo_inicio(horas, agora, fuso)
