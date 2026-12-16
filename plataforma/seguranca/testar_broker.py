"""E12 · defesa D1: o Mosquitto com usuário, senha e ACL por tópico funciona? (docs/modelo-ameacas.md §5)

Roda contra a plataforma no ar (docker compose up -d --wait). Não muda nada no /pel220:
- as tentativas de forjar usam tópicos de um dispositivo que não existe ("teste-e12"), de modo que, se a defesa
  falhasse, nenhuma medida ou comando de verdade seria alterado;
- o único comando de verdade é "exaustão 0 %" (o que o controlador já manda fora de uma tarefa), para provar que o
  caminho legítimo plataforma → nó continua funcionando.

Os clientes MQTT rodam DENTRO do contêiner do Mosquitto (mosquitto_pub/mosquitto_sub já vêm na imagem) e usam as
senhas que o contêiner já recebeu do .env: nenhuma senha passa por este script nem aparece na saída.

Uso:  python plataforma/seguranca/testar_broker.py      (≈ 1 min)
      grava plataforma/seguranca/resultado_broker.json
"""
from __future__ import annotations

import json
import subprocess
import sys
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

AQUI = Path(__file__).resolve().parent
RAIZ = AQUI.parents[1]
BROKER = "estufa-mosquitto"
ANTES = "estufa-e12-antes"             # broker descartável com a configuração das aulas (anônimo), fora da plataforma
alvo_broker = BROKER
ORION = "http://127.0.0.1:1026"
CAB = {"fiware-service": "fei", "fiware-servicepath": "/pel220"}
MARCA = "teste-e12"                    # dispositivo que não existe: o que vazasse não mexeria em nada de verdade
SENHA = {"no-estufa": '"$MQTT_SENHA_NO"', "iot-agent": '"$MQTT_SENHA_IOTA"',
         "observador": '"$MQTT_SENHA_OBSERVADOR"', "errada": "senha-errada-e12"}

resultados: list[dict] = []


def sh(script: str, limite: float = 30) -> tuple[int, str]:
    """Roda um script sh dentro do contêiner do broker; devolve (código de saída, stdout+stderr)."""
    p = subprocess.run(["docker", "exec", alvo_broker, "sh", "-c", script], capture_output=True, text=True,
                       timeout=limite, encoding="utf-8", errors="replace")
    return p.returncode, (p.stdout + p.stderr).strip()


def cred(usuario: str | None) -> str:
    if usuario is None or alvo_broker == ANTES:
        return ""                                         # anônimo
    nome = "no-estufa" if usuario == "errada" else usuario
    return f"-u {nome} -P {SENHA[usuario]}"


def conectar(usuario: str | None) -> tuple[bool, str]:
    """Tenta conectar e se inscrever em $SYS/broker/version. True = o broker aceitou a CONEXÃO.
    Só o observador pode ler $SYS: para o nó e o agente a conexão é aceita e a leitura não entrega nada ("Timed out")."""
    cod, saida = sh(f"mosquitto_sub -h localhost {cred(usuario)} -t '$SYS/broker/version' -C 1 -W 3")
    recusado = "not authori" in saida.lower() or "refused" in saida.lower()
    ultima = saida.splitlines()[-1] if saida else f"código {cod}"
    if not recusado and ultima.startswith("Timed out"):
        ultima = "conexão aceita; $SYS não liberado na ACL (nada entregue em 3 s)"
    return not recusado, ultima


def tentar_publicar(quem: str, topico: str, carga: str, ouvir: str, janela: float = 8) -> tuple[int, int, str]:
    """O observador escuta `ouvir`; `quem` publica `carga` em `topico`.
    Devolve (mensagens com a marca recebidas, mensagens legítimas recebidas no mesmo período, saída do pub)."""
    script = (f"mosquitto_sub -h localhost {cred('observador')} -t '{ouvir}' -v -W {int(janela)} > /tmp/e12.txt 2>&1 & "
              f"sleep 2; mosquitto_pub -h localhost {cred(quem)} -t '{topico}' -m '{carga}' -q 1 2>&1; "
              f"echo PUB=$?; wait; cat /tmp/e12.txt; rm -f /tmp/e12.txt")
    _, saida = sh(script, limite=janela + 20)
    linhas = [l for l in saida.splitlines() if not l.startswith("PUB=") and not l.startswith("Timed out")]
    marcadas = sum(MARCA in l for l in linhas)
    legitimas = sum(l.startswith("/") and MARCA not in l for l in linhas)
    pub = next((l for l in saida.splitlines() if l.startswith("PUB=")), "PUB=?")
    return marcadas, legitimas, pub


def http(metodo: str, url: str, corpo: dict | None = None):
    cab = {**CAB, "Content-Type": "application/json"} if corpo is not None else CAB   # o Orion recusa GET com Content-Type
    req = urllib.request.Request(url, method=metodo, headers=cab,
                                 data=json.dumps(corpo).encode() if corpo is not None else None)
    with urllib.request.urlopen(req, timeout=10) as r:
        txt = r.read().decode()
        return r.status, (json.loads(txt) if txt else None)


def checar(id_: str, descricao: str, ok: bool, medido) -> None:
    resultados.append({"id": id_, "descricao": descricao, "ok": bool(ok), "medido": medido})
    print(f"  {'✅' if ok else '❌'} {id_} {descricao}: {medido}")


