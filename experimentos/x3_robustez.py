"""X3 (E11): robustez. O que acontece com o Cygnus ou o Orion parados enquanto a estufa aquece?

Na plataforma inteira, a 1× (as paradas e os tempos são reais). Com uma tarefa ABS ativa:
  Cygnus parado 30, 60 e 120 s (3 vezes cada) → o buraco no histórico (MySQL) contra a duração da parada; o controle
      não deveria perceber nada.
  Orion parado 30 e 90 s (3 vezes cada) → aos 10 s de parada, a porta da câmara abre por 10 s: o nó ainda corta o PTC?
      Em quanto tempo? Com 90 s, o watchdog do nó (60 s sem comando) deve desligar o aquecimento sozinho ("comms").
      Mede-se ainda a temperatura máxima da câmara durante a parada, quanto tempo a plataforma leva para voltar
      (o Orion responder e o dado da câmara estar fresco) e o buraco no histórico.
Os contêineres são parados com `docker stop` e religados com `docker start` (os dados persistem: decisão 0003).

Uso (plataforma no ar):  python experimentos/x3_robustez.py     grava experimentos/dados/x3_robustez.csv (~25 min)
"""
from __future__ import annotations

import csv
import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ORION, SIM, CTL = "http://127.0.0.1:1026", "http://127.0.0.1:8080", "http://127.0.0.1:5001"
CAB = {"fiware-service": "fei", "fiware-servicepath": "/pel220"}
RAIZ = Path(__file__).resolve().parents[1]
SAIDA = RAIZ / "experimentos" / "dados" / "x3_robustez.csv"
TABELA = "`pel220_urn_ngsi-ld_ChamberSensor_001_ChamberSensor`"


def senha():
    if os.getenv("MYSQL_SENHA"):
        return os.environ["MYSQL_SENHA"]
    for linha in (RAIZ / "plataforma" / ".env").read_text(encoding="utf-8").splitlines():
        if linha.startswith("MYSQL_SENHA="):
            return linha.split("=", 1)[1].strip()
    sys.exit("MYSQL_SENHA não encontrada (plataforma/.env)")


SENHA = senha()


def sql(consulta):
    r = subprocess.run(["docker", "exec", "-e", f"MYSQL_PWD={SENHA}", "estufa-mysql", "mysql", "-uroot", "-N", "-B",
                        "fei", "-e", consulta], capture_output=True, text=True, encoding="utf-8")
    if r.returncode:
        raise RuntimeError(r.stderr.strip())
    return [l.split("\t") for l in r.stdout.splitlines()]


def http(metodo, url, corpo=None, cab=None, timeout=5):
    dados = json.dumps(corpo).encode() if corpo is not None else None
    h = dict(cab or {})
    if dados is not None:
        h["Content-Type"] = "application/json"
    try:
        with urllib.request.urlopen(urllib.request.Request(url, data=dados, method=metodo, headers=h),
                                    timeout=timeout) as r:
            t = r.read().decode()
            return r.status, (json.loads(t) if t else None)
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode()
    except (urllib.error.URLError, ConnectionError, TimeoutError, OSError):
        return None, None


def sim(**a): return http("POST", f"{SIM}/acao", a)[1]
def ctl(**a): return http("POST", f"{CTL}/acao", a)[1]
def no(): return http("GET", f"{SIM}/estado")[1]
def estado_ctl(): return (http("GET", f"{CTL}/status")[1] or {}).get("estado")
def docker(*a): subprocess.run(["docker", *a], capture_output=True, text=True)


def idade_orion():
    st, e = http("GET", f"{ORION}/v2/entities/urn:ngsi-ld:ChamberSensor:001?attrs=dateObserved&options=keyValues",
                 cab=CAB, timeout=2)
    if st != 200:
        return None
    ts = datetime.fromisoformat(e["dateObserved"].replace("Z", "+00:00"))
    return (datetime.now(timezone.utc) - ts).total_seconds()


def buraco(t_ini_ms, t_fim_ms):
    """Maior intervalo entre linhas consecutivas da temperatura de S1 no histórico, na janela dada (s)."""
    ts = [int(l[0]) for l in sql(f"SELECT CAST(recvTimeTs AS UNSIGNED) FROM {TABELA} WHERE attrName='temperature' "
                                  f"AND CAST(recvTimeTs AS UNSIGNED) BETWEEN {t_ini_ms} AND {t_fim_ms} ORDER BY 1")]
    if len(ts) < 2:
        return float("nan"), len(ts)
    return max(b - a for a, b in zip(ts, ts[1:])) / 1000, len(ts)


