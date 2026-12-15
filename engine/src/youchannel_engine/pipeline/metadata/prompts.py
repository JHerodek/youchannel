"""Prompts por rede. O corpo ao LLM é só texto: nome do arquivo, idioma e transcrição (RN-02)."""

from __future__ import annotations

from youchannel_engine.pipeline.metadata.types import Network

_LIMITES_POR_REDE: dict[str, str] = {
    "youtube": "a YouTube video with an SEO-oriented title and a long description",
    "instagram": "an Instagram Reels caption with a short hook and a few hashtags",
    "tiktok": "a TikTok caption that is short, direct and uses trending-style hashtags",
}

_FORMATO = (
    "Reply with ONLY one JSON object, no markdown, with exactly these keys: "
    '"title" (string), "description" (string), "hashtags" (array of strings, '
    'each starting with #), "tags" (array of strings without #).'
)


def monta_prompt(
    network: Network, idioma: str, titulo_original: str, transcricao: str
) -> tuple[str, str]:
    """Devolve (instruções de sistema, mensagem do usuário) para uma rede de destino."""
    sistema = (
        f"You write publishing metadata for {_LIMITES_POR_REDE[network]}. "
        f"Write every string in the language with code '{idioma}'. {_FORMATO}"
    )
    usuario = f"Original file name: {titulo_original}\nTranscript of the video:\n{transcricao}"
    return sistema, usuario
