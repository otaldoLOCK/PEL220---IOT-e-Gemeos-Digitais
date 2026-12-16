"""Bancada térmica dos experimentos X2 e X4 (E11): muitas repetições, sem esperar horas.

Roda a MESMA física, os MESMOS sensores e o MESMO nó do simulador (plataforma/simulador/fisica.py e
dispositivos.py, importados, não copiados), num laço de 1 s sem relógio real. O controlador (plataforma/controlador)
entra pelas suas regras térmicas, reproduzidas aqui e citadas linha a linha: alvo + correção lenta do erro de regime,
alívio pela exaustão, e o alvo mandado ao nó a cada 5 s (o período de publicação). O que fica de fora é o caminho
pela plataforma (MQTT, IoT Agent, Orion), medido à parte no X1 e no X3; e a validação "bancada × plataforma" está em
docs/experimentos.md (o tempo até 48 °C da E10, medido pela plataforma inteira).

Configurações (docs/arquitetura.md §1.5):
  B0  impressora aberta, sem estufa: a câmara fica na temperatura da sala (referência, não precisa simular)
  B1  estufa fechada, sem aquecedor, mesa a 100 °C                         → H1 "basta fechar?"
  B2  estufa com PTC e termostato liga/desliga (S1 < 48 liga, S1 > 52 desliga), sem perfis, sem plataforma, sem
      intertravamento de porta                                             → o que o controle acrescenta
  S   o sistema: nó (lei P + antecipação, intertravamentos) + regras do controlador

Repetições: salas de 18, 25 e 30 °C × 10 sementes. A semente muda o ruído dos sensores e a tolerância de fábrica de
S1 e S2 (desvio sorteado em ±0,3 °C), como numa outra unidade montada.

Uso:  python experimentos/bancada.py            (~20 s; grava experimentos/dados/x2_*.csv e x4_*.csv)
"""
from __future__ import annotations

import csv
import json
import random
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "plataforma" / "simulador"))
from dispositivos import No, criar_sensores   # noqa: E402  (o nó e os sensores do simulador)
from fisica import Fisica                      # noqa: E402  (a física do simulador)

DADOS = RAIZ / "experimentos" / "dados"
LIM = json.loads((RAIZ / "config" / "limites.json").read_text(encoding="utf-8"))
ABS = LIM["perfis_material"]["ABS"]
ALVO, MESA = float(ABS["temp_padrao"]), float(ABS["temp_mesa"])    # 50 °C e 100 °C
SALAS, SEMENTES = (18.0, 25.0, 30.0), range(1, 11)
T_SALA_REF = 25.0           # o nó não mede a sala: a antecipação supõe 25 °C (decisão 0006)
PERIODO_CTL = 5             # s: o controlador age a cada publicação do nó


class Controlador:
    """As regras térmicas de plataforma/controlador/controlador.py (método passo, estados HEATING/PRINTING)."""

    def __init__(self):
        self.estado, self.correcao, self.t_perto, self.alivio = "HEATING", 0.0, None, False

    def passo(self, t: float, T: float | None, interlock: str, dt: float) -> tuple[float, float]:
        if T is not None and self.estado == "HEATING":
            perto = abs(T - ALVO) < 1.0                                   # |T − alvo| < 1 °C por 60 s
            self.t_perto = (self.t_perto if self.t_perto is not None else t) if perto else None
            if self.t_perto is not None and t - self.t_perto >= 60:
                self.estado = "PRINTING"                                  # impressão confirmada no início
        if self.estado == "PRINTING" and T is not None and interlock == "none":
            self.correcao = max(-3.0, min(3.0, self.correcao - 0.002 * (T - ALVO) * dt))
        alvo_no = max(25.0, max(ABS["ajuste_min"] - 3, min(52.0, ALVO + self.correcao)))
        exaust = ABS["exaustao_min_pct"] / 100
        if T is not None:
            if T > ALVO + 1.0:
                self.alivio = True
            elif T < ALVO + 0.3:
                self.alivio = False
            if self.alivio:
                exaust = max(exaust, min(1.0, 0.3 * (T - ALVO)))
        return round(alvo_no, 1), exaust


