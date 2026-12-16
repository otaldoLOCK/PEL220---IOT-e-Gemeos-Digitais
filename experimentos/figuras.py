"""Gera as figuras da E11 a partir dos CSVs de experimentos/dados/ (nunca de números digitados à mão).

Saída: docs/figuras/E11-1.png … E11-4.png. Uso:  python experimentos/figuras.py
Cores (validadas para daltonismo): S azul, B2 laranja, B1 verde-água, B0 cinza tracejado; toda série tem rótulo
direto, e as tabelas de docs/experimentos.md repetem os números (o laranja e o verde-água ficam abaixo de 3:1 no
fundo branco).
"""
from __future__ import annotations

import csv
import statistics as st
from collections import defaultdict
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

RAIZ = Path(__file__).resolve().parents[1]
DADOS, FIG = RAIZ / "experimentos" / "dados", RAIZ / "docs" / "figuras"
COR = {"S": "#257de0", "B2": "#f47230", "B1": "#00b894", "B0": "#8c8c8c"}
NOME = {"S": "S · sistema", "B2": "B2 · termostato", "B1": "B1 · só fechar", "B0": "B0 · sem estufa"}
TINTA, TINTA2, GRADE = "#191919", "#666666", "#e6e6e6"
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 10, "axes.edgecolor": TINTA2,
                     "axes.labelcolor": TINTA, "xtick.color": TINTA2, "ytick.color": TINTA2,
                     "axes.spines.top": False, "axes.spines.right": False, "axes.grid": True,
                     "grid.color": GRADE, "grid.linewidth": 0.8, "axes.axisbelow": True})


def q(xs, p):
    """Percentil com interpolação linear: o mesmo de experimentos/tabelas.py."""
    xs = sorted(xs)
    k = (len(xs) - 1) * p
    i = int(k)
    return xs[i] + (xs[min(i + 1, len(xs) - 1)] - xs[i]) * (k - i)


def ler(nome):
    return list(csv.DictReader((DADOS / nome).open(encoding="utf-8")))


def mediana_por_t(linhas, config, sala):
    por_t = defaultdict(list)
    for l in linhas:
        if l["config"] == config and float(l["sala_C"]) == sala:
            por_t[int(l["t_s"])].append(float(l["T_verdade_C"]))
    ts = sorted(por_t)
    return ts, [st.median(por_t[t]) for t in ts]


def faixa(ax, x0, x1):
    ax.axhspan(48, 52, color="#257de0", alpha=0.07, lw=0)
    ax.axhline(50, color=TINTA2, lw=0.8, ls=":")
    ax.text(x1, 52.3, "alvo 50 °C ± 2", color=TINTA2, ha="right", va="bottom", fontsize=9)


def e11_1():
    """X2: as curvas de aquecimento (sala 25 °C, mediana das 10 sementes)."""
    s = ler("x2_series.csv")
    fig, ax = plt.subplots(figsize=(8, 4.2), dpi=150)
    faixa(ax, 0, 180)
    ax.plot([0, 180], [25, 25], color=COR["B0"], lw=2, ls="--")
    ax.text(178, 25.6, NOME["B0"], color=TINTA, ha="right", va="bottom", fontsize=9)
    for c in ("B1", "B2", "S"):
        ts, T = mediana_por_t(s, c, 25.0)
        ax.plot([t / 60 for t in ts], T, color=COR[c], lw=2)
        ax.text(180 + 2, T[-1] + (-1.2 if c == "B2" else 0.8 if c == "S" else 0), NOME[c], color=TINTA,
                va="center", fontsize=9)
    ax.axvline(30, color=TINTA2, lw=0.8, ls="--")
    ax.text(30.5, 27, "30 min (RNF-01)", color=TINTA2, fontsize=9)
    ax.set_xlim(0, 180)
    ax.set_ylim(20, 56)
    ax.set_xlabel("tempo desde o início da tarefa (min)")
    ax.set_ylabel("temperatura da câmara (°C)")
    ax.set_title("X2 · aquecimento do ABS com a sala a 25 °C (mediana de 10 ensaios por configuração)",
                 loc="left", fontsize=10, color=TINTA)
    fig.subplots_adjust(right=0.82)
    fig.savefig(FIG / "E11-1.png")
    plt.close(fig)


