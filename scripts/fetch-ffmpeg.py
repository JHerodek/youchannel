"""Baixa o FFmpeg (build Windows, shared) para app/resources/ffmpeg, fora do git (RP-03).

Uso (no CI Windows, em F1-3-T02):
    python scripts/fetch-ffmpeg.py --url <url-do-zip> --sha256 <hash-fixado>

A URL e o hash ficam fixados no release.yml. Sem o hash, o script não instala nada:
um zip não verificado não entra no instalador.
"""

from __future__ import annotations

import argparse
import hashlib
import shutil
import sys
import tempfile
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DESTINO_PADRAO = ROOT / "app" / "resources" / "ffmpeg"
BINARIOS = ("ffmpeg.exe", "ffprobe.exe")


class FfmpegError(RuntimeError):
    """O download ou a instalação do FFmpeg falhou."""


def verificar_sha256(arquivo: Path, esperado: str) -> None:
    digest = hashlib.sha256(arquivo.read_bytes()).hexdigest()
    if digest != esperado.lower():
        raise FfmpegError(f"SHA-256 não confere: esperado {esperado}, obtido {digest}")


def instalar_de_zip(zip_path: Path, destino: Path) -> None:
    """Copia a pasta `bin/` do FFmpeg (exe e DLLs do build shared) e a licença para `destino`."""
    with zipfile.ZipFile(zip_path) as zf, tempfile.TemporaryDirectory() as tmp:
        zf.extractall(tmp)
        ffmpeg_exe = next(Path(tmp).rglob("ffmpeg.exe"), None)
        if ffmpeg_exe is None:
            raise FfmpegError("zip sem ffmpeg.exe")
        pasta_bin = ffmpeg_exe.parent
        faltando = [nome for nome in BINARIOS if not (pasta_bin / nome).is_file()]
        if faltando:
            raise FfmpegError(f"zip sem {', '.join(faltando)}")

        if destino.exists():
            shutil.rmtree(destino)
        destino.mkdir(parents=True)
        # O build shared depende das DLLs ao lado dos executáveis; ffplay fica de fora.
        for arquivo in pasta_bin.iterdir():
            if arquivo.is_file() and arquivo.name != "ffplay.exe":
                shutil.copy2(arquivo, destino / arquivo.name)
        # A licença GPL vai junto: o README traz o aviso e o link do código-fonte (F1-3-T04).
        for licenca in Path(tmp).rglob("LICENSE*"):
            shutil.copy2(licenca, destino / licenca.name)
            break


def baixar_e_instalar(url: str, sha256: str, destino: Path) -> None:
    if not sha256:
        raise FfmpegError("informe --sha256: o FFmpeg só é instalado com hash verificado")
    with tempfile.TemporaryDirectory() as tmp:
        arquivo = Path(tmp) / "ffmpeg.zip"
        with urllib.request.urlopen(url, timeout=300) as resposta, arquivo.open("wb") as saida:
            shutil.copyfileobj(resposta, saida)
        verificar_sha256(arquivo, sha256)
        instalar_de_zip(arquivo, destino)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawTextHelpFormatter
    )
    parser.add_argument("--url", required=True, help="URL do zip do FFmpeg (build Windows, GPL)")
    parser.add_argument("--sha256", default="", help="SHA-256 esperado do zip")
    parser.add_argument("--destino", type=Path, default=DESTINO_PADRAO)
    args = parser.parse_args(argv)
    try:
        baixar_e_instalar(args.url, args.sha256, args.destino)
    except (FfmpegError, OSError, zipfile.BadZipFile) as exc:
        print(f"fetch-ffmpeg: {exc}", file=sys.stderr)
        return 1
    print(f"FFmpeg instalado em {args.destino}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