def rodar(config: str, t_sala: float, semente: int, duracao_s: int, porta: tuple[int, int] | None = None,
          amostra_s: int = 30):
    """Um ensaio. Devolve a série [(t, T verdadeira, T medida, potência, porta)] amostrada e as máximas."""
    rng = random.Random(semente * 1000 + int(t_sala))
    fis = Fisica(t_sala, 55.0)
    sens = criar_sensores(rng)
    sens["S1.t"].desvio = rng.uniform(-0.3, 0.3)
    sens["S2.t"].desvio = 0.4 + rng.uniform(-0.3, 0.3)
    no = No(LIM, T_SALA_REF, 60.0)
    ctl = Controlador()
    fis.mesa_alvo = MESA                                  # procedimento do RNF-01: a mesa aquece junto com a câmara
    termostato = False
    serie, t_max, eletr_max, t48 = [], -1e9, -1e9, None
    for t in range(duracao_s):
        if porta:
            fis.porta_camara = porta[0] <= t < porta[1]
        if config == "S":
            if t % PERIODO_CTL == 0:
                L = no.leituras
                vs = [v for v in (L.get("S1.t"), L.get("S2.t")) if v is not None]
                T_ctl = sum(vs) / len(vs) if vs else None   # o controlador usa a média de S1 e S2
                alvo_no, exaust = ctl.passo(t, T_ctl, no.interlock, PERIODO_CTL)
                no.comando("setpoint", alvo_no, float(t))
                no.comando("setSpeed", round(exaust * 100), float(t))
            fis.passo(1.0, no.ssr, no.exaustao, no.circulacao, no.damper, no.silica_ligada)
            no.ler(sens, fis, 1.0, 2000 * no.exaustao, 3000 * no.circulacao)
            no.ciclo(1.0, float(t))
            medida = no.T_cam
        else:
            s1 = sens["S1.t"].ler(fis.T, 1.0)
            if config == "B2":                            # termostato: só S1, histerese larga, sem porta
                if s1 < ALVO - 2:
                    termostato = True
                elif s1 > ALVO + 2:
                    termostato = False
            fis.passo(1.0, config == "B2" and termostato, 0.0, 0.6, False, False)
            medida = s1
        t_max, eletr_max = max(t_max, fis.T), max(eletr_max, fis.t_eletr)
        if t48 is None and fis.T >= ALVO - 2:
            t48 = t                                       # M1 com a resolução do laço (1 s), não da amostragem
        if t % amostra_s == 0:
            serie.append((t, round(fis.T, 3), medida, fis.potencia_ptc, int(fis.porta_camara)))
    return serie, t_max, eletr_max, t48


def mediana_p95(xs):
    xs = sorted(x for x in xs if x == x)
    if not xs:
        return float("nan"), float("nan")
    q = lambda p: xs[0] if len(xs) == 1 else (lambda k: xs[int(k)] + (xs[min(int(k) + 1, len(xs) - 1)] - xs[int(k)])
                                              * (k - int(k)))((len(xs) - 1) * p)
    return q(0.5), q(0.95)


def metricas_x2(serie, t_max, eletr_max, t48):
    """M1–M4, M7, M8. Impressão: de 30 min (o limite do RNF-01) a 3 h, igual para todas as configurações."""
    T = {t: v for t, v, *_ in serie}
    m1 = t48 / 60 if t48 is not None else float("nan")
    imp = [v for t, v in T.items() if 1800 <= t < 10800]
    reg = [v for t, v in T.items() if 7200 <= t < 10800]               # regime: a última hora
    return {"M1_ate_48C_min": round(m1, 2),
            "M2_equilibrio_C": round(sum(v for t, v in T.items() if t >= 10200) / len([1 for t in T if t >= 10200]), 2),
            "M3_na_faixa_pct": round(100 * sum(abs(v - ALVO) <= 2 for v in imp) / len(imp), 1),
            "M4_erro_medio_C": round(sum(abs(v - ALVO) for v in imp) / len(imp), 2),
            "M4_desvio_max_C": round(max(abs(v - ALVO) for v in imp), 2),
            "M8_pico_a_pico_C": round(max(reg) - min(reg), 2),
            "M7_camara_max_C": round(t_max, 2), "M7_eletronica_max_C": round(eletr_max, 2)}


