"""R15-05: hashtags separadas por espaço ou com `<>` também seguem a RN-04."""

from __future__ import annotations

from youchannel_engine.pipeline.metadata.limits import adjust_to_limits
from youchannel_engine.pipeline.metadata.types import NetworkMetadata

QUARENTA = " ".join(f"#a{i}" for i in range(40))


def _meta(hashtags: list[str], description: str = "d") -> NetworkMetadata:
    return NetworkMetadata(title="t", description=description, hashtags=hashtags, tags=[])


def test_r15_05_rn04_quarenta_hashtags_separadas_por_espaco_sao_cortadas_em_30() -> None:
    r = adjust_to_limits("instagram", _meta([QUARENTA]))
    assert r.adjusted
    assert r.metadata.hashtags == [f"#a{i}" for i in range(30)]
    assert any("hashtags" in a for a in r.adjustments)


def test_r15_05_rn04_virgulas_e_espacos_separam_dentro_do_mesmo_item() -> None:
    r = adjust_to_limits("instagram", _meta(["#a,#b\t#c,\n #d"]))
    assert r.metadata.hashtags == ["#a", "#b", "#c", "#d"]
    assert not r.adjusted


def test_r15_05_rn04_hashtag_do_item_com_espacos_nao_conta_de_novo_na_descricao() -> None:
    lista = " ".join(f"#a{i}" for i in range(30))
    r = adjust_to_limits("instagram", _meta([lista], description="texto #A0"))
    assert not r.adjusted


def test_r15_05_rn04_youtube_remove_menor_e_maior_das_hashtags() -> None:
    r = adjust_to_limits("youtube", _meta(["#a<b>", "<>", "#c"]))
    assert r.adjusted
    assert r.metadata.hashtags == ["#ab", "#c"]
    assert any("hashtags" in a for a in r.adjustments)
