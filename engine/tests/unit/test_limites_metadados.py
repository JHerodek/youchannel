"""Limites de metadados por rede e ajuste automático (RN-04)."""

from __future__ import annotations

from youchannel_engine.pipeline.metadata.limits import adjust_to_limits, limits_for
from youchannel_engine.pipeline.metadata.types import NetworkMetadata


def _meta(**kw: object) -> NetworkMetadata:
    base: dict[str, object] = {
        "title": "Título",
        "description": "Descrição",
        "hashtags": ["#a"],
        "tags": ["video", "teste"],
    }
    base.update(kw)
    return NetworkMetadata(**base)  # type: ignore[arg-type]


def test_rn04_ajuste_de_limites_youtube_valores_da_doc() -> None:
    # Valores citados em docs/INTEGRACOES.md (snippet.title/description/tags).
    limites = limits_for("youtube")
    assert limites is not None
    assert (limites.title_max, limites.description_max, limites.tags_total_max) == (100, 5000, 500)
    assert limites.hashtags_max is None  # sem fonte: não inventar (decisão F2-2-T05)


def test_rn04_dentro_do_limite_nao_ajusta() -> None:
    r = adjust_to_limits("youtube", _meta())
    assert not r.adjusted and r.metadata == _meta()


def test_rn04_ajuste_de_limites_titulo_e_descricao() -> None:
    r = adjust_to_limits("youtube", _meta(title="a" * 150, description="b" * 6000))
    assert len(r.metadata.title) == 100 and len(r.metadata.description) == 5000
    assert r.adjusted and len(r.adjustments) == 2


def test_rn04_remove_caracteres_proibidos() -> None:
    r = adjust_to_limits("youtube", _meta(title="a <b> c"))
    assert r.metadata.title == "a b c" and r.adjusted


def test_rn04_tags_total_500_com_separador() -> None:
    tags = [f"{i:03d}" + "x" * 96 for i in range(10)]  # 99 caracteres cada
    r = adjust_to_limits("youtube", _meta(tags=tags))
    assert len(r.metadata.tags) == 5  # 5*99 + 4 separadores = 499
    assert r.adjusted


def test_rn04_tags_descarta_duplicadas_longas_e_de_um_caractere() -> None:
    r = adjust_to_limits("youtube", _meta(tags=["ok", "OK", "x", "y" * 101, "dois ok"]))
    assert r.metadata.tags == ["ok", "dois ok"]


def test_rn04_tag_com_espaco_conta_aspas() -> None:
    # 5 tags de 99 caracteres com espaço custam 101 cada: 4*101 + 3 separadores = 407, e a quinta
    # passaria de 500 (509); sem as aspas caberiam 5.
    tags = [f"{c} " + "b" * 97 for c in "abcde"]
    r = adjust_to_limits("youtube", _meta(tags=tags))
    assert len(r.metadata.tags) == 4


def test_rn04_rede_sem_limites_confirmados_nao_e_alterada() -> None:
    meta = _meta(title="a" * 500)
    assert limits_for("instagram") is None and limits_for("tiktok") is None
    assert adjust_to_limits("instagram", meta).metadata == meta
    assert adjust_to_limits("tiktok", meta).metadata == meta
