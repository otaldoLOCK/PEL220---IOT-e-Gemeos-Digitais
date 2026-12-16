"""X1 (E11): latência porta aberta → aquecedor desligado. Intertravamento LOCAL × decisão PELA PLATAFORMA.

Na plataforma inteira, a 1× (latência se mede em tempo real, nunca acelerada). Com uma tarefa ABS aquecendo
(PTC ligado), cada ensaio abre a porta da câmara no simulador e mede, com consultas a cada ~10 ms:
  local       abertura → o nó corta o PTC (interlock "door", potência 0)      ← o caminho do projeto
  ctl         abertura → o controlador sabe (estado DOOR_OPEN): nó → MQTT → IoT Agent → Orion → notificação
  comando     um comando mandado ao Orion do jeito do controlador (PATCH) → o nó o aplica: Orion → IoT Agent → MQTT
  plataforma  ctl + comando: quanto levaria se o corte fosse decidido pela plataforma (o baseline)
O comando de teste é a exaustão a 5 % (não atrapalha o aquecimento); o caminho é o mesmo de um setpoint 0.

Uso (plataforma no ar):  python experimentos/x1_latencia.py [--n 30]      grava experimentos/dados/x1_latencia.csv
"""
from __future__ import annotations

import argparse
import csv
import json
import random
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ORION, SIM, CTL = "http://127.0.0.1:1026", "http://127.0.0.1:8080", "http://127.0.0.1:5001"
CAB = {"fiware-service": "fei", "fiware-servicepath": "/pel220", "Content-Type": "application/json"}
SAIDA = Path(__file__).resolve().parent / "dados" / "x1_latencia.csv"


def http(metodo, url, corpo=None, cab=None):
    dados = json.dumps(corpo).encode() if corpo is not None else None
    h = dict(cab or {})
    if dados is not None:
        h.setdefault("Content-Type", "application/json")
    with urllib.request.urlopen(urllib.request.Request(url, data=dados, method=metodo, headers=h), timeout=10) as r:
        t = r.read().decode()
        return r.status, (json.loads(t) if t else None)


def sim(**a): return http("POST", f"{SIM}/acao", a)[1]


def ctl(**a):
    try:
        return http("POST", f"{CTL}/acao", a)[1]
    except urllib.error.HTTPError as e:                  # 400 = ação recusada no estado atual (ex.: encerrar em IDLE)
        return e.read().decode()
def no(): return http("GET", f"{SIM}/estado")[1]["no"]
def estado_ctl(): return http("GET", f"{CTL}/status")[1]["estado"]


def exaustao(pct):
    """O mesmo PATCH que o controlador faz (controlador.py, comandar)."""
    return http("PATCH", f"{ORION}/v2/entities/urn:ngsi-ld:Fan:001/attrs?type=Fan",
                {"setSpeed": {"type": "command", "value": pct}}, CAB)[0]


def esperar(cond, limite=30.0):
    t0 = time.perf_counter()
    while time.perf_counter() - t0 < limite:
        if cond():
            return True
        time.sleep(0.05)
    return False


def pct(xs, p):
    xs = sorted(xs)
    k = (len(xs) - 1) * p / 100
    i = int(k)
    return xs[i] + (xs[min(i + 1, len(xs) - 1)] - xs[i]) * (k - i)


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=30)
    n = ap.parse_args().n
    print(f"X1 · latência porta → aquecedor desligado · n = {n} · relógio 1×")
    for f in (sim, ctl):
        f(acao="aceleracao", valor=1)
    sim(acao="porta_camara", aberta=False); sim(acao="rearmar")
    if estado_ctl() not in ("HEATING", "STABLE", "PRINTING"):
        ctl(acao="encerrar"); time.sleep(2)
        ctl(acao="iniciar", material="ABS", duracao_min=120)
    esperar(lambda: no()["potencia_pct"] > 0, 30)
    linhas, rng = [], random.Random(11)
    for i in range(1, n + 1):
        if not esperar(lambda: no()["potencia_pct"] > 0 and estado_ctl() != "DOOR_OPEN", 60):
            print("  PTC não religou; ensaio pulado"); continue
        time.sleep(rng.uniform(0.0, 1.0))                 # sorteia a fase em relação ao ciclo de 1 s do nó
        t_local = t_ctl = t_envio = t_cmd = None
        polls = 0
        t0 = time.perf_counter()
        sim(acao="porta_camara", aberta=True)
        while time.perf_counter() - t0 < 30 and t_cmd is None:
            agora = time.perf_counter()
            if t_local is None:
                x = no()
                if x["interlock"] == "door" and x["potencia_pct"] == 0:
                    t_local = time.perf_counter()
            if t_ctl is None and estado_ctl() == "DOOR_OPEN":
                t_ctl = time.perf_counter()
                t_envio = time.perf_counter()
                exaustao(5)
            if t_envio is not None and t_cmd is None and no()["exaustao_pct"] == 5:
                t_cmd = time.perf_counter()
            polls += 1
        dur = time.perf_counter() - t0
        sim(acao="porta_camara", aberta=False)
        exaustao(0)
        if None in (t_local, t_ctl, t_cmd):
            print(f"  {i:2}: incompleto"); continue
        r = {"ensaio": i, "local_ms": round(1000 * (t_local - t0)), "ctl_ms": round(1000 * (t_ctl - t0)),
             "comando_ms": round(1000 * (t_cmd - t_envio)),
             "plataforma_ms": round(1000 * ((t_ctl - t0) + (t_cmd - t_envio))),
             "consulta_ms": round(1000 * dur / max(1, polls), 1)}
        linhas.append(r)
        print(f"  {i:2}: local {r['local_ms']:5} ms · controlador sabe {r['ctl_ms']:5} ms · comando {r['comando_ms']:5} ms"
              f" · plataforma {r['plataforma_ms']:5} ms", flush=True)
        esperar(lambda: no()["exaustao_pct"] == 0, 10)
        time.sleep(3)
    SAIDA.parent.mkdir(parents=True, exist_ok=True)
    with SAIDA.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(linhas[0]))
        w.writeheader()
        w.writerows(linhas)
    print(f"\nn = {len(linhas)}  (mediana / p95, ms)")
    for c in ("local_ms", "ctl_ms", "comando_ms", "plataforma_ms"):
        v = [r[c] for r in linhas]
        print(f"  {c:14} {pct(v, 50):7.0f} / {pct(v, 95):7.0f}   (mín {min(v)}, máx {max(v)})")
    ctl(acao="encerrar")
    print(f"gravado em {SAIDA.relative_to(SAIDA.parents[2])}")


if __name__ == "__main__":
    main()
