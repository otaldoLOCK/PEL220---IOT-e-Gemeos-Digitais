"""Gera a figura E12-2 a partir de plataforma/seguranca/dados/falsificacao_series.csv (rode antes testar_falsificacao.py).

Saída: docs/figuras/E12-2.png. Uso:  python plataforma/seguranca/figura.py      (sem -I: o matplotlib fica no site do usuário)
Mesmas cores e estilo da E11 (experimentos/figuras.py): sistema azul, contrafactual cinza tracejado, limites em vermelho.
"""
from __future__ import annotations

import csv
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

AQUI = Path(__file__).resolve().parent
FIG = AQUI.parents[1] / "docs" / "figuras"
AZUL, LARANJA, CINZA, VERMELHO = "#257de0", "#f47230", "#8c8c8c", "#dc3c3d"
TINTA, TINTA2, GRADE = "#191919", "#666666", "#e6e6e6"
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 10, "axes.edgecolor": TINTA2,
                     "axes.labelcolor": TINTA, "xtick.color": TINTA2, "ytick.color": TINTA2,
                     "axes.spines.top": False, "axes.spines.right": False, "axes.grid": True,
                     "grid.color": GRADE, "grid.linewidth": 0.8, "axes.axisbelow": True})


def serie(linhas, ensaio, variante, campo="T_verdade_C"):
    sel = [l for l in linhas if l["ensaio"] == ensaio and l["variante"] == variante]
    return [int(l["t_s"]) / 60 for l in sel], [float(l[campo]) for l in sel]


def limite(ax, y, texto, x):
    ax.axhline(y, color=VERMELHO, lw=1, ls="--")
    ax.text(x, y + 0.6, texto, color=TINTA, ha="right", va="bottom", fontsize=9)


def main():
    linhas = list(csv.DictReader((AQUI / "dados" / "falsificacao_series.csv").open(encoding="utf-8")))
    fig, (a, b) = plt.subplots(1, 2, figsize=(11, 4.4), dpi=150, gridspec_kw={"wspace": 0.28})

    # (a) F2: a plataforma vê 30 °C; o atacante mantém o alvo no máximo que o nó aceita
    t, T = serie(linhas, "F2", "sala 25")
    a.plot([t[0], t[-1]], [30, 30], color=LARANJA, lw=2, ls="--")
    a.text(t[-1], 30.8, "o que a plataforma vê (falso): 30 °C", color=TINTA, ha="right", va="bottom", fontsize=9)
    a.plot(t, T, color=AZUL, lw=2)
    a.text(45, 53.6, f"câmara real (máx {max(T):.1f} °C)", color=TINTA, ha="left", va="bottom", fontsize=9)
    limite(a, 55, "alerta 55 °C", t[-1])
    a.axhline(52, color=TINTA2, lw=0.8, ls=":")
    a.text(t[-1], 51.5, "maior alvo que o nó aceita: 52 °C", color=TINTA2, ha="right", va="top", fontsize=9)
    a.set_xlim(0, t[-1]); a.set_ylim(20, 60)
    a.set_xlabel("tempo (min)"); a.set_ylabel("temperatura da câmara (°C)")
    a.set_title("(a) F2 · temperatura falsa + comandos no máximo", loc="left", fontsize=10, color=TINTA)

    # (b) F4: firmware trocado (SSR sempre ligado), estufa bem isolada (UA 3,0 W/K), sala 25 °C
    t1, T1 = serie(linhas, "F4", "UA 3 sala 25 sem KSD301")
    t2, T2 = serie(linhas, "F4", "UA 3 sala 25 com KSD301")
    b.plot(t1, T1, color=CINZA, lw=2, ls="--")
    b.text(t1[-1], T1[-1] + 1.0, f"sem KSD301 (contrafactual): {max(T1):.0f} °C", color=TINTA, ha="right",
           va="bottom", fontsize=9)
    b.plot(t2, T2, color=AZUL, lw=1.6)
    b.text(t2[-1], 50.5, "com KSD301: abre a 70 °C, fecha a 55 °C", color=TINTA, ha="right", va="top", fontsize=9)
    limite(b, 70, "KSD301 70 °C", t1[-1] * 0.42)
    b.set_xlim(0, t1[-1]); b.set_ylim(20, 100)
    b.set_xlabel("tempo (min)"); b.set_ylabel("temperatura da câmara (°C)")
    b.set_title("(b) F4 · firmware trocado: só o hardware protege", loc="left", fontsize=10, color=TINTA)

    FIG.mkdir(parents=True, exist_ok=True)
    fig.savefig(FIG / "E12-2.png", bbox_inches="tight", facecolor="white")
    print("gravado docs/figuras/E12-2.png")


if __name__ == "__main__":
    main()