def comparar_sem_defesa(casos) -> list[dict]:
    """Sobe um Mosquitto 2.0.18 anônimo à parte (sem portas, sem rede da plataforma), repete A1–A4 e o apaga.
    Mostra que o teste detectaria o vazamento: sem a defesa, cada mensagem forjada chega a quem escuta."""
    global alvo_broker
    subprocess.run(["docker", "rm", "-f", ANTES], capture_output=True)
    subprocess.run(["docker", "run", "-d", "--rm", "--name", ANTES, "--network", "none", "eclipse-mosquitto:2.0.18",
                    "sh", "-c", "printf 'listener 1883\\nallow_anonymous true\\n' > /tmp/m.conf && "
                                "exec mosquitto -c /tmp/m.conf"], capture_output=True, check=True)
    saida = []
    try:
        alvo_broker = ANTES
        time.sleep(2)
        for id_, desc, _quem, topico, carga, ouvir in casos:
            marcadas, _, pub = tentar_publicar("anônimo", topico, carga, ouvir, janela=5)
            saida.append({"id": id_, "descricao": desc, "forjadas_entregues": marcadas})
            print(f"  {'⚠️ ' if marcadas else '?'} {id_} sem defesa (anônimo): forjadas entregues {marcadas}; {pub}")
    finally:
        alvo_broker = BROKER
        subprocess.run(["docker", "rm", "-f", ANTES], capture_output=True)
    checar("C1", "sem a defesa, todas as forjadas chegariam (o teste detecta o vazamento)",
           all(c["forjadas_entregues"] > 0 for c in saida), [c["forjadas_entregues"] for c in saida])
    return saida


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    print("E12 · D1 — Mosquitto com usuário, senha e ACL\n")

    print("1. Quem entra no broker")
    for id_, usuario, deve in (("B1", None, False), ("B2", "errada", False), ("B3", "observador", True),
                               ("B4", "no-estufa", True), ("B5", "iot-agent", True)):
        aceito, msg = conectar(usuario)
        rotulo = {None: "anônimo", "errada": "no-estufa com senha errada"}.get(usuario, usuario)
        checar(id_, f"{rotulo} {'é aceito' if deve else 'é recusado'}", aceito == deve, msg)

    print("\n2. Quem publica o quê (ACL). O observador escuta; a marca 'teste-e12' identifica a mensagem forjada")
    casos = (
        ("A1", "observador forja medida 'porta fechada'", "observador",
         f"/json/estufa/{MARCA}/attrs", '{"s":"closed"}', "/json/estufa/#"),
        ("A2", "observador forja comando 'setpoint 52'", "observador",
         f"/estufa/{MARCA}/cmd", '{"setpoint":52}', "/estufa/#"),
        ("A3", "nó (no-estufa) forja comando 'setpoint 52'", "no-estufa",
         f"/estufa/{MARCA}/cmd", '{"setpoint":52}', "/estufa/#"),
        ("A4", "nó publica fora do seu espaço (/json/outra-chave/...)", "no-estufa",
         f"/json/outra-chave/{MARCA}/attrs", '{"t":30}', "#"),
    )
    for id_, desc, quem, topico, carga, ouvir in casos:
        marcadas, legitimas, pub = tentar_publicar(quem, topico, carga, ouvir)
        checar(id_, f"{desc} é descartada", marcadas == 0,
               f"forjadas entregues {marcadas}; tráfego legítimo visto no mesmo período {legitimas}; {pub}")
    # controle: a escuta funciona (senão os "0 forjadas" acima nada provariam)
    _, legit, _ = tentar_publicar("observador", f"/sem-acesso/{MARCA}", "x", "/json/estufa/+/attrs", janela=7)
    checar("A5", "controle: o observador recebe a telemetria real do nó", legit > 0, f"{legit} mensagens em ~7 s")

    print("\n3. O caminho legítimo continua funcionando")
    _, ents = http("GET", f"{ORION}/v2/entities?type=ChamberSensor&options=keyValues&attrs=TimeInstant")
    ti = datetime.fromisoformat(ents[0]["TimeInstant"].replace("Z", "+00:00"))
    idade = (datetime.now(timezone.utc) - ti).total_seconds()
    checar("L1", "medida do nó chega ao Orion (idade < 10 s)", idade < 10, f"{idade:.1f} s")
    def resposta():
        _, e = http("GET", f"{ORION}/v2/entities/urn:ngsi-ld:Fan:001?attrs=setSpeed_status,setSpeed_info"
                           "&metadata=dateModified")
        inf = e.get("setSpeed_info", {})
        return (e.get("setSpeed_status", {}).get("value"), inf.get("value"),
                inf.get("metadata", {}).get("dateModified", {}).get("value", ""))
    antes_mod = resposta()[2]       # só vale a resposta gravada DEPOIS deste PATCH (relógio do Orion, não o do PC)
    t0 = time.time()
    http("PATCH", f"{ORION}/v2/entities/urn:ngsi-ld:Fan:001/attrs?type=Fan", {"setSpeed": {"type": "command", "value": 0}})
    info, ok = None, False
    while time.time() - t0 < 15:
        status, info, mod = resposta()
        if status == "OK" and mod > antes_mod and "exaustao 0" in str(info):
            ok = True
            break
        time.sleep(0.5)
    checar("L2", "comando Orion → IoT Agent → nó volta com resposta (cmdexe)", ok,
           f"{info!r} em {time.time() - t0:.1f} s")

    print("\n4. Antes da defesa: as mesmas tentativas num broker anônimo (configuração das aulas), descartável")
    antes = comparar_sem_defesa(casos)

    n_ok = sum(r["ok"] for r in resultados)
    print(f"\n{n_ok}/{len(resultados)} verificações passaram")
    (AQUI / "resultado_broker.json").write_text(json.dumps(
        {"quando": datetime.now().isoformat(timespec="seconds"), "passaram": n_ok, "total": len(resultados),
         "verificacoes": resultados, "antes_da_defesa": antes}, ensure_ascii=False, indent=1), encoding="utf-8")
    return 0 if n_ok == len(resultados) else 1


if __name__ == "__main__":
    sys.exit(main())
