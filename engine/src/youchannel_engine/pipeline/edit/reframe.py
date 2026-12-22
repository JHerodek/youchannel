"""Reenquadramento 16:9 → 9:16 acompanhando o rosto principal (RF-19).

Fluxo: amostra quadros reduzidos com FFmpeg, detecta o rosto maior em cada quadro com o
MediaPipe Tasks (modelo empacotado), suaviza o centro horizontal e gera um recorte de largura
`altura * 9 / 16` cujo `x` segue o rosto por interpolação linear entre as amostras. O `x` vai
para o FFmpeg como expressão de `t` (o filtro `crop` a avalia por quadro), então não há arquivo
de comandos. Nada sai da máquina: o modelo é local e não há chamada de rede.
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
import threading
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from youchannel_engine.pipeline.edit.silence import (
    MENSAGEM_TEMPO_ESGOTADO,
    SilenceError,
    le_duracao,
    limite_de_tempo,
    limite_do_corte,
    saida_atomica,
)
from youchannel_engine.pipeline.edit.silence import (
    _ffprobe_ao_lado as _ffprobe_ao_lado,  # usado aqui, nas legendas e na capa
)


def caminho_do_modelo() -> Path:
    """Modelo de rosto: ao lado deste módulo no código-fonte; em `_MEIPASS` no empacotado.

    O destino no pacote é o declarado em `datas` no `youchannel_engine.spec`.
    """
    if getattr(sys, "frozen", False):
        pasta = Path(sys._MEIPASS) / "youchannel_engine" / "pipeline" / "edit"  # type: ignore[attr-defined]
    else:
        pasta = Path(__file__).parent
    return pasta / "modelos" / "blaze_face_short_range.tflite"


MODELO_ROSTO = caminho_do_modelo()
ALVO_LARGURA = 1080
ALVO_ALTURA = 1920
AMOSTRA_LARGURA = 480
MAX_AMOSTRAS = 200
FPS_DETECCAO = 2.0
JANELA_SUAVIZACAO = 5
CONFIANCA_MINIMA = 0.5
DETECCAO_TIMEOUT_S = 600.0

_VIDEO_SIZE = re.compile(r"Stream #\d+:\d+.*?: Video:.*?(\d{2,5})x(\d{2,5})")
_AUDIO = re.compile(r"Stream #\d+:\d+.*?: Audio:")


@dataclass(frozen=True, slots=True)
class Reenquadramento:
    """Números do reenquadramento. `trajetoria` é (tempo, x do recorte em px) usado no FFmpeg."""

    amostras: int
    com_rosto: int
    duracao_s: float
    largura_fonte: int
    altura_fonte: int
    recorte_w: int
    trajetoria: list[tuple[float, float]] = field(default_factory=list)


class Cabecalho:
    """O que o FFmpeg informa sobre o arquivo, lido do cabeçalho (sem decodificar)."""

    def __init__(
        self, duracao: float, largura: int, altura: int, tem_audio: bool, sar: float = 1.0
    ) -> None:
        self.sar = sar  # proporção de pixel; largura e altura são em pixels gravados
        self.duracao = duracao
        self.largura = largura
        self.altura = altura
        self.tem_audio = tem_audio


def _saida_de_informacao(video: Path, ffmpeg: str) -> str:
    with limite_de_tempo("ler o vídeo"):
        info = subprocess.run(
            [ffmpeg, "-hide_banner", "-i", str(video)],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=DETECCAO_TIMEOUT_S,
            check=False,
            stdin=subprocess.DEVNULL,
        )
    return info.stderr


def _le_rotacao(video: Path, ffmpeg: str) -> float:
    """Rotação da faixa de vídeo em graus: display matrix ou, na falta dela, a tag `rotate`."""
    with limite_de_tempo("ler a rotação do vídeo"):
        resultado = subprocess.run(
            [
                _ffprobe_ao_lado(ffmpeg), "-v", "error", "-select_streams", "v:0",
                "-show_entries", "stream_tags=rotate:stream_side_data=rotation",
                "-print_format", "json", str(video),
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=DETECCAO_TIMEOUT_S,
            check=False,
            stdin=subprocess.DEVNULL,
        )  # fmt: skip
    if resultado.returncode != 0:
        raise SilenceError(f"ffprobe falhou ao ler a rotação: {resultado.stderr[-300:]}")
    for faixa in json.loads(resultado.stdout).get("streams", []):
        return rotacao_da_faixa(faixa)
    return 0.0


def rotacao_da_faixa(faixa: Mapping[str, Any]) -> float:
    """Rotação em graus de uma faixa descrita pelo ffprobe."""
    for dado in faixa.get("side_data_list", []):
        if "rotation" in dado:
            return float(dado["rotation"])
    return float(faixa.get("tags", {}).get("rotate", 0))


def dimensoes_giradas(largura: int, altura: int, rotacao: float) -> tuple[int, int]:
    """Em rotação de ±90° largura e altura vêm trocadas em relação ao cabeçalho."""
    if round(rotacao) % 180 == 90:
        return altura, largura
    return largura, altura


def le_dimensoes(imagem_ou_video: Path, ffmpeg: str = "ffmpeg") -> tuple[int, int]:
    """Largura e altura da faixa de vídeo (também serve a um quadro em JPEG, sem duração).

    São as dimensões que os filtros recebem: o FFmpeg gira o quadro antes deles, então em
    rotação de ±90° largura e altura vêm trocadas em relação ao cabeçalho.
    """
    achou = _VIDEO_SIZE.search(_saida_de_informacao(imagem_ou_video, ffmpeg))
    if achou is None:
        raise SilenceError("ffmpeg não encontrou faixa de vídeo")
    largura, altura = int(achou.group(1)), int(achou.group(2))
    return dimensoes_giradas(largura, altura, _le_rotacao(imagem_ou_video, ffmpeg))


def _le_proporcao_de_pixel(video: Path, ffmpeg: str) -> float:
    """SAR da faixa de vídeo como os filtros a recebem; sem informação, pixel quadrado."""
    with limite_de_tempo("ler a proporção de pixel do vídeo"):
        resultado = subprocess.run(
            [
                _ffprobe_ao_lado(ffmpeg), "-v", "error", "-select_streams", "v:0",
                "-show_entries",
                "stream=sample_aspect_ratio:stream_tags=rotate:stream_side_data=rotation",
                "-print_format", "json", str(video),
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=DETECCAO_TIMEOUT_S,
            check=False,
            stdin=subprocess.DEVNULL,
        )  # fmt: skip
    if resultado.returncode != 0:
        raise SilenceError(f"ffprobe falhou ao ler a proporção de pixel: {resultado.stderr[-300:]}")
    for faixa in json.loads(resultado.stdout).get("streams", []):
        num, _, den = str(faixa.get("sample_aspect_ratio", "")).partition(":")
        if not (num.isdigit() and den.isdigit() and int(num) and int(den)):
            return 1.0
        sar = int(num) / int(den)
        # Em ±90° o FFmpeg gira o quadro antes dos filtros e a proporção se inverte.
        return 1 / sar if round(rotacao_da_faixa(faixa)) % 180 == 90 else sar
    return 1.0


def le_cabecalho(video: Path, ffmpeg: str = "ffmpeg") -> Cabecalho:
    saida = _saida_de_informacao(video, ffmpeg)
    largura, altura = le_dimensoes(video, ffmpeg)
    return Cabecalho(
        duracao=le_duracao(video, saida, ffmpeg),
        largura=largura,
        altura=altura,
        tem_audio=_AUDIO.search(saida) is not None,
        sar=_le_proporcao_de_pixel(video, ffmpeg),
    )


def largura_de_exibicao(largura: int, sar: float) -> int:
    """Largura com pixels quadrados (par); com SAR 1:1 é a própria largura gravada."""
    if sar == 1.0:
        return largura
    return round(largura * sar / 2) * 2


def largura_do_recorte(largura: int, altura: int) -> int:
    """Largura do recorte 9:16: par e no máximo a largura da fonte."""
    cw = (altura * 9 // 16) // 2 * 2
    return min(cw, largura // 2 * 2)


def altura_do_recorte(largura: int, altura: int) -> int:
    """Altura do recorte: a inteira ou, em fonte mais estreita que 9:16, `largura * 16 / 9` (par).

    Sem cortar a altura, o `scale` para 1080×1920 achataria a imagem (R13-06).
    """
    if largura * 16 >= altura * 9:
        return altura
    return largura_do_recorte(largura, altura) * 16 // 9 // 2 * 2


def preenche_e_suaviza(
    centros: Sequence[float | None], janela: int = JANELA_SUAVIZACAO
) -> list[float]:
    """Preenche quadros sem rosto com o último centro conhecido e suaviza com média móvel.

    Antes do primeiro rosto vale o primeiro centro conhecido; sem rosto nenhum, o recorte
    fica centralizado (0,5).
    """
    primeiro = next((i for i, c in enumerate(centros) if c is not None), None)
    if primeiro is None:
        return [0.5] * len(centros)
    preenchidos: list[float] = []
    ultimo = centros[primeiro]
    assert ultimo is not None
    for centro in centros:
        if centro is not None:
            ultimo = centro
        preenchidos.append(ultimo)
    for i in range(primeiro):
        preenchidos[i] = preenchidos[primeiro]
    metade = max(0, janela // 2)
    suavizados: list[float] = []
    for i in range(len(preenchidos)):
        vizinhos = preenchidos[max(0, i - metade) : i + metade + 1]
        suavizados.append(sum(vizinhos) / len(vizinhos))
    return suavizados


def expressao_de_x(chaves: Sequence[tuple[float, float]]) -> str:
    """Expressão do FFmpeg, em função de `t`, que interpola linearmente as chaves (tempo, x)."""
    if not chaves:
        return "0"
    if len(chaves) == 1:
        return f"{chaves[0][1]:.2f}"

    def trecho(i: int) -> str:
        t0, x0 = chaves[i]
        t1, x1 = chaves[i + 1]
        inclinacao = (x1 - x0) / (t1 - t0) if t1 > t0 else 0.0
        return f"{x0:.2f}+{inclinacao:.4f}*(t-{t0:.4f})"

    def arvore(inicio: int, fim: int) -> str:
        # Trechos inicio..fim-1; busca binária em `if`, profundidade log2(n). O aninhamento
        # linear estourava o limite de níveis do avaliador do FFmpeg em vídeos longos.
        if fim - inicio == 1:
            return trecho(inicio)
        meio = (inicio + fim) // 2
        return f"if(lt(t,{chaves[meio][0]:.4f}),{arvore(inicio, meio)},{arvore(meio, fim)})"

    ultimo_t, ultimo_x = chaves[-1]
    return f"if(lt(t,{ultimo_t:.4f}),{arvore(0, len(chaves) - 1)},{ultimo_x:.2f})"


def _amostra_rostos(
    video: Path, ffmpeg: str, intervalo_s: float, cabecalho: Cabecalho
) -> list[tuple[float, float | None]]:
    """(tempo, centro horizontal normalizado do rosto maior ou None) de cada quadro amostrado.

    Os quadros mantêm a proporção da fonte: esticar 9:16 para 16:9 deforma o rosto e o
    detector deixa de achá-lo.
    """
    # Import tardio: o MediaPipe é pesado e só o reenquadramento precisa dele.
    import mediapipe as mp
    import numpy as np
    from mediapipe.tasks import python as mp_tasks
    from mediapipe.tasks.python import vision

    largura = largura_de_exibicao(cabecalho.largura, cabecalho.sar)
    altura_amostra = round(AMOSTRA_LARGURA * cabecalho.altura / largura)
    tamanho_quadro = AMOSTRA_LARGURA * altura_amostra * 3
    processo = subprocess.Popen(
        [
            ffmpeg, "-v", "error", "-i", str(video), "-an",
            "-vf", f"fps=1/{intervalo_s:.6f},scale={AMOSTRA_LARGURA}:{altura_amostra}",
            "-f", "rawvideo", "-pix_fmt", "rgb24", "-",
        ],
        stdout=subprocess.PIPE,
        stdin=subprocess.DEVNULL,
    )  # fmt: skip
    if processo.stdout is None:  # pragma: no cover - stdout=PIPE sempre cria o pipe
        raise SilenceError("ffmpeg sem saída de quadros")
    opcoes = vision.FaceDetectorOptions(
        base_options=mp_tasks.BaseOptions(model_asset_path=str(MODELO_ROSTO)),
        min_detection_confidence=CONFIANCA_MINIMA,
    )
    resultados: list[tuple[float, float | None]] = []
    # O `read` do pipe não tem timeout: o relógio mata o FFmpeg e a leitura chega ao fim.
    estourou = threading.Event()

    def interrompe() -> None:
        estourou.set()
        processo.kill()

    relogio = threading.Timer(limite_do_corte(cabecalho.duracao), interrompe)
    relogio.daemon = True
    try:
        relogio.start()
        with vision.FaceDetector.create_from_options(opcoes) as detector:
            indice = 0
            while True:
                bruto = processo.stdout.read(tamanho_quadro)
                if len(bruto) < tamanho_quadro:
                    break
                quadro = np.frombuffer(bruto, dtype=np.uint8).reshape(
                    altura_amostra, AMOSTRA_LARGURA, 3
                )
                imagem = mp.Image(
                    image_format=mp.ImageFormat.SRGB, data=np.ascontiguousarray(quadro)
                )
                resposta = detector.detect(imagem)
                centro: float | None = None
                if resposta.detections:
                    caixa = max(
                        (d.bounding_box for d in resposta.detections), key=lambda b: b.width
                    )
                    centro = (caixa.origin_x + caixa.width / 2) / AMOSTRA_LARGURA
                resultados.append((indice * intervalo_s, centro))
                indice += 1
        processo.wait()
    finally:
        relogio.cancel()
        processo.kill()  # sem efeito se o FFmpeg já terminou
        processo.wait()
        processo.stdout.close()
    if estourou.is_set():
        raise SilenceError(MENSAGEM_TEMPO_ESGOTADO.format(acao="amostrar os quadros"))
    if processo.returncode != 0:
        raise SilenceError("ffmpeg falhou ao amostrar quadros")
    return resultados


def reenquadrar(video: Path, destino: Path, ffmpeg: str = "ffmpeg") -> Reenquadramento:
    """Gera `destino` em 1080×1920 seguindo o rosto e devolve os números usados."""
    cabecalho = le_cabecalho(video, ffmpeg)
    intervalo = max(1 / FPS_DETECCAO, cabecalho.duracao / MAX_AMOSTRAS)
    amostras = _amostra_rostos(video, ffmpeg, intervalo, cabecalho)
    # Vídeo curto demais para render um quadro: recorte central, como quando não há rosto.
    quadros = amostras or [(0.0, None)]
    centros = preenche_e_suaviza([centro for _, centro in quadros])
    altura = cabecalho.altura
    largura = largura_de_exibicao(cabecalho.largura, cabecalho.sar)
    cw = largura_do_recorte(largura, altura)
    ch = altura_do_recorte(largura, altura)
    # Só o centro horizontal do rosto é rastreado; na vertical o recorte fica no meio do quadro.
    y = max(0, altura - ch) // 2
    limite = float(largura - cw)
    chaves = [
        (tempo, min(max(centro * largura - cw / 2, 0.0), limite))
        for (tempo, _), centro in zip(quadros, centros, strict=True)
    ]
    # Pixel não quadrado: estica para a proporção de exibição antes de recortar.
    quadrado = f"scale={largura}:{altura}," if largura != cabecalho.largura else ""
    filtro = (
        f"{quadrado}crop=w={cw}:h={ch}:x='{expressao_de_x(chaves)}':y={y},"
        f"scale={ALVO_LARGURA}:{ALVO_ALTURA},setsar=1"
    )
    mapas = ["-map", "0:a:0", "-c:a", "aac"] if cabecalho.tem_audio else ["-an"]
    try:
        with limite_de_tempo("reenquadrar"), saida_atomica(destino) as parcial:
            comando = [
                ffmpeg, "-y", "-v", "error", "-i", str(video),
                "-vf", filtro,
                "-map", "0:v:0", "-c:v", "libx264", "-preset", "veryfast", "-crf", "23",
                "-pix_fmt", "yuv420p",
                *mapas,
                "-movflags", "+faststart", str(parcial),
            ]  # fmt: skip
            subprocess.run(
                comando,
                check=True,
                timeout=limite_do_corte(cabecalho.duracao),
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                stdin=subprocess.DEVNULL,
            )
    except subprocess.CalledProcessError as erro:
        raise SilenceError(f"ffmpeg falhou ao reenquadrar: {erro.stderr[-300:]}") from erro
    return Reenquadramento(
        amostras=len(amostras),
        com_rosto=sum(1 for _, centro in amostras if centro is not None),
        duracao_s=cabecalho.duracao,
        largura_fonte=largura,
        altura_fonte=altura,
        recorte_w=cw,
        trajetoria=chaves,
    )
