"""Validação do gêmeo digital (E10): sincronização e previsão com números, e com n.

Relógio: o ensaio A (lento, ~1 h de processo) roda no relógio escolhido (--aceleracao, padrão 5×); o B e a
sincronização, sempre a 1×. Acelerado, a publicação do nó a cada 5 s REAIS vira 5·N s de processo: a 10×, uma porta
aberta por 30 s cabe entre duas publicações e some. A 5×, uma amostra a cada 25 s de processo basta para um
aquecimento que leva meia hora.
  A. aquecimento do ABS a partir da sala, com a mesa ligada desde o início, estabilização e 20 min de impressão;
  B. porta da câmara aberta por 30 s durante a impressão, e 10 min de recuperação.
Em cada um: o ESPELHO do gêmeo (o modelo com as entradas medidas, sem correção) contra a MEDIDA (média de S1 e S2):
erro RMS e desvio máximo. No A, também o tempo PREVISTO até alvo − 2 °C contra o tempo medido (H2, RNF-01).
Depois, a 1× por 2 min: a SINCRONIZAÇÃO, ou seja, a idade do dado no Orion e a diferença entre a temperatura que o
Orion mostra e a verdade do simulador ("três visões", Aula 8), em mediana e p95.

O gêmeo nunca lê a verdade do simulador; só este teste a lê, para medir.
Uso (com a plataforma no ar):  python plataforma/gemeo/testar_gemeo.py [--aceleracao 1]
Grava os números em plataforma/gemeo/resultado_validacao_<N>x.json. Só biblioteca padrão.
"""
from __future__ import annotations

import argparse
import json
import math
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ORION, SIM, CTL, GEM = "http://127.0.0.1:1026", "http://127.0.0.1:8080", "http://127.0.0.1:5001", "http://127.0.0.1:5002"
CAB = {"fiware-service": "fei", "fiware-servicepath": "/pel220"}
ACEL = 1.0
AQUI = Path(__file__).resolve().parent
resultados: list[tuple[str, bool]] = []


def http(metodo, url, corpo=None, cab=None):
    dados = json.dumps(corpo).encode() if corpo is not None else None
    h = dict(cab or {})
    if dados is not None:
        h["Content-Type"] = "application/json"
    try:
        with urllib.request.urlopen(urllib.request.Request(url, data=dados, method=metodo, headers=h), timeout=10) as r:
            t = r.read().decode()
            return r.status, (json.loads(t) if t else None)
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode()


def sim(**a): return http("POST", f"{SIM}/acao", a)[1]
def ctl(**a): return http("POST", f"{CTL}/acao", a)[1]
def gem(**a): return http("POST", f"{GEM}/acao", a)[1]
def g(): return http("GET", f"{GEM}/status")[1]
def c(): return http("GET", f"{CTL}/status")[1]
def verdade(): return http("GET", f"{SIM}/estado")[1]["verdade"]


def relogio(fator):
    for f in (sim, ctl, gem):
        f(acao="aceleracao", valor=fator)


def esperar(cond, limite, passo=0.5):
    t0 = time.time()
    while time.time() - t0 < limite:
        try:
            v = cond()
        except (KeyError, TypeError, AttributeError):
            v = None
        if v:
            return v
        time.sleep(passo)
    return None


def checar(nome, ok, detalhe=""):
    resultados.append((nome, bool(ok)))
    print(f"  {'✓' if ok else '✗'} {nome}" + (f" — {detalhe}" if detalhe else ""), flush=True)


def pct(xs, p):
    xs = sorted(xs)
    if not xs:
        return float("nan")
    k = (len(xs) - 1) * p / 100
    i = int(k)
    return xs[i] + (xs[min(i + 1, len(xs) - 1)] - xs[i]) * (k - i)


def metricas(amostras):
    """amostras: lista de (espelho, medida). Devolve RMS, máximo |erro|, viés e n."""
    erros = [e - m for e, m in amostras]
    return {"n": len(erros), "rms_c": round(math.sqrt(sum(x * x for x in erros) / len(erros)), 3),
            "max_abs_c": round(max(abs(x) for x in erros), 3), "vies_c": round(sum(erros) / len(erros), 3)}


def coletar(segundos_processo, amostras, ate=None):
    """Amostras de espelho, medida e verdade, uma por segundo real, durante segundos_processo de processo."""
    t0 = time.time()
    while time.time() - t0 < segundos_processo / ACEL:
        s = g()
        if s["espelho"] is not None and s["medida"] is not None:
            amostras.append((s["espelho"], s["medida"], verdade()["T_camara"], s["espelho_desde_s"]))
        if ate and ate():
            return
        time.sleep(1)


