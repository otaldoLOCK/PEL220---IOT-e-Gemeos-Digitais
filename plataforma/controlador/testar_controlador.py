"""Teste de aceitação da E7: o laço fechado pela plataforma (simulador ↔ Orion ↔ controlador).

Roda com simulador e controlador a 60× (1 min de processo por segundo real) e volta a 1× no fim.
Cenários: ABS completo (aquece, estabiliza, confirma, porta, estende, encerra com rampa), PLA até o fim do tempo,
PETG sem confirmar, controlador parado (o nó desliga sozinho) e retomada da tarefa pela Enclosure.

Uso (com a plataforma, o simulador e o controlador no ar):
    python plataforma/controlador/testar_controlador.py
Só biblioteca padrão (mais o comando docker, para parar e religar o controlador).
"""
from __future__ import annotations

import json
import subprocess
import sys
import time
import urllib.error
import urllib.request

ORION, SIM, CTL = "http://127.0.0.1:1026", "http://127.0.0.1:8080", "http://127.0.0.1:5001"
CAB = {"fiware-service": "fei", "fiware-servicepath": "/pel220"}
ACEL = 60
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
        t = e.read().decode()
        try:
            return e.code, json.loads(t)
        except ValueError:
            return e.code, t
    except OSError as e:
        return 0, str(e)


def sim(**a):
    return http("POST", f"{SIM}/acao", a)[1].get("resultado")


def ctl(**a):
    r = http("POST", f"{CTL}/acao", a)[1]
    return r.get("resultado") if isinstance(r, dict) else r


def st():
    return http("GET", f"{CTL}/status")[1]


def sim_estado():
    return http("GET", f"{SIM}/estado")[1]


def estufa():
    return http("GET", f"{ORION}/v2/entities/urn:ngsi-ld:Enclosure:001?options=keyValues", cab=CAB)[1]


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


def modo_estufa(m):
    return lambda: estufa().get("mode") == m


