"""Limites de metadados por rede e ajuste automático (RN-04)."""

from __future__ import annotations

import re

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
    assert limites.hashtags_max == 60  # EF-Q38 (docs/INTEGRACOES.md)


def test_rn04_dentro_do_limite_nao_ajusta() -> None:
    r = adjust_to_limits("youtube", _meta())
    assert not r.adjusted and r.metadata == _meta()


def test_rn04_ajuste_de_limites_titulo_e_descricao() -> None:
    r = adjust_to_limits("youtube", _meta(title="a" * 150, description="b" * 6000))
    assert len(r.metadata.title) == 100 and len(_texto_envio(r.metadata)) <= 5000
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


def test_rn04_tiktok_sem_limite_de_hashtags_nao_corta_quantidade() -> None:
    r = adjust_to_limits("tiktok", _meta(hashtags=["#a"] * 100))
    assert len(r.metadata.hashtags) == 100  # EF-Q38: TikTok sem fonte, sem ajuste de quantidade


def _texto_envio(m: NetworkMetadata) -> str:
    # Mesma composição de scheduler/dispatch.py: descrição + hashtags.
    return " ".join([m.description, *m.hashtags]).strip()


def test_rn04_instagram_descricao_mais_hashtags_cabe_no_limite() -> None:
    r = adjust_to_limits("instagram", _meta(description="x" * 2300, hashtags=["#a"] * 40))
    assert r.adjusted
    assert len(r.metadata.hashtags) == 30
    assert len(_texto_envio(r.metadata)) <= 2200


def test_rn04_youtube_descricao_4990_mais_hashtags_cabe_em_5000() -> None:
    r = adjust_to_limits("youtube", _meta(description="x" * 4990, hashtags=["#video"] * 5))
    assert r.adjusted
    assert len(_texto_envio(r.metadata)) <= 5000


def test_rn04_tiktok_mede_utf16_com_hashtags() -> None:
    r = adjust_to_limits("tiktok", _meta(description="😀" * 1100, hashtags=["#a"] * 10))
    assert r.adjusted
    assert len(_texto_envio(r.metadata).encode("utf-16-le")) // 2 <= 2200


def test_rn04_youtube_corta_hashtags_acima_de_60() -> None:
    r = adjust_to_limits("youtube", _meta(hashtags=["#a"] * 70))
    assert len(r.metadata.hashtags) == 60


def test_fc4_t08_instagram_limita_mencoes_a_20() -> None:
    desc = "Com " + " ".join(f"@user{i}" for i in range(25))
    r = adjust_to_limits("instagram", _meta(description=desc, hashtags=[]))
    assert len(re.findall(r"@\w+", r.metadata.description)) == 20
    assert any("menções" in a for a in r.adjustments)


def test_fc4_t08_instagram_conta_hashtags_da_descricao_e_da_lista() -> None:
    desc = "Texto " + " ".join(f"#d{i}" for i in range(40))
    r = adjust_to_limits("instagram", _meta(description=desc, hashtags=["#extra", "#D1"]))
    na_descricao = [h.casefold() for h in re.findall(r"#\w+", r.metadata.description)]
    extras = [h for h in r.metadata.hashtags if h.casefold() not in na_descricao]
    assert len(na_descricao) + len(extras) <= 30
    # A mesma hashtag na descrição e na lista conta uma vez só.
    ok = adjust_to_limits("instagram", _meta(description="#a #b", hashtags=["#A", "#b", "#c"]))
    assert not ok.adjusted