def garantir_tarefa():
    sim(acao="aceleracao", valor=1); ctl(acao="aceleracao", valor=1)
    sim(acao="porta_camara", aberta=False)
    if estado_ctl() not in ("HEATING", "STABLE", "PRINTING"):
        sim(acao="rearmar")
        ctl(acao="encerrar"); time.sleep(2)
        ctl(acao="iniciar", material="ABS", duracao_min=240)
        sim(acao="imprimir", material="ABS"); ctl(acao="confirmar")
    t0 = time.time()
    while time.time() - t0 < 60 and not ((no() or {}).get("no", {}).get("potencia_pct", 0) > 0
                                         and estado_ctl() in ("HEATING", "STABLE", "PRINTING")):
        time.sleep(1)


def cygnus(dur, rep):
    garantir_tarefa()
    est_antes = estado_ctl()
    t_ini = int(time.time() * 1000)
    docker("stop", "estufa-cygnus")
    t_parou = time.time()
    while time.time() - t_parou < dur:
        time.sleep(1)
    docker("start", "estufa-cygnus")
    t_volta = time.time()
    while time.time() - t_volta < 120:                   # o Cygnus aceita notificações de novo?
        st, _ = http("GET", "http://127.0.0.1:5080/v1/version", timeout=2)
        if st == 200:
            break
        time.sleep(1)
    pronto = time.time() - t_volta
    time.sleep(40)                                       # deixa o Orion reenviar e as linhas entrarem
    b, n = buraco(t_ini - 30000, int(time.time() * 1000))
    return {"teste": "cygnus", "parada_s": dur, "repeticao": rep, "buraco_historico_s": round(b, 1),
            "linhas_janela": n, "volta_s": round(pronto, 1), "controle_mudou": int(estado_ctl() != est_antes),
            "porta_corte_ms": "", "watchdog_s": "", "T_max_C": "", "orion_volta_s": ""}


def orion(dur, rep):
    garantir_tarefa()
    t_ini = int(time.time() * 1000)
    docker("stop", "estufa-orion")
    t_parou = time.time()
    corte_ms, watchdog, t_max, porta_aberta = None, None, -1e9, False
    while time.time() - t_parou < dur:
        e = no() or {}
        x, v = e.get("no", {}), e.get("verdade", {})
        t_max = max(t_max, v.get("T_camara", -1e9))
        dt = time.time() - t_parou
        if 10 <= dt < 20 and not porta_aberta:           # porta aberta 10 s com o Orion fora
            porta_aberta, t_porta = True, time.perf_counter()
            sim(acao="porta_camara", aberta=True)
        if porta_aberta and corte_ms is None and x.get("interlock") == "door" and x.get("potencia_pct") == 0:
            corte_ms = round(1000 * (time.perf_counter() - t_porta))
        if porta_aberta and dt >= 20:
            sim(acao="porta_camara", aberta=False)
            porta_aberta = None                          # fechada; não abre de novo
        if watchdog is None and x.get("interlock") == "comms":
            watchdog = round(dt, 1)
        time.sleep(0.05 if porta_aberta else 0.5)
    if porta_aberta:
        sim(acao="porta_camara", aberta=False)
    docker("start", "estufa-orion")
    t_volta = time.time()
    while time.time() - t_volta < 180:                   # o dado da câmara fresco de novo no Orion
        a = idade_orion()
        if a is not None and a < 10:
            break
        time.sleep(1)
    volta = time.time() - t_volta
    time.sleep(45)
    b, n = buraco(t_ini - 30000, int(time.time() * 1000))
    est = estado_ctl()
    return {"teste": "orion", "parada_s": dur, "repeticao": rep, "buraco_historico_s": round(b, 1),
            "linhas_janela": n, "volta_s": "", "controle_mudou": est or "sem resposta",
            "porta_corte_ms": corte_ms if corte_ms is not None else "não cortou",
            "watchdog_s": watchdog if watchdog is not None else "não disparou",
            "T_max_C": round(t_max, 2), "orion_volta_s": round(volta, 1)}


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    print("X3 · robustez · Cygnus e Orion parados · 1×")
    linhas = []
    for dur in (30, 60, 120):
        for rep in (1, 2, 3):
            r = cygnus(dur, rep)
            linhas.append(r)
            print(f"  Cygnus {dur:3} s #{rep}: buraco {r['buraco_historico_s']} s · volta {r['volta_s']} s · "
                  f"controle mudou: {r['controle_mudou']}", flush=True)
    for dur in (30, 90):
        for rep in (1, 2, 3):
            r = orion(dur, rep)
            linhas.append(r)
            print(f"  Orion  {dur:3} s #{rep}: porta cortou em {r['porta_corte_ms']} ms · watchdog {r['watchdog_s']} s · "
                  f"T máx {r['T_max_C']} °C · Orion de volta em {r['orion_volta_s']} s · buraco "
                  f"{r['buraco_historico_s']} s · controlador: {r['controle_mudou']}", flush=True)
    SAIDA.parent.mkdir(parents=True, exist_ok=True)
    with SAIDA.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(linhas[0]))
        w.writeheader()
        w.writerows(linhas)
    ctl(acao="encerrar"); sim(acao="parar_impressao")
    print(f"gravado em {SAIDA.relative_to(RAIZ)}")


if __name__ == "__main__":
    main()