def ocioso():
    """Garante IDLE antes de um cenário: encerra o que houver e espera o resfriamento."""
    if st()["estado"] not in ("IDLE",):
        ctl(acao="encerrar")
        esperar(lambda: st()["estado"] == "IDLE", 90)


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    print(f"Teste da E7 · laço fechado pela plataforma · relógio {ACEL}×\n")
    for s in ("porta_camara",):
        sim(acao=s, aberta=False)
    sim(acao="rearmar")
    sim(acao="t_sala", valor=25)
    sim(acao="aceleracao", valor=ACEL)
    ctl(acao="aceleracao", valor=ACEL)
    ocioso()
    s = st()
    checar("subscrição criada e notificações chegando", s["subscricao"]["id"] and s["contadores"]["notificacoes"] > 0,
           f"{s['subscricao']['id']} · {s['contadores']['notificacoes']} notificações")

    print("1. ABS, 60 min, alvo padrão")
    sim(acao="imprimir", material="ABS")
    checar("tarefa iniciada", ctl(acao="iniciar", material="ABS", duracao_min=60) == "ok")
    e = esperar(lambda: (lambda x: x if x.get("mode") == "HEATING" else None)(estufa()), 5)
    checar("Enclosure: mode HEATING, ABS, alvo 50, mesa 100", e and e["material"] == "ABS"
           and e["targetTemperature"] == 50 and e["bedTemperature"] == 100)
    checar("setpoint 50 chegou ao nó (activeSetpoint)",
           esperar(lambda: http("GET", f"{ORION}/v2/entities/urn:ngsi-ld:Heater:001?options=keyValues&attrs=activeSetpoint",
                                cab=CAB)[1]["activeSetpoint"] == 50, 10))
    checar("estabiliza: |T − alvo| < 1 °C por 60 s → STABLE", esperar(modo_estufa("STABLE"), 90),
           f"em {st()['no_estado_min']} min de STABLE; T = {st()['T_camara']} °C")
    checar("confirmar a impressão → PRINTING", ctl(acao="confirmar") == "ok" and esperar(modo_estufa("PRINTING"), 5))
    e = estufa()
    checar("Enclosure: printConfirmed e taskDeadline preenchidos", e["printConfirmed"] is True and not e["taskDeadline"].startswith("1970"),
           e["taskDeadline"])
    checar("contagem = 60 + 15 min de tolerância", 70 <= (st()["restante_min"] or 0) <= 75.5, f"{st()['restante_min']} min")
    time.sleep(25)
    serie = []
    for _ in range(10):
        serie.append(sim_estado()["verdade"]["T_camara"])
        time.sleep(1)
    media = sum(serie) / len(serie)
    s = st()
    checar("regime com a correção do controlador: |erro| < 0,5 °C", abs(media - 50) < 0.5,
           f"verdade média {media:.2f} °C · setpoint enviado {s['setpoint_enviado']} · correção {s['correcao']} °C")
    w = sim_estado()["no"]["watchdog"]
    checar("o nó recebe sinal de vida (sem comando há < 25 s)", w["armado"] and w["s_sem_mensagem"] < 25, f"{w['s_sem_mensagem']} s")
    sim(acao="porta_camara", aberta=True)
    checar("porta aberta → DOOR_OPEN", esperar(modo_estufa("DOOR_OPEN"), 5))
    time.sleep(3)
    sim(acao="porta_camara", aberta=False)
    checar("porta fechada → PRINTING de novo", esperar(modo_estufa("PRINTING"), 8))
    esperar(lambda: abs(sim_estado()["verdade"]["T_camara"] - 50) < 1, 40)   # deixa a câmara voltar ao alvo
    antes = st()["restante_min"]
    checar("+30 min", ctl(acao="estender") == "ok" and st()["restante_min"] > antes + 29, f"{antes} → {st()['restante_min']} min")
    checar("encerrar → COOLING (rampa do ABS)", ctl(acao="encerrar") == "ok" and esperar(modo_estufa("COOLING"), 5))
    time.sleep(2)
    sp1, t1 = st()["setpoint_enviado"], time.time()
    time.sleep(5)
    sp2, t2 = st()["setpoint_enviado"], time.time()
    taxa = (sp1 - sp2) / ((t2 - t1) * ACEL / 60) if sp1 and sp2 else 0
    checar("o setpoint desce cerca de 1 °C por minuto", 0.6 <= taxa <= 1.4, f"{sp1} → {sp2} °C · {taxa:.2f} °C/min")
    checar("chega a 35 °C → IDLE", esperar(lambda: st()["estado"] == "IDLE", 60), f"T = {st()['T_camara']} °C")
    sim(acao="parar_impressao")

    print("2. PLA, 1 min de impressão: o tempo acaba sozinho")
    sim(acao="imprimir", material="PLA")
    checar("tarefa PLA iniciada (alvo 30)", ctl(acao="iniciar", material="PLA", duracao_min=1) == "ok")
    checar("câmara ainda quente do ABS: ventila acima do mínimo", esperar(lambda: (st()["exaustao_enviada"] or 0) > 20, 5),
           f"T = {st()['T_camara']} °C, alvo 30")
    checar("perto do alvo, exaustão no mínimo do PLA (20 %)", esperar(lambda: st()["exaustao_enviada"] == 20, 60))
    checar("confirmada ainda aquecendo", ctl(acao="confirmar") == "ok")
    checar("estabiliza e vai direto a PRINTING", esperar(modo_estufa("PRINTING"), 90))
    checar("1 + 15 min depois → COOLING por tempo esgotado", esperar(modo_estufa("COOLING"), 30))
    checar("resfriamento direto: exaustão 100 % (ou já estava ≤ 30 °C e foi direto a IDLE)",
           esperar(lambda: st()["exaustao_enviada"] == 100 or st()["estado"] == "IDLE", 5))
    checar("≤ 30 °C → IDLE", esperar(lambda: st()["estado"] == "IDLE", 60), f"T = {st()['T_camara']} °C")
    sim(acao="parar_impressao")

    print("3. PETG sem confirmar: a estufa não fica aquecendo sem impressão")
    checar("tarefa PETG iniciada", ctl(acao="iniciar", material="PETG", duracao_min=120) == "ok")
    checar("STABLE", esperar(modo_estufa("STABLE"), 90))
    checar("15 min sem confirmar → COOLING", esperar(modo_estufa("COOLING"), 30),
           next((ev for ev in st()["eventos"] if "sem confirmar" in ev), ""))
    esperar(lambda: st()["estado"] == "IDLE", 60)

    print("4. Controlador parado no meio de uma impressão")
    sim(acao="imprimir", material="ABS")
    ctl(acao="iniciar", material="ABS", duracao_min=120)
    esperar(modo_estufa("STABLE"), 90)
    ctl(acao="confirmar")
    esperar(modo_estufa("PRINTING"), 5)
    subprocess.run(["docker", "stop", "estufa-controlador"], capture_output=True)
    t0 = time.time()
    r = esperar(lambda: sim_estado()["no"]["interlock"] == "comms", 90, 1)
    checar("o nó desliga o aquecedor sozinho (interlock comms)", r, f"depois de {time.time() - t0:.0f} s reais sem o controlador")
    checar("PTC em 0 % de verdade", esperar(lambda: sim_estado()["verdade"]["potencia_ptc_w"] == 0 and sim_estado()["no"]["potencia_pct"] == 0, 15))
    subprocess.run(["docker", "start", "estufa-controlador"], capture_output=True)
    esperar(lambda: http("GET", f"{CTL}/health")[0] == 200, 30)
    ctl(acao="aceleracao", valor=ACEL)
    s = esperar(lambda: (lambda x: x if x["estado"] == "PRINTING" else None)(st()), 10)
    checar("ao voltar, retoma a tarefa da Enclosure (PRINTING, ABS)", s and s["material"] == "ABS",
           next((ev for ev in st()["eventos"] if "retomada" in ev), ""))
    checar("o nó volta a aquecer (interlock none)", esperar(lambda: sim_estado()["no"]["interlock"] == "none", 30))
    ctl(acao="encerrar")
    esperar(lambda: st()["estado"] == "IDLE", 60)

    print("\nVoltando ao normal: relógio 1×, impressora parada")
    sim(acao="parar_impressao")
    sim(acao="aceleracao", valor=1)
    ctl(acao="aceleracao", valor=1)
    falhas = [n for n, ok in resultados if not ok]
    print(f"\n{'OK' if not falhas else 'FALHOU'}: {len(resultados) - len(falhas)}/{len(resultados)} verificações")
    return 1 if falhas else 0


if __name__ == "__main__":
    sys.exit(main())