def e11_2():
    """X1: latência porta aberta → aquecedor desligado, local × pela plataforma (cada ponto é um ensaio)."""
    r = ler("x1_latencia.csv")
    grupos = [("local", "local_ms", COR["S"], "intertravamento local (nó)"),
              ("plataforma", "plataforma_ms", COR["B2"], "decisão pela plataforma")]
    fig, ax = plt.subplots(figsize=(8, 3.2), dpi=150)
    for i, (_, campo, cor, rot) in enumerate(grupos):
        v = sorted(float(x[campo]) for x in r)
        ys = [i + (k % 7 - 3) * 0.035 for k in range(len(v))]
        ax.scatter(v, ys, s=22, color=cor, edgecolor="white", linewidth=0.8, zorder=3)
        med, p95 = q(v, 0.5), q(v, 0.95)
        ax.plot([med, med], [i - 0.25, i + 0.25], color=TINTA, lw=2)
        ax.text(med, i + 0.3, f"mediana {med:.0f} ms · p95 {p95:.0f} ms", ha="center", fontsize=9, color=TINTA)
    ax.axvline(2000, color="#dc3c3d", lw=1.2, ls="--")
    ax.text(1990, 1.62, "limite RNF-03: 2 s (p95)", color=TINTA, ha="right", fontsize=9)
    ax.set_yticks([0, 1], [g[3] for g in grupos])
    ax.set_ylim(-0.6, 1.8)
    ax.set_xlim(0, 2200)
    ax.grid(axis="y", visible=False)
    ax.set_xlabel("da porta aberta até o aquecedor desligado (ms)")
    ax.set_title(f"X1 · latência na plataforma inteira a 1× (n = {len(r)} aberturas)", loc="left", fontsize=10,
                 color=TINTA)
    fig.subplots_adjust(left=0.27, bottom=0.18)
    fig.savefig(FIG / "E11-2.png")
    plt.close(fig)


def e11_3():
    """X4: porta aberta 30 s imprimindo (sala 25 °C, mediana das 10 sementes)."""
    s = ler("x4_series.csv")
    fig, ax = plt.subplots(figsize=(8, 3.8), dpi=150)
    faixa(ax, -5, 15)
    ax.axvspan(0, 0.5, color=TINTA2, alpha=0.15, lw=0)
    ax.text(0.25, 52.9, "porta aberta 30 s", ha="center", fontsize=9, color=TINTA2)
    for c in ("B2", "S"):
        ts, T = mediana_por_t(s, c, 25.0)
        x = [(t - 5400) / 60 for t in ts]
        ax.plot(x, T, color=COR[c], lw=2)
        ax.text(x[-1] + 0.2, T[-1], NOME[c], color=TINTA, va="center", fontsize=9)
    ax.set_xlim(-5, 30)
    ax.set_ylim(46, 54)
    ax.set_xlabel("minutos desde a abertura da porta")
    ax.set_ylabel("temperatura da câmara (°C)")
    ax.set_title("X4 · porta aberta durante a impressão, sala a 25 °C (mediana de 10 ensaios)", loc="left",
                 fontsize=10, color=TINTA)
    fig.subplots_adjust(right=0.83)
    fig.savefig(FIG / "E11-3.png")
    plt.close(fig)


def e11_4():
    """X3: buraco no histórico × duração da parada do Cygnus e do Orion."""
    r = ler("x3_robustez.csv")
    fig, ax = plt.subplots(figsize=(6.5, 4), dpi=150)
    ax.plot([0, 140], [0, 140], color=TINTA2, lw=0.8, ls=":")
    ax.text(100, 88, "buraco = parada", color=TINTA2, ha="left", va="top", rotation=0, fontsize=9)
    for teste, cor, rot, m in (("cygnus", COR["S"], "Cygnus parado", "o"), ("orion", COR["B2"], "Orion parado", "s")):
        p = [(float(x["parada_s"]), float(x["buraco_historico_s"])) for x in r if x["teste"] == teste
             and x["buraco_historico_s"] not in ("", "nan")]
        if p:
            ax.scatter(*zip(*p), s=40, color=cor, marker=m, edgecolor="white", linewidth=1, zorder=3, label=rot)
    ax.legend(frameon=False, loc="upper left")
    ax.set_xlim(0, 140)
    ax.set_ylim(0, max(150, max(float(x["buraco_historico_s"]) for x in r if x["buraco_historico_s"]
                                not in ("", "nan")) + 10))
    ax.set_xlabel("duração da parada (s)")
    ax.set_ylabel("maior buraco no histórico (s)")
    ax.set_title("X3 · perda no histórico durante a parada", loc="left", fontsize=10, color=TINTA)
    fig.tight_layout()
    fig.savefig(FIG / "E11-4.png")
    plt.close(fig)


if __name__ == "__main__":
    FIG.mkdir(parents=True, exist_ok=True)
    for f in (e11_1, e11_2, e11_3, e11_4):
        try:
            f()
            print(f"{f.__name__.replace('_', '-').upper()}.png gerada")
        except FileNotFoundError as e:
            print(f"{f.__name__}: falta {Path(e.filename).name}")
