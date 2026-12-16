"""Gera, a partir dos CSVs, as tabelas (mediana / p95, com n) de docs/experimentos.md, em Markdown.

Uso:  python experimentos/tabelas.py > experimentos/tabelas.md      (e copiar para o documento)
"""
from __future__ import annotations

import csv
import sys
from pathlib import Path

DADOS = Path(__file__).resolve().parent / "dados"


def ler(nome):
    p = DADOS / nome
    return list(csv.DictReader(p.open(encoding="utf-8"))) if p.exists() else []


def q(xs, p):
    xs = sorted(xs)
    if not xs:
        return float("nan")
    k = (len(xs) - 1) * p
    i = int(k)
    return xs[i] + (xs[min(i + 1, len(xs) - 1)] - xs[i]) * (k - i)


def fmt(xs, casas=1):
    v = [x for x in xs if x == x]
    if not v:
        return "não chega"
    falta = len(xs) - len(v)
    s = f"{q(v, .5):.{casas}f} / {q(v, .95):.{casas}f}".replace(".", ",")
    return s + (f" ({falta} não chegam)" if falta else "")


def tabela_por_sala(linhas, configs, metricas, titulo):
    print(f"\n**{titulo}** Mediana / p95; *n* = 10 por sala, 30 no total.\n")
    print("| Config. | Sala | " + " | ".join(m[1] for m in metricas) + " |")
    print("|---|---|" + "---|" * len(metricas))
    for c in configs:
        for sala in ("18.0", "25.0", "30.0", None):
            r = [l for l in linhas if l["config"] == c and (sala is None or l["sala_C"] == sala)]
            rot = f"{float(sala):.0f} °C" if sala else "**todas**"
            print(f"| {c} | {rot} | " + " | ".join(fmt([float(x[m[0]]) for x in r], m[2]) for m in metricas) + " |")


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    x2 = ler("x2_resumo.csv")
    if x2:
        tabela_por_sala(x2, ("B1", "B2", "S"), [
            ("M1_ate_48C_min", "M1 até 48 °C (min)", 1), ("M2_equilibrio_C", "M2 equilíbrio (°C)", 1),
            ("M3_na_faixa_pct", "M3 na faixa (%)", 1), ("M4_erro_medio_C", "M4 erro médio (°C)", 2),
            ("M4_desvio_max_C", "M4 desvio máx. (°C)", 1), ("M8_pico_a_pico_C", "M8 pico a pico (°C)", 2),
            ("M7_camara_max_C", "M7 câmara máx. (°C)", 1)], "Tabela X2.")
    x4 = ler("x4_resumo.csv")
    if x4:
        tabela_por_sala(x4, ("B2", "S"), [
            ("M5_queda_C", "M5 queda (°C)", 2), ("M5_recuperacao_min", "M5 volta à faixa (min)", 1),
            ("M5_recuperacao_completa_min", "volta a ± 0,5 °C de antes (min)", 1)], "Tabela X4.")
    x1 = ler("x1_latencia.csv")
    if x1:
        print(f"\n**Tabela X1.** Mediana / p95 / máximo, em ms; *n* = {len(x1)} aberturas.\n")
        print("| Caminho | Mediana | p95 | Máx. |")
        print("|---|---|---|---|")
        for c, rot in (("local_ms", "local: porta → nó corta o PTC"),
                       ("ctl_ms", "porta → o controlador sabe (DOOR_OPEN)"),
                       ("comando_ms", "comando no Orion → o nó aplica"),
                       ("plataforma_ms", "**pela plataforma** (as duas somadas)")):
            v = [float(x[c]) for x in x1]
            print(f"| {rot} | {q(v, .5):.0f} | {q(v, .95):.0f} | {max(v):.0f} |")
    x3 = ler("x3_robustez.csv")
    if x3:
        print("\n**Tabela X3.** Uma linha por ensaio.\n")
        print("| Parada | Duração (s) | # | Buraco no histórico (s) | Porta: corte (ms) | Watchdog (s) | T máx. (°C) | "
              "Volta (s) | Controlador depois |")
        print("|---|---|---|---|---|---|---|---|---|")
        for x in x3:
            volta = x["orion_volta_s"] or x["volta_s"]
            x = {k: (v.replace(".", ",") if k != "teste" else v) for k, v in x.items()}
            volta = volta.replace(".", ",")
            print(f"| {x['teste'].capitalize()} | {x['parada_s']} | {x['repeticao']} | {x['buraco_historico_s']} | "
                  f"{x['porta_corte_ms'] or '—'} | {x['watchdog_s'] or '—'} | {x['T_max_C'] or '—'} | {volta} | "
                  f"{'mudou' if x['controle_mudou'] == '1' else 'igual' if x['controle_mudou'] == '0' else x['controle_mudou']} |")


if __name__ == "__main__":
    main()