def main():
    global ACEL
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--aceleracao", type=float, default=5.0)
    ACEL = ap.parse_args().aceleracao
    saida = AQUI / f"resultado_validacao_{ACEL:g}x.json"
    print(f"Validação do gêmeo (E10) · ensaios a {ACEL:g}× · sincronização a 1×\n")
    res = {"data": datetime.now().isoformat(timespec="seconds"), "aceleracao_ensaio_A": ACEL, "aceleracao_ensaio_B_e_sinc": 1}

    print("0. Preparação: estufa ociosa e fria")
    sim(acao="rearmar"); sim(acao="porta_camara", aberta=False); sim(acao="parar_impressao"); sim(acao="t_sala", valor=25)
    ctl(acao="encerrar")
    relogio(60)
    fria = esperar(lambda: c()["estado"] == "IDLE" and verdade()["T_camara"] < 26.0, 300, 2)
    checar("ociosa e a menos de 1 °C da sala", fria, f"câmara {verdade()['T_camara']:.2f} °C")
    st, tw = http("GET", f"{ORION}/v2/entities/urn:ngsi-ld:EnclosureTwin:001", cab=CAB)
    checar("EnclosureTwin:001 no Orion, com unidades", st == 200 and tw["predictedTemperature"]["metadata"]
           ["unitCode"]["value"] == "CEL", ", ".join(k for k in tw if k not in ("id", "type")) if st == 200 else st)
    checar("sala estimada pelo gêmeo ≈ 25 °C", abs(g()["t_sala_estimada"] - 25) < 0.6, f"{g()['t_sala_estimada']} °C")
    relogio(ACEL)

    print(f"A. Aquecimento do ABS e começo da impressão ({ACEL:g}×)")
    # procedimento do RNF-01: manda imprimir (a mesa aquece) e confirma junto com o início da tarefa
    ctl(acao="iniciar", material="ABS", duracao_min=120)
    sim(acao="imprimir", material="ABS")
    ctl(acao="confirmar")
    s = esperar(lambda: (lambda x: x if x["entradas"]["modo"] == "HEATING" and x["entradas"]["mesa_alvo"]
                         and x["ate_alvo_s"] else None)(g()), 60)
    previsto = s["ate_alvo_s"] + (s["espelho_desde_s"] or 0) if s else None   # contado desde o início da tarefa
    checar("o gêmeo reinicia o espelho e prevê o tempo até 48 °C, com a mesa", previsto,
           f"previsto {previsto / 60:.1f} min" if previsto else "sem previsão")
    amostras_a: list = []
    medido = None
    t0 = time.time()
    while time.time() - t0 < 5400 / ACEL:                      # até 90 min de processo
        coletar(ACEL, amostras_a)
        if medido is None and amostras_a and amostras_a[-1][1] >= 48.0:
            medido = amostras_a[-1][3]
        if c()["estado"] in ("STABLE", "PRINTING"):
            break
    t_estavel = (time.time() - t0) * ACEL / 60
    checar("chega a STABLE", c()["estado"] in ("STABLE", "PRINTING"), f"{t_estavel:.0f} min de processo")
    checar("RNF-01: 48 °C em até 30 min, com a mesa", medido is not None and medido <= 1800,
           f"{medido / 60:.1f} min" if medido else "não chegou")
    erro_rel = abs(previsto - medido) / medido if previsto and medido else None
    checar("tempo até alvo − 2 °C: previsão a menos de 20 % da medida", erro_rel is not None and erro_rel < 0.2,
           f"previsto {previsto / 60:.1f} min · medido {medido / 60:.1f} min · erro {100 * erro_rel:.0f} %"
           if erro_rel is not None else "não mediu")
    esperar(lambda: c()["estado"] == "PRINTING", 120)
    coletar(600, amostras_a)                                    # 10 min de impressão: as previsões já incluem a mesa
    erros_prev = []
    t1 = time.time()
    while time.time() - t1 < 600 / ACEL:                        # +10 min: erro das previsões feitas já imprimindo
        s = g()
        if s["erro_previsao"] is not None:
            erros_prev.append(abs(s["erro_previsao"]))
        coletar(max(ACEL * 5, 5), amostras_a)
    ma = metricas([(e, m) for e, m, _, _ in amostras_a])
    mv = metricas([(e, v) for e, _, v, _ in amostras_a])
    checar("espelho × medida no ensaio A: RMS < 1 °C", ma["rms_c"] < 1.0,
           f"RMS {ma['rms_c']} °C · máx {ma['max_abs_c']} °C · viés {ma['vies_c']} °C · n = {ma['n']}")
    res["ensaio_A"] = {"espelho_x_medida": ma, "espelho_x_verdade": mv,
                       "ate_alvo_previsto_min": round(previsto / 60, 2) if previsto else None,
                       "ate_alvo_medido_min": round(medido / 60, 2) if medido else None,
                       "ate_estavel_min": round(t_estavel, 1),
                       "erro_relativo_ate_alvo": round(erro_rel, 3) if erro_rel is not None else None,
                       "erro_previsao_10min_mediana_c": round(pct(erros_prev, 50), 3) if erros_prev else None,
                       "erro_previsao_10min_n": len(erros_prev)}
    checar("previsão a 10 min em regime: erro mediano < 0,5 °C", erros_prev and pct(erros_prev, 50) < 0.5,
           f"mediana {pct(erros_prev, 50):.2f} °C · n = {len(erros_prev)}" if erros_prev else "sem dados")

    print("B. Porta aberta 30 s imprimindo (sempre 1×: acelerado, a porta cabe entre duas publicações)")
    relogio(1)
    ACEL = 1.0
    gem(acao="reiniciar_espelho")
    time.sleep(1)
    amostras_b: list = []
    coletar(30, amostras_b)
    sim(acao="porta_camara", aberta=True)
    coletar(30, amostras_b)                                     # 30 s de processo
    sim(acao="porta_camara", aberta=False)
    coletar(600, amostras_b)                                    # 10 min de recuperação
    mb = metricas([(e, m) for e, m, _, _ in amostras_b])
    queda_med = amostras_b[0][1] - min(m for _, m, _, _ in amostras_b)
    queda_esp = amostras_b[0][0] - min(e for e, _, _, _ in amostras_b)
    checar("espelho × medida no ensaio B: RMS < 1 °C", mb["rms_c"] < 1.0,
           f"RMS {mb['rms_c']} °C · máx {mb['max_abs_c']} °C · n = {mb['n']}")
    checar("a queda com a porta aberta é prevista", abs(queda_med - queda_esp) < 1.0,
           f"medida −{queda_med:.2f} °C · espelho −{queda_esp:.2f} °C")
    res["ensaio_B"] = {"espelho_x_medida": mb, "queda_medida_c": round(queda_med, 2),
                       "queda_espelho_c": round(queda_esp, 2)}

    print("C. Sincronização a 1× (2 min, uma amostra por segundo)")
    relogio(1)
    time.sleep(3)
    idades, difs, idades_gemeo = [], [], []
    t0 = time.time()
    while time.time() - t0 < 120:
        _, o = http("GET", f"{ORION}/v2/entities/urn:ngsi-ld:ChamberSensor:001?attrs=temperature,dateObserved",
                    cab=CAB)
        v = verdade()["T_camara"]
        ts = datetime.fromisoformat(o["dateObserved"]["value"].replace("Z", "+00:00"))
        idades.append((datetime.now(timezone.utc) - ts).total_seconds())
        difs.append(abs(o["temperature"]["value"] - v))
        gi = g()["idade_medida_s"]
        if gi is not None:
            idades_gemeo.append(gi)
        time.sleep(1)
    sinc = {"n": len(idades),
            "idade_orion_s": {"mediana": round(pct(idades, 50), 2), "p95": round(pct(idades, 95), 2)},
            "idade_no_gemeo_s": {"mediana": round(pct(idades_gemeo, 50), 2), "p95": round(pct(idades_gemeo, 95), 2)},
            "orion_menos_verdade_c": {"mediana": round(pct(difs, 50), 3), "p95": round(pct(difs, 95), 3)}}
    res["sincronizacao"] = sinc
    checar("idade do dado no Orion: p95 ≤ 6 s (publicação a cada 5 s)", sinc["idade_orion_s"]["p95"] <= 6,
           f"mediana {sinc['idade_orion_s']['mediana']} s · p95 {sinc['idade_orion_s']['p95']} s · n = {sinc['n']}")
    checar("idade no gêmeo ≈ idade no Orion (a notificação não atrasa)",
           sinc["idade_no_gemeo_s"]["p95"] <= sinc["idade_orion_s"]["p95"] + 1,
           f"mediana {sinc['idade_no_gemeo_s']['mediana']} s · p95 {sinc['idade_no_gemeo_s']['p95']} s")
    checar("Orion × verdade: p95 < 0,5 °C", sinc["orion_menos_verdade_c"]["p95"] < 0.5,
           f"mediana {sinc['orion_menos_verdade_c']['mediana']} °C · p95 {sinc['orion_menos_verdade_c']['p95']} °C")

    print("\nVoltando ao normal: tarefa encerrada, impressora parada, relógio 1×")
    ctl(acao="encerrar"); sim(acao="parar_impressao")
    relogio(60)
    esperar(lambda: c()["estado"] == "IDLE", 120, 2)
    relogio(1)
    saida.write_text(json.dumps(res, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"números gravados em {saida.name}")
    falhas = [n for n, ok in resultados if not ok]
    print(f"\n{'OK' if not falhas else 'FALHOU'}: {len(resultados) - len(falhas)}/{len(resultados)} verificações")
    return 1 if falhas else 0


if __name__ == "__main__":
    sys.exit(main())
