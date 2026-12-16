"""Monta a cópia de reprodutibilidade do projeto (pedido da Aula 9, S4, S5, S7, S24, S26, S38 e S44).

Copia de Projeto/ só o que outra pessoa precisa para subir a plataforma, rodar cada teste e experimento e
refazer cada figura e tabela. Fica de fora o que é planejamento ou rascunho: o roteiro (docs/05), o plano do
artigo (docs/06), o guia didático (docs/07), o wireframe e os modelos da disciplina (modelo/).

Regras:
- só entram arquivos que o Git levaria (respeita o .gitignore): o .env e os caches nunca entram;
- a pasta de destino é recriada a cada execução (nada de sobras de uma cópia anterior);
- as linhas do README que apontam para arquivos deixados de fora são removidas;
- no fim, lista os links Markdown que ficaram quebrados na cópia (deve ser zero).

Uso (da raiz do projeto):  python ferramentas/montar_copia_reprodutivel.py [destino]
Destino padrão: ../Projeto-reprodutibilidade (ao lado da pasta Projeto).
"""
from __future__ import annotations

import re
import shutil
import subprocess
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
DESTINO = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else RAIZ.parent / "Projeto-reprodutibilidade"

# o que entra (prefixos de caminho, relativos à raiz)
ENTRA = [
    "README.md", ".gitignore", "CHECKLIST-AULA9.md",
    "plataforma/", "experimentos/", "config/",
    "ferramentas/figuras/", "ferramentas/montar_copia_reprodutivel.py",
    "artigo/", "apresentacao/", "wireframe/index.html",
    "docs/figuras/", "docs/decisoes/",
    "docs/01-estrutura.md", "docs/02-lista-de-materiais.md", "docs/03-falhas-e-seguranca.md",
    "docs/04-painel-perfis-e-tarefa.md",
    "docs/arquitetura.md", "docs/dispositivos.md", "docs/modelo-de-dados.md", "docs/plataforma.md",
    "docs/simulador.md", "docs/controlador.md", "docs/historico.md", "docs/painel.md", "docs/gemeo-digital.md",
    "docs/experimentos.md", "docs/modelo-ameacas.md", "docs/reprodutibilidade.md", "docs/referencias.md",
    "docs/resumo-das-escolhas.md",
]


def arquivos_do_git() -> list[str]:
    """O que um `git add -A` levaria: rastreados + não rastreados que o .gitignore não exclui."""
    saida = subprocess.run(["git", "ls-files", "--cached", "--others", "--exclude-standard"],
                           cwd=RAIZ, capture_output=True, text=True, encoding="utf-8", check=True).stdout
    return sorted({l.strip() for l in saida.splitlines() if l.strip()})


def entra(caminho: str) -> bool:
    return any(caminho == p or (p.endswith("/") and caminho.startswith(p)) for p in ENTRA)


def limpar_readme(destino: Path) -> int:
    """Tira do README as linhas de tabela que apontam para algo que não veio na cópia."""
    readme = destino / "README.md"
    linhas, tiradas = [], 0
    for linha in readme.read_text(encoding="utf-8").splitlines(keepends=True):
        alvos = re.findall(r"\]\(([^)#\s]+)", linha)
        if linha.startswith("|") and alvos and any(not (destino / a).exists() for a in alvos if "://" not in a):
            tiradas += 1
            continue
        linhas.append(linha)
    readme.write_text("".join(linhas), encoding="utf-8", newline="\n")
    return tiradas


def links_quebrados(destino: Path) -> list[str]:
    quebrados = []
    for md in destino.rglob("*.md"):
        for alvo in re.findall(r"\]\(([^)#\s]+)", md.read_text(encoding="utf-8")):
            if "://" in alvo or alvo.startswith("mailto:"):
                continue
            if not (md.parent / alvo).exists():
                quebrados.append(f"{md.relative_to(destino)} → {alvo}")
    return quebrados


def esvaziar(pasta: Path) -> None:
    """Apaga tudo dentro da pasta. Uma pasta vazia presa por outro programa (Explorer, terminal) fica: não atrapalha."""
    if not pasta.exists():
        return
    for p in sorted(pasta.rglob("*"), key=lambda x: len(x.parts), reverse=True):
        if p.is_file() or p.is_symlink():
            p.unlink()
        else:
            try:
                p.rmdir()
            except OSError:
                pass


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")   # o console do Windows não é UTF-8
    if DESTINO == RAIZ or RAIZ in DESTINO.parents:
        print("O destino não pode ficar dentro do projeto.")
        return 1
    todos = arquivos_do_git()
    escolhidos = [c for c in todos if entra(c)]
    faltando = [p for p in ENTRA if not p.endswith("/") and p not in todos]
    if faltando:
        print("Aviso: não encontrados no projeto:", ", ".join(faltando))
    esvaziar(DESTINO)
    for c in escolhidos:
        alvo = DESTINO / c
        alvo.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(RAIZ / c, alvo)
    tiradas = limpar_readme(DESTINO)
    quebrados = links_quebrados(DESTINO)
    tamanho = sum(p.stat().st_size for p in DESTINO.rglob("*") if p.is_file())
    print(f"Cópia em {DESTINO}")
    print(f"  {len(escolhidos)} de {len(todos)} arquivos do repositório ({tamanho / 1e6:.1f} MB); "
          f"{tiradas} linha(s) do README apontavam para o que ficou de fora e foram tiradas")
    print(f"  deixados de fora: {len(todos) - len(escolhidos)} arquivos (roteiro, plano do artigo, guia, script do wireframe, modelos)")
    print(f"  links quebrados: {len(quebrados)}")
    for q in quebrados:
        print("   ", q)
    print("  .env na cópia:", "SIM (erro!)" if (DESTINO / "plataforma" / ".env").exists() else "não (correto)")
    return 0 if not quebrados else 2


if __name__ == "__main__":
    raise SystemExit(main())
