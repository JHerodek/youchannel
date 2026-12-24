"""Reúne os textos de licença das dependências que vão no instalador (FP-T01).

Uso, na raiz do repositório, com o ambiente do motor (os pacotes precisam estar instalados):
    uv run --project engine python scripts/collect-licenses.py

Gera app/resources/licenses/, que o electron-builder copia para o instalador. Pacote que não traz
arquivo de licença entra na lista SEM-TEXTO.txt com a licença declarada nos metadados.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
from collections.abc import Iterable
from importlib import metadata
from pathlib import Path

from packaging.requirements import Requirement

RAIZ = Path(__file__).resolve().parents[1]
DESTINO = RAIZ / "app" / "resources" / "licenses"
MOTOR = "youchannel-engine"
# O Vite embute estes pacotes no app, mas são devDependencies: `--prod` não os lista.
EMBUTIDOS_NO_APP = ("react", "react-dom", "scheduler", "tailwindcss")
NOME_DE_LICENCA = re.compile(r"^(licen[sc]e|copying|notice|copyright|authors)", re.IGNORECASE)
PNPM_TIMEOUT_S = 120


def normaliza(nome: str) -> str:
    return re.sub(r"[-_.]+", "-", nome).lower()


def dependencias_python(raiz: str) -> list[metadata.Distribution]:
    """Dependências de produção instaladas nesta plataforma, inclusive as indiretas."""
    vistas: dict[str, metadata.Distribution] = {}
    visitados: set[tuple[str, str]] = set()
    fila = [(raiz, "")]
    while fila:
        nome, extra = fila.pop()
        if (normaliza(nome), extra) in visitados:
            continue
        visitados.add((normaliza(nome), extra))
        dist = metadata.distribution(nome)
        if normaliza(nome) != normaliza(raiz):
            vistas[normaliza(nome)] = dist
        for texto in dist.requires or []:
            req = Requirement(texto)
            if req.marker is None or req.marker.evaluate({"extra": extra}):
                fila += [(req.name, e) for e in ("", *req.extras)]
    return [vistas[nome] for nome in sorted(vistas)]


def licenca_declarada(dist: metadata.Distribution) -> str:
    campos = dist.metadata.get_all("Classifier") or []
    classes = [c.split("::")[-1].strip() for c in campos if c.startswith("License ::")]
    declarada = dist.metadata.get("License-Expression") or ", ".join(classes)
    return declarada or (dist.metadata.get("License") or "não declarada").splitlines()[0]


def arquivos_do_pacote_python(dist: metadata.Distribution) -> list[Path]:
    arquivos = [Path(str(dist.locate_file(a))) for a in dist.files or []]
    return [
        a for a in arquivos if NOME_DE_LICENCA.match(a.name) and a.suffix not in {".py", ".pyc"}
    ]


def arquivos_da_pasta(pasta: Path) -> list[Path]:
    return sorted(a for a in pasta.iterdir() if a.is_file() and NOME_DE_LICENCA.match(a.name))


def copia(nome: str, arquivos: Iterable[Path], destino: Path) -> bool:
    """Copia os textos para `destino/<nome>/`; diz se havia algum."""
    existentes = [a for a in arquivos if a.is_file()]
    if not existentes:
        return False
    pasta = destino / nome.replace("/", "__")
    pasta.mkdir(parents=True, exist_ok=True)
    for i, arquivo in enumerate(existentes):
        alvo = pasta / arquivo.name
        # Pacotes com vários componentes repetem o nome (ex.: LICENSE em subpastas).
        shutil.copyfile(arquivo, alvo if not alvo.exists() else pasta / f"{i}-{arquivo.name}")
    return True


def pacotes_do_app(app: Path) -> list[tuple[str, str, Path]]:
    """(nome@versão, licença, pasta) dos pacotes de produção e dos embutidos pelo Vite."""
    pnpm = shutil.which("pnpm")
    if pnpm is None:
        raise RuntimeError("pnpm não encontrado")
    saida = subprocess.run(
        [pnpm, "licenses", "list", "--prod", "--json"],
        cwd=app,
        check=True,
        capture_output=True,
        encoding="utf-8",
        timeout=PNPM_TIMEOUT_S,
    ).stdout
    pastas = [
        Path(pasta) for itens in json.loads(saida).values() for p in itens for pasta in p["paths"]
    ]
    for nome in EMBUTIDOS_NO_APP:
        achadas = sorted((app / "node_modules" / ".pnpm").glob(f"{nome}@*/node_modules/{nome}"))
        if not achadas:
            raise RuntimeError(f"pacote embutido não instalado: {nome}")
        pastas += achadas
    pacotes = []
    for pasta in pastas:
        dados = json.loads((pasta / "package.json").read_text(encoding="utf-8"))
        licenca = str(dados.get("license", "não declarada"))
        pacotes.append((f"{dados['name']}@{dados['version']}", licenca, pasta))
    return pacotes


def reunir(raiz: Path, destino: Path) -> tuple[int, list[str]]:
    if destino.exists():
        shutil.rmtree(destino)
    destino.mkdir(parents=True)
    for nome in ("LICENSE", "THIRD-PARTY-NOTICES.md"):
        shutil.copyfile(raiz / nome, destino / nome)
    total = 0
    sem_texto: list[str] = []
    for dist in dependencias_python(MOTOR):
        nome = f"{normaliza(dist.metadata['Name'])}@{dist.version}"
        total += 1
        if not copia(f"motor-{nome}", arquivos_do_pacote_python(dist), destino):
            sem_texto.append(f"motor {nome}: {licenca_declarada(dist)}")
    for nome, licenca, pasta in pacotes_do_app(raiz / "app"):
        total += 1
        if not copia(f"app-{nome}", arquivos_da_pasta(pasta), destino):
            sem_texto.append(f"app {nome}: {licenca}")
    # O interpretador Python também vai no motor (LICENSE.txt no Windows).
    base = Path(sys.base_prefix)
    candidatos = [base / "LICENSE.txt", *sorted(base.glob("lib/python3*/LICENSE.txt"))]
    if not copia("motor-python", candidatos, destino):
        sem_texto.append("motor python: PSF-2.0")
    (destino / "SEM-TEXTO.txt").write_text(
        "Pacotes sem arquivo de licença próprio, com a licença declarada:\n"
        + "".join(f"- {linha}\n" for linha in sem_texto),
        encoding="utf-8",
    )
    return total, sem_texto


def main() -> int:
    total, sem_texto = reunir(RAIZ, DESTINO)
    print(f"{total} pacotes; {len(sem_texto)} sem arquivo de licença próprio")
    for linha in sem_texto:
        print(f"  {linha}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
