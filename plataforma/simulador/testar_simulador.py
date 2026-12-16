"""Teste de aceitação da E6: o simulador, pela plataforma, do jeito que o controlador (E7) vai usar.

Para cada cenário: muda o "mundo" pela API do simulador (porta, falha, fumaça…), comanda pelo Orion e confere o que
o Orion ficou sabendo. Roda com o relógio a 60× (1 min simulado por segundo real) e volta ao normal no fim.

Uso (com a plataforma e o simulador no ar):
    python plataforma/simulador/testar_simulador.py
Só biblioteca padrão. Não apaga nada no Orion.
"""
from __future__ import annotations

import json
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone

# 127.0.0.1 e não "localhost": no Windows, "localhost" tenta o IPv6 primeiro e cada requisição leva 2 s
ORION, SIM = "http://127.0.0.1:1026", "http://127.0.0.1:8080"
CAB = {"fiware-service": "fei", "fiware-servicepath": "/pel220"}
HEATER = "urn:ngsi-ld:Heater:001"
resultados: list[tuple[str, bool, str]] = []


def http(metodo, url, corpo=None, cab=None):
    dados = json.dumps(corpo).encode() if corpo is not None else None
    h = dict(cab or {})
    if dados is not None:
        h["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=dados, method=metodo, headers=h)
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            t = r.read().decode()
            return r.status, (json.loads(t) if t else None)
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode()


def mundo(**a):
    st, r = http("POST", f"{SIM}/acao", a)
    if isinstance(r, str):
        r = json.loads(r)
    return r.get("resultado", r.get("erro"))


def estado():
    return http("GET", f"{SIM}/estado")[1]


def orion(eid, attrs):
    return http("GET", f"{ORION}/v2/entities/{eid}?options=keyValues&attrs={attrs}", cab=CAB)[1]


def comando(eid, tipo, nome, valor):
    return http("PATCH", f"{ORION}/v2/entities/{eid}/attrs?type={tipo}", {nome: {"type": "command", "value": valor}},
                cab=CAB)[0]


def setpoint(v, esperar=8):
    """Manda o setpoint pelo Orion e espera a resposta do nó em setpoint_info."""
    antes = orion(HEATER, "setpoint_info").get("setpoint_info")
    comando(HEATER, "Heater", "setpoint", v)
    t0 = time.time()
    while time.time() - t0 < esperar:
        e = orion(HEATER, "setpoint_info,setpoint_status")
        if e.get("setpoint_status") == "OK" and e.get("setpoint_info") != antes:
            return e["setpoint_info"]
        time.sleep(0.3)
    return orion(HEATER, "setpoint_info").get("setpoint_info")


def esperar(cond, limite, passo=0.5):
    t0 = time.time()
    while time.time() - t0 < limite:
        v = cond()
        if v:
            return v
        time.sleep(passo)
    return None


def checar(nome, ok, detalhe=""):
    resultados.append((nome, bool(ok), detalhe))
    print(f"  {'✓' if ok else '✗'} {nome}" + (f" — {detalhe}" if detalhe else ""), flush=True)


def idade_s(iso):
    return (datetime.now(timezone.utc) - datetime.fromisoformat(iso.replace("Z", "+00:00"))).total_seconds()


def preparar():
    for s in ("S1.t", "S2.t", "S1.h", "S2.h", "S3.t", "S3.h", "S4.t", "S5.t", "S7.g"):
        mundo(acao="falha_sensor", sensor=s, falha=None)
    for a in ("exaustao", "circulacao", "silica"):
        mundo(acao="falha_atuador", atuador=a, ativa=False)
    for f in ("ssr_curto", "ptc_queimado", "no_desconectado"):
        mundo(acao=f, ativa=False)
    mundo(acao="fumaca", nivel=0)
    mundo(acao="botao_emergencia", acionado=False)
    mundo(acao="porta_camara", aberta=False)
    mundo(acao="porta_cfs", aberta=False)
    mundo(acao="watchdog", valor=60)
    mundo(acao="rearmar")


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    print("Teste da E6 · simulador pela plataforma\n")
    preparar()
    mundo(acao="aceleracao", valor=60)

    print("1. Todos os dispositivos no Orion, com valores plausíveis")
    time.sleep(6)
    st, ents = http("GET", f"{ORION}/v2/entities?options=keyValues&limit=100&q=refEnclosure==urn:ngsi-ld:Enclosure:001"
                    "&attrs=dateObserved,temperature,relativeHumidity,doorState,interlock", cab=CAB)
    ents = [e for e in ents if e["type"] != "EnclosureTwin"]      # o gêmeo (E10) também aponta para a estufa
    checar("13 entidades ligadas à estufa", len(ents) == 13, f"{len(ents)} encontradas")
    frescas = [e["id"] for e in ents if "dateObserved" in e and idade_s(e["dateObserved"]) < 15]
    checar("todas publicaram nos últimos 15 s", len(frescas) == 13, f"{len(frescas)}/13")
    temps = [e["temperature"] for e in ents if isinstance(e.get("temperature"), (int, float))]
    checar("temperaturas entre 10 e 80 °C", temps and all(10 < t < 80 for t in temps), f"{min(temps):.1f}–{max(temps):.1f} °C")
    st, things = http("GET", f"{ORION}/v2/entities?idPattern=^Thing&attrs=id", cab=CAB)
    checar("nenhuma entidade Thing", things == [])

    print("2. Imprimindo ABS com setpoint 50 °C pela plataforma")
    mundo(acao="imprimir", material="ABS")
    checar("setpoint 50 aceito", setpoint(50) == "OK - alvo 50")
    chegou = esperar(lambda: estado()["verdade"]["T_camara"] >= 49, 120)
    e = estado()
    checar("câmara chega a 49 °C (≤ 2 h simuladas)", chegou, f"T = {e['verdade']['T_camara']:.1f} °C em {e['no']['relogio_s']/60:.0f} min de relógio")
    time.sleep(20)
    serie = []
    for _ in range(10):
        serie.append(estado()["verdade"]["T_camara"])
        time.sleep(1)
    media = sum(serie) / len(serie)
    checar("regime perto do alvo (|erro médio| < 1,5 °C)", abs(media - 50) < 1.5, f"média {media:.2f} °C, de {min(serie):.2f} a {max(serie):.2f}")
    s1 = orion("urn:ngsi-ld:ChamberSensor:001", "temperature")["temperature"]
    checar("o Orion sabe a temperatura (S1 a menos de 1 °C da verdade)", abs(s1 - media) < 1.0, f"Orion {s1} °C")
    checar("activeSetpoint = 50 no Orion", orion(HEATER, "activeSetpoint")["activeSetpoint"] == 50)

    print("3. Porta da câmara aberta")
    T_antes = estado()["verdade"]["T_camara"]
    mundo(acao="porta_camara", aberta=True)
    h = esperar(lambda: (lambda x: x if x.get("interlock") == "door" else None)(orion(HEATER, "interlock,heaterPower")), 3, 0.2)
    checar("interlock = door no Orion em até 3 s (publicação por evento)", h, json.dumps(h) if h else "")
    checar("PTC em 0 %", h and h.get("heaterPower") == 0)
    checar("setpoint recusado com o motivo", setpoint(50) == "RECUSADO - interlock door")
    time.sleep(8)
    T_depois = estado()["verdade"]["T_camara"]
    checar("a temperatura cai com a porta aberta", T_depois < T_antes - 1, f"{T_antes:.1f} → {T_depois:.1f} °C em 8 min simulados")
    mundo(acao="porta_camara", aberta=False)
    time.sleep(1.5)
    e = estado()["no"]
    checar("porta fechada: aquecimento volta em rampa", e["interlock"] == "none" and 0 < e["alvo_atual"] < 50, f"alvo em uso {e['alvo_atual']} °C")

    print("4. SSR em curto com o aquecedor desligado")
    setpoint(0)
    mundo(acao="ssr_curto", ativa=True)
    r = esperar(lambda: estado()["no"]["interlock"] == "runaway", 15)
    e = estado()
    checar("runaway detectado (sobe > 1,5 °C em 180 s com o PTC desligado)", r, f"T = {e['verdade']['T_camara']:.1f} °C")
    checar("EMERGÊNCIA: relé da impressora aberto",
           esperar(lambda: orion("urn:ngsi-ld:PowerRelay:001", "relayState")["relayState"] == "tripped", 5))
    mundo(acao="ssr_curto", ativa=False)
    time.sleep(1)
    checar("rearme depois de consertar", mundo(acao="rearmar") == "rearmado")

    print("5. PTC queimado (aquecimento ineficaz)")
    mundo(acao="porta_camara", aberta=True)
    time.sleep(10)
    mundo(acao="porta_camara", aberta=False)
    mundo(acao="ptc_queimado", ativa=True)
    time.sleep(1)
    setpoint(52)
    r = esperar(lambda: estado()["no"]["interlock"] == "runaway", 25)
    checar("runaway detectado (> 80 % por 300 s subindo < 30 % do previsto)", r, f"T = {estado()['verdade']['T_camara']:.1f} °C")
    mundo(acao="ptc_queimado", ativa=False)
    mundo(acao="rearmar")
    setpoint(50)

    print("6. Ventilador de circulação travado")
    mundo(acao="falha_atuador", atuador="circulacao", ativa=True)
    r = esperar(lambda: estado()["no"]["interlock"] == "fan", 5)
    f2 = orion("urn:ngsi-ld:Fan:002", "rpm,speed")
    checar("interlock = fan", r, f"Orion: circulação {f2}")
    mundo(acao="falha_atuador", atuador="circulacao", ativa=False)
    checar("volta sozinho quando o ventilador gira", esperar(lambda: estado()["no"]["interlock"] == "none", 5))

    print("7. Os dois sensores da câmara desconectados")
    mundo(acao="falha_sensor", sensor="S1.t", falha="desconectado")
    mundo(acao="falha_sensor", sensor="S2.t", falha="desconectado")
    checar("interlock = sensor", esperar(lambda: estado()["no"]["interlock"] == "sensor", 5))
    time.sleep(6)
    c1 = orion("urn:ngsi-ld:ChamberSensor:001", "temperature,dateObserved,relativeHumidity")
    checar("o Orion continua com a última temperatura, mas a UR segue chegando",
           idade_s(c1["dateObserved"]) < 10, "dateObserved vem da UR; temperatura congelada no último valor")
    mundo(acao="falha_sensor", sensor="S1.t", falha=None)
    checar("um sensor de volta basta", esperar(lambda: estado()["no"]["interlock"] == "none", 5))
    mundo(acao="falha_sensor", sensor="S2.t", falha=None)

    print("8. Fumaça")
    mundo(acao="fumaca", nivel=70)
    checar("interlock = smoke e EMERGÊNCIA", esperar(lambda: (lambda n: n["interlock"] == "smoke" and n["emergencia"])(estado()["no"]), 5))
    sm = orion("urn:ngsi-ld:SmokeSensor:001", "smokeAlarm,smokeLevel")
    checar("smokeAlarm = true no Orion", esperar(lambda: orion("urn:ngsi-ld:SmokeSensor:001", "smokeAlarm")["smokeAlarm"] is True, 8), json.dumps(sm))
    checar("rearme recusado enquanto há fumaça", mundo(acao="rearmar") == "ainda há fumaça")
    mundo(acao="fumaca", nivel=0)
    time.sleep(1)
    checar("rearme aceito sem fumaça", mundo(acao="rearmar") == "rearmado")
    checar("relé volta a on no Orion", esperar(lambda: orion("urn:ngsi-ld:PowerRelay:001", "relayState")["relayState"] == "on", 8))

    print("9. Botão de emergência")
    mundo(acao="botao_emergencia", acionado=True)
    checar("interlock = estop", esperar(lambda: estado()["no"]["interlock"] == "estop", 3))
    checar("o comando remoto não desfaz (setpoint recusado)", setpoint(50) == "RECUSADO - interlock estop")
    mundo(acao="botao_emergencia", acionado=False)
    mundo(acao="rearmar")
    checar("destravar + rearmar volta ao normal", esperar(lambda: estado()["no"]["interlock"] == "none", 3))

    print("10. Watchdog de comunicação (encurtado para 5 s no teste)")
    mundo(acao="watchdog", valor=5)
    setpoint(50)
    checar("sem comando por 5 s → interlock = comms", esperar(lambda: estado()["no"]["interlock"] == "comms", 10))
    checar("o próximo comando é aceito (não trava em comms)", setpoint(49) == "OK - alvo 49")
    checar("e o interlock sai", esperar(lambda: estado()["no"]["interlock"] == "none", 3))

    print("11. Comandos da exaustão e da sílica")
    st = comando("urn:ngsi-ld:Fan:001", "Fan", "setSpeed", 40)
    ok = esperar(lambda: orion("urn:ngsi-ld:Fan:001", "setSpeed_info").get("setSpeed_info") == "OK - exaustao 40", 8)
    checar("setSpeed 40 na exaustão", ok and esperar(lambda: orion("urn:ngsi-ld:Fan:001", "speed")["speed"] == 40, 8))
    comando("urn:ngsi-ld:Fan:001", "Fan", "setSpeed", 0)
    comando("urn:ngsi-ld:Fan:003", "Fan", "on", "")
    checar("sílica em manual ligada", esperar(lambda: orion("urn:ngsi-ld:Fan:003", "state,controlMode") ==
                                              {"id": "urn:ngsi-ld:Fan:003", "type": "Fan", "state": "on", "controlMode": "manual"}, 10))
    comando("urn:ngsi-ld:Fan:003", "Fan", "auto", "")

    print("\nVoltando ao normal: watchdog 60 s, aquecedor desligado, impressora parada, relógio 1×")
    mundo(acao="watchdog", valor=60)
    setpoint(0)
    mundo(acao="parar_impressao")
    mundo(acao="aceleracao", valor=1)
    falhas = [n for n, ok, _ in resultados if not ok]
    print(f"\n{'OK' if not falhas else 'FALHOU'}: {len(resultados) - len(falhas)}/{len(resultados)} verificações")
    return 1 if falhas else 0


if __name__ == "__main__":
    sys.exit(main())
