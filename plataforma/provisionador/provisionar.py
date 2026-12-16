"""Provisionador da estufa: prepara o Orion e o IoT Agent antes de o nó publicar (E5, passo 5.4).

Na ordem (Figura E4-3):
  1. espera o Orion e o IoT Agent responderem;
  2. cria a estufa (Enclosure:001) direto no Orion, se ainda não existir;
  3. cria o grupo de serviço (apikey) no IoT Agent, se ainda não existir;
  4. provisiona os 13 dispositivos de dispositivos.json que ainda não existirem;
  5. cria a subscrição do histórico (Cygnus, E8), se ainda não existir.

NUNCA apaga nem sobrescreve: o que já existe é mantido (Orion definitivo). Pode rodar quantas vezes quiser.
A subscrição do controlador (E7) é criada pelo próprio controlador, na partida.

Uso:
    dentro do Compose (automático):  docker compose up -d --wait
    do computador:                   python provisionar.py --orion http://localhost:1026 --iota http://localhost:4041
    gerar a coleção do Postman:      python provisionar.py --postman ../postman/estufa-e5.postman_collection.json

Só biblioteca padrão.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ARQ = Path(__file__).resolve().parent / "dispositivos.json"


def pedir(metodo, url, cab, corpo=None):
    dados = json.dumps(corpo).encode() if corpo is not None else None
    h = dict(cab)
    if dados is not None:
        h["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=dados, method=metodo, headers=h)
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            t = r.read().decode()
            return r.status, (json.loads(t) if t else None)
    except urllib.error.HTTPError as e:
        t = e.read().decode()
        try:
            return e.code, json.loads(t)
        except ValueError:
            return e.code, t


def esperar(url, nome, limite=120):
    t0 = time.time()
    while time.time() - t0 < limite:
        try:
            st, _ = pedir("GET", url, {})
            if st == 200:
                print(f"  {nome} no ar ({time.time() - t0:.0f} s)")
                return
        except OSError:
            pass
        time.sleep(2)
    raise SystemExit(f"{nome} não respondeu em {limite} s ({url})")


def corpo_dispositivo(d, apikey):
    attrs = []
    for oid, nome, tipo, unidade in d["atributos"]:
        a = {"object_id": oid, "name": nome, "type": tipo}
        if unidade:
            a["metadata"] = {"unitCode": {"type": "Text", "value": unidade}}
        attrs.append(a)
    # o carimbo do nó: "ts" na mensagem vira dateObserved (decisão 0007)
    attrs.append({"object_id": "ts", "name": "dateObserved", "type": "DateTime"})
    estaticos = [
        {"name": "refEnclosure", "type": "Relationship", "value": "urn:ngsi-ld:Enclosure:001"},
        {"name": "deviceModel", "type": "Text", "value": d["modelo"]},
        {"name": "placement", "type": "Text", "value": d["local"]},
    ]
    if "fanRole" in d:
        estaticos.append({"name": "fanRole", "type": "Text", "value": d["fanRole"]})
    corpo = {"device_id": d["device_id"], "apikey": apikey, "entity_name": d["entity_name"],
             "entity_type": d["entity_type"], "transport": "MQTT", "attributes": attrs,
             "static_attributes": estaticos}
    if d.get("comandos"):
        corpo["commands"] = [{"name": c, "type": "command"} for c in d["comandos"]]
    return corpo


def grupo(apikey, orion_interno):
    return {"apikey": apikey, "cbroker": orion_interno, "entity_type": "Thing", "resource": "/iot/json"}


DESC_CYGNUS = "historico da estufa E8 - Cygnus para MySQL"   # sem parênteses: o Orion os proíbe

# O que vai para o histórico (docs/modelo-de-dados.md, §6): medidas, estados, o efeito dos comandos e a tarefa.
# Os resultados de comando (_status, _info) ficam de fora: o efeito deles já aparece em activeSetpoint e speed.
ATRIBUTOS_HISTORICO = [
    "temperature", "relativeHumidity", "doorState", "heaterPower", "outletTemperature", "interlock", "activeSetpoint",
    "speed", "rpm", "state", "position", "smokeLevel", "smokeAlarm", "relayState", "emergencyStop",
    "mode", "targetTemperature", "chamberTemperature", "material", "printConfirmed",
    "predictedTemperature", "timeToTarget", "modelError", "mirrorTemperature", "mirrorError", "ambientTemperature",
    "syncAge",                                      # o gêmeo (E10)
    "dateObserved", "TimeInstant",
]


def subscricao_cygnus(url):
    """Todas as entidades; dispara a cada atualização (condição vazia: qualquer atributo, inclusive o TimeInstant que
    o IoT Agent renova a cada medida). Formato normalizado e SEM throttling (decisão 0004, Aula 8)."""
    return {
        "description": DESC_CYGNUS,
        "subject": {"entities": [{"idPattern": ".*"}], "condition": {"attrs": []}},
        "notification": {"http": {"url": url}, "attrs": ATRIBUTOS_HISTORICO, "attrsFormat": "normalized"},
    }


def provisionar(a):
    cfg = json.loads(ARQ.read_text(encoding="utf-8"))
    cab = {"fiware-service": a.service, "fiware-servicepath": a.servicepath}
    print(f"Provisionador da estufa · {a.service}{a.servicepath} · apikey {a.apikey}")
    esperar(f"{a.orion}/version", "Orion")
    esperar(f"{a.iota}/iot/about", "IoT Agent")

    # 2. a estufa
    e = cfg["estufa"]
    st, _ = pedir("GET", f"{a.orion}/v2/entities/{e['id']}?attrs=id", cab)
    if st == 200:
        print(f"  = {e['id']} já existe (mantida)")
    else:
        st, r = pedir("POST", f"{a.orion}/v2/entities", cab, e)
        print(f"  + {e['id']} criada ({st})" if st == 201 else f"  ! {e['id']}: {st} {r}")

    # 3. o grupo de serviço
    st, r = pedir("GET", f"{a.iota}/iot/services?resource=/iot/json", cab)
    if st == 200 and any(g.get("apikey") == a.apikey for g in r.get("services", [])):
        print(f"  = grupo apikey={a.apikey} já existe (mantido)")
    else:
        st, r = pedir("POST", f"{a.iota}/iot/services", cab, {"services": [grupo(a.apikey, a.orion_interno)]})
        print(f"  + grupo apikey={a.apikey} criado ({st})" if st == 201 else f"  ! grupo: {st} {r}")

    # 4. os dispositivos
    novos = mantidos = 0
    for d in cfg["dispositivos"]:
        st, _ = pedir("GET", f"{a.iota}/iot/devices/{d['device_id']}", cab)
        if st == 200:
            mantidos += 1
            continue
        st, r = pedir("POST", f"{a.iota}/iot/devices", cab, {"devices": [corpo_dispositivo(d, a.apikey)]})
        if st == 201:
            novos += 1
            print(f"  + {d['device_id']:10} → {d['entity_name']}")
        else:
            print(f"  ! {d['device_id']}: {st} {r}")
            return 1
    print(f"  dispositivos: {novos} novos, {mantidos} já existiam (mantidos)")

    # 5. a subscrição do histórico (E8, decisão 0004)
    if a.cygnus:
        st, subs = pedir("GET", f"{a.orion}/v2/subscriptions?limit=100", cab)
        atual = next((s for s in subs if s.get("description") == DESC_CYGNUS), None) if st == 200 else None
        if atual and atual["notification"].get("attrs") == ATRIBUTOS_HISTORICO:
            print(f"  = subscrição do histórico já existe (mantida)")
        elif atual:
            # a lista de atributos mudou (ex.: E10 acrescentou os do gêmeo): atualiza a mesma subscrição, sem duplicar
            st, r = pedir("PATCH", f"{a.orion}/v2/subscriptions/{atual['id']}", cab,
                          {"notification": subscricao_cygnus(a.cygnus)["notification"]})
            print(f"  ~ subscrição do histórico atualizada ({st})" if st == 204 else f"  ! subscrição: {st} {r}")
            if st != 204:
                return 1
        else:
            st, r = pedir("POST", f"{a.orion}/v2/subscriptions", cab, subscricao_cygnus(a.cygnus))
            print(f"  + subscrição do histórico → {a.cygnus} ({st})" if st == 201 else f"  ! subscrição: {st} {r}")
            if st != 201:
                return 1
    print("Pronto. O nó já pode publicar.")
    return 0


def postman(a, destino):
    """Coleção do Postman com os mesmos passos (5.4) e os testes da E5 (5.5 e 5.6)."""
    cfg = json.loads(ARQ.read_text(encoding="utf-8"))
    H = [{"key": "fiware-service", "value": "{{service}}"}, {"key": "fiware-servicepath", "value": "{{servicepath}}"}]
    J = H + [{"key": "Content-Type", "value": "application/json"}]

    def req(nome, metodo, url, corpo=None, testes=None, cab=None):
        r = {"method": metodo, "header": cab if cab is not None else (J if corpo is not None else H), "url": url}
        if corpo is not None:
            r["body"] = {"mode": "raw", "raw": json.dumps(corpo, ensure_ascii=False, indent=2)}
        it = {"name": nome, "request": r}
        if testes:
            it["event"] = [{"listen": "test", "script": {"exec": testes}}]
        return it

    ok = lambda *c: [f'pm.test("Status {" ou ".join(map(str, c))}", () => pm.expect(pm.response.code).to.be.oneOf([{", ".join(map(str, c))}]));']
    disp = [corpo_dispositivo(d, "{{apikey}}") for d in cfg["dispositivos"]]
    pastas = [
        {"name": "5.1 Orion no ar", "item": [
            req("Versão do Orion", "GET", "{{orion}}/version", cab=[], testes=[
                'pm.test("Orion 4.1.0", () => pm.expect(pm.response.json().orion.version).to.eql("4.1.0"));'])]},
        {"name": "5.3 IoT Agent no ar", "item": [
            req("Sobre o IoT Agent", "GET", "{{iota}}/iot/about", cab=[], testes=ok(200))]},
        {"name": "5.4 Provisionamento (o mesmo que o provisionador faz)", "item": [
            req("Cria a estufa (422 = já existe)", "POST", "{{orion}}/v2/entities", cfg["estufa"], ok(201, 422)),
            req("Cria o grupo de serviço (409 = já existe)", "POST", "{{iota}}/iot/services",
                {"services": [grupo("{{apikey}}", "http://orion:1026")]}, ok(201, 409)),
            req("Provisiona os 13 dispositivos (409 = já existem)", "POST", "{{iota}}/iot/devices",
                {"devices": disp}, ok(201, 409)),
            req("Lista os dispositivos", "GET", "{{iota}}/iot/devices?limit=100", testes=[
                'pm.test("13 dispositivos da estufa", () => pm.expect(pm.response.json().devices.filter(d => d.apikey === pm.variables.get("apikey")).length).to.eql(13));'])]},
        {"name": "5.5 Medida (publique antes no MQTTX)", "item": [
            req("A medida chegou ao Orion", "GET",
                "{{orion}}/v2/entities/urn:ngsi-ld:ChamberSensor:001?attrs=temperature,relativeHumidity,dateObserved,TimeInstant,refEnclosure",
                testes=['pm.test("200", () => pm.response.to.have.status(200));',
                        'const e = pm.response.json();',
                        'pm.test("temperature é Number com unitCode CEL", () => { pm.expect(e.temperature.type).to.eql("Number"); pm.expect(e.temperature.metadata.unitCode.value).to.eql("CEL"); });',
                        'pm.test("dateObserved (do nó) é DateTime", () => pm.expect(e.dateObserved.type).to.eql("DateTime"));',
                        'pm.test("latência TimeInstant − dateObserved (ms)", () => { const ms = Date.parse(e.TimeInstant.value) - Date.parse(e.dateObserved.value); console.log("latência", ms, "ms"); pm.expect(ms).to.be.a("number"); });']),
            req("Nenhuma entidade Thing (publicação antes do provisionamento)", "GET",
                "{{orion}}/v2/entities?idPattern=^Thing&options=keyValues&attrs=id",
                testes=['pm.test("nenhuma Thing", () => pm.expect(pm.response.json().length).to.eql(0));'])]},
        {"name": "5.6 Comando", "item": [
            req("Envia setpoint = 50 ao aquecedor", "PATCH",
                "{{orion}}/v2/entities/urn:ngsi-ld:Heater:001/attrs?type=Heater",
                {"setpoint": {"type": "command", "value": 50}},
                testes=['pm.test("204 (só diz que o Orion aceitou; quem confirma é o cmdexe)", () => pm.response.to.have.status(204));']),
            req("Resultado do comando (depois do cmdexe no MQTTX)", "GET",
                "{{orion}}/v2/entities/urn:ngsi-ld:Heater:001?options=keyValues&attrs=setpoint_status,setpoint_info,activeSetpoint",
                testes=['const e = pm.response.json();',
                        'pm.test("setpoint_status existe", () => pm.expect(e.setpoint_status).to.be.oneOf(["PENDING", "OK", "ERROR"]));',
                        'console.log("status", e.setpoint_status, "· info", e.setpoint_info);'])]},
    ]
    col = {"info": {"name": "Estufa — E5: plataforma (provisionamento, medida e comando)",
                    "description": "Gerada por plataforma/provisionador/provisionar.py --postman. Passos 5.1 a 5.6 do roteiro.",
                    "schema": "https://schema.getpostman.com/json/collection/v2.1.0/collection.json"},
           "item": pastas,
           "variable": [{"key": "orion", "value": "http://localhost:1026"}, {"key": "iota", "value": "http://localhost:4041"},
                        {"key": "service", "value": a.service}, {"key": "servicepath", "value": a.servicepath},
                        {"key": "apikey", "value": a.apikey}]}
    Path(destino).write_text(json.dumps(col, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Coleção do Postman gravada em {destino}")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", line_buffering=True)
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--orion", default=os.getenv("ORION", "http://localhost:1026"))
    ap.add_argument("--iota", default=os.getenv("IOTA", "http://localhost:4041"))
    ap.add_argument("--orion-interno", default="http://orion:1026", help="endereço do Orion visto pelo IoT Agent")
    ap.add_argument("--service", default=os.getenv("FIWARE_SERVICE", "fei"))
    ap.add_argument("--servicepath", default=os.getenv("FIWARE_SERVICEPATH", "/pel220"))
    ap.add_argument("--apikey", default=os.getenv("APIKEY", "estufa"))
    ap.add_argument("--cygnus", default=os.getenv("CYGNUS_NOTIFY", ""),
                    help="endereço de notificação do Cygnus (vazio: não cria a subscrição do histórico)")
    ap.add_argument("--postman", metavar="ARQUIVO", help="só gera a coleção do Postman e sai")
    a = ap.parse_args()
    if a.postman:
        postman(a, a.postman)
        sys.exit(0)
    sys.exit(provisionar(a))