def metricas_x4(serie, abre, fecha):
    """M5: queda (T antes de abrir − mínimo); recuperação à faixa (do fechamento até alvo ± 2 °C por 60 s, o RNF-09)
    e recuperação completa (do fechamento até a menos de 0,5 °C da T de antes de abrir, por 60 s)."""
    antes = next(v for t, v, *_ in reversed(serie) if t < abre)
    depois = [(t, v) for t, v, *_ in serie if t >= abre]
    queda = antes - min(v for _, v in depois)
    rec, dentro_desde = float("nan"), None
    for t, v in depois:
        if t < fecha:
            continue
        if abs(v - ALVO) <= 2:
            dentro_desde = t if dentro_desde is None else dentro_desde
            if t - dentro_desde >= 60:
                rec = (dentro_desde - fecha) / 60
                break
        else:
            dentro_desde = None
    comp, desde = float("nan"), None
    for t, v in depois:
        if t < fecha:
            continue
        if abs(v - antes) <= 0.5:
            desde = t if desde is None else desde
            if t - desde >= 60:
                comp = (desde - fecha) / 60
                break
        else:
            desde = None
    return {"M5_queda_C": round(queda, 2), "M5_recuperacao_min": round(rec, 2),
            "M5_recuperacao_completa_min": round(comp, 2), "T_antes_C": round(antes, 2)}


def gravar(nome, linhas, campos):
    DADOS.mkdir(parents=True, exist_ok=True)
    with (DADOS / nome).open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=campos)
        w.writeheader()
        w.writerows(linhas)


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    # ---- X2: 3 h a partir da sala, mesa e aquecimento juntos ----
    series, resumo = [], []
    for config in ("B1", "B2", "S"):
        for sala in SALAS:
            for sem in SEMENTES:
                serie, tm, em, t48 = rodar(config, sala, sem, 10800)
                m = metricas_x2(serie, tm, em, t48)
                resumo.append({"config": config, "sala_C": sala, "semente": sem, **m})
                series += [{"config": config, "sala_C": sala, "semente": sem, "t_s": t, "T_verdade_C": v,
                            "T_medida_C": med, "ptc_W": p, "porta": d} for t, v, med, p, d in serie]
        print(f"X2 {config}: {len(SALAS) * len(SEMENTES)} ensaios", flush=True)
    gravar("x2_resumo.csv", resumo, list(resumo[0]))
    gravar("x2_series.csv", series, list(series[0]))

    # ---- X4: imprimindo em regime, porta aberta 30 s aos 90 min ----
    abre, fecha = 5400, 5430
    series, resumo = [], []
    for config in ("B2", "S"):
        for sala in SALAS:
            for sem in SEMENTES:
                serie, *_ = rodar(config, sala, sem, 7200, porta=(abre, fecha), amostra_s=5)
                resumo.append({"config": config, "sala_C": sala, "semente": sem, **metricas_x4(serie, abre, fecha)})
                series += [{"config": config, "sala_C": sala, "semente": sem, "t_s": t, "T_verdade_C": v,
                            "T_medida_C": med, "ptc_W": p, "porta": d} for t, v, med, p, d in serie if t >= abre - 300]
        print(f"X4 {config}: {len(SALAS) * len(SEMENTES)} ensaios", flush=True)
    gravar("x4_resumo.csv", resumo, list(resumo[0]))
    gravar("x4_series.csv", series, list(series[0]))

    # ---- resumo na tela: mediana e p95 por configuração (n = 30) ----
    for arq, campos in (("x2_resumo.csv", ("M1_ate_48C_min", "M2_equilibrio_C", "M3_na_faixa_pct", "M4_erro_medio_C",
                                           "M4_desvio_max_C", "M8_pico_a_pico_C", "M7_camara_max_C")),
                        ("x4_resumo.csv", ("M5_queda_C", "M5_recuperacao_min", "M5_recuperacao_completa_min"))):
        linhas = list(csv.DictReader((DADOS / arq).open(encoding="utf-8")))
        print(f"\n{arq}  (mediana / p95, n = 30 por configuração)")
        for config in dict.fromkeys(r["config"] for r in linhas):
            r = [l for l in linhas if l["config"] == config]
            print(f"  {config:3}" + "".join(f"  {c.split('_', 1)[1]} {mediana_p95([float(x[c]) for x in r])[0]:.2f}/"
                                            f"{mediana_p95([float(x[c]) for x in r])[1]:.2f}" for c in campos))


if __name__ == "__main__":
    main()
