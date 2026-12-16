"""Teste de aceitação da E8: o histórico (Orion → subscrição → Cygnus → MySQL).

Confere a subscrição, as tabelas, a série com CAST, a unidade, o registro do modo da estufa, o buraco quando o Cygnus
cai (X3), a persistência do banco e a idempotência do provisionador.

Uso (com a plataforma no ar):  python plataforma/historico/testar_historico.py
Só biblioteca padrão, mais o comando docker (o MySQL é consultado pelo cliente dentro do contêiner).
A senha vem de MYSQL_SENHA (ambiente) ou do plataforma/.env.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ORION, CTL, SIM = "http://127.0.0.1:1026", "http://127.0.0.1:5001", "http://127.0.0.1:8080"
CAB = {"fiware-service": "fei", "fiware-servicepath": "/pel220"}
DESC = "historico da estufa E8 - Cygnus para MySQL"
CAMARA = "`pel220_urn_ngsi-ld_ChamberSensor_001_ChamberSensor`"
ESTUFA = "`pel220_urn_ngsi-ld_Enclosure_001_Enclosure`"
resultados: list[tuple[str, bool]] = []


def senha():
    if os.getenv("MYSQL_SENHA"):
        return os.environ["MYSQL_SENHA"]
    for linha in (Path(__file__).resolve().parents[1] / ".env").read_text(encoding="utf-8").splitlines():
        if linha.startswith("MYSQL_SENHA="):
            return linha.split("=", 1)[1].strip()
    sys.exit("MYSQL_SENHA não encontrada (.env)")


SENHA = senha()


def sql(consulta):
    """Roda no MySQL do contêiner; devolve as linhas como listas de texto."""
    r = subprocess.run(["docker", "exec", "-e", f"MYSQL_PWD={SENHA}", "estufa-mysql", "mysql", "-uroot", "-N", "-B",
                        "fei", "-e", consulta], capture_output=True, text=True, encoding="utf-8")
    if r.returncode:
        raise RuntimeError(r.stderr.strip())
    return [l.split("\t") for l in r.stdout.splitlines()]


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
    except OSError as e:
        return 0, str(e)


def subscricao():
    _, subs = http("GET", f"{ORION}/v2/subscriptions?limit=100", cab=CAB)
    return [s for s in subs if s.get("description") == DESC]


def linhas_camara():
    return int(sql(f"SELECT COUNT(*) FROM {CAMARA} WHERE attrName='temperature'")[0][0])


def esperar(cond, limite, passo=1.0):
    t0 = time.time()
    while time.time() - t0 < limite:
        try:
            v = cond()
        except Exception:
            v = None
        if v:
            return v
        time.sleep(passo)
    return None


def checar(nome, ok, detalhe=""):
    resultados.append((nome, bool(ok)))
    print(f"  {'✓' if ok else '✗'} {nome}" + (f" — {detalhe}" if detalhe else ""), flush=True)


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    print("Teste da E8 · histórico no MySQL\n")

    print("1. A subscrição do histórico")
    subs = subscricao()
    checar("existe uma, e só uma", len(subs) == 1, f"{len(subs)} encontrada(s)")
    s = subs[0]
    n = s["notification"]
    checar("ativa, normalizada, sem throttling", s["status"] == "active" and n["attrsFormat"] == "normalized"
           and not s.get("throttling"), f"status {s['status']}, {n['attrsFormat']}, throttling {s.get('throttling')}")
    checar("o Cygnus responde 200", n.get("lastSuccessCode") == 200, f"{n.get('timesSent')} enviadas")

    print("2. As tabelas")
    tabelas = [t[0] for t in sql("SHOW TABLES")]
    entidades = [t for t in tabelas if t.startswith("pel220_urn_ngsi-ld_")]
    checar("uma tabela por entidade (15: 13 dispositivos, a estufa e o gêmeo)", len(entidades) == 15,
           f"{len(entidades)} tabelas")
    colunas = [c[0] for c in sql(f"SHOW COLUMNS FROM {CAMARA}")]
    tipos = {c[1] for c in sql(f"SHOW COLUMNS FROM {CAMARA}")}
    checar("uma linha por atributo, tudo em texto", "attrName" in colunas and "attrValue" in colunas and tipos == {"text"},
           ", ".join(colunas))

    print("3. A série")
    n0, t0 = linhas_camara(), time.time()
    time.sleep(30)
    n1 = linhas_camara()
    periodo = (time.time() - t0) / max(1, n1 - n0)
    checar("uma medida da câmara a cada ~5 s", 4 <= periodo <= 7, f"{n1 - n0} linhas em 30 s → {periodo:.1f} s")
    ultimo = sql(f"SELECT CAST(attrValue AS DECIMAL(6,2)), attrMd FROM {CAMARA} WHERE attrName='temperature' "
                 "ORDER BY recvTimeTs DESC LIMIT 1")[0]
    _, ori = http("GET", f"{ORION}/v2/entities/urn:ngsi-ld:ChamberSensor:001?options=keyValues&attrs=temperature", cab=CAB)
    checar("o CAST devolve número, igual ao Orion", abs(float(ultimo[0]) - ori["temperature"]) < 0.01 or
           esperar(lambda: abs(float(sql(f"SELECT CAST(attrValue AS DECIMAL(6,2)) FROM {CAMARA} WHERE attrName='temperature' "
                                         "ORDER BY recvTimeTs DESC LIMIT 1")[0][0]) - http("GET",
                   f"{ORION}/v2/entities/urn:ngsi-ld:ChamberSensor:001?options=keyValues&attrs=temperature", cab=CAB)[1]["temperature"]) < 0.01, 10),
           f"MySQL {ultimo[0]} · Orion {ori['temperature']}")
    checar("a unidade vai junto (attrMd com unitCode CEL)", '"CEL"' in ultimo[1])
    atrasos = [float(r[0]) for r in sql(
        f"SELECT TIMESTAMPDIFF(MICROSECOND, STR_TO_DATE(REPLACE(REPLACE(d.attrValue,'T',' '),'Z',''),'%Y-%m-%d %H:%i:%s.%f'),"
        f" STR_TO_DATE(REPLACE(REPLACE(i.attrValue,'T',' '),'Z',''),'%Y-%m-%d %H:%i:%s.%f'))/1000 FROM {CAMARA} d "
        f"JOIN {CAMARA} i ON i.recvTimeTs=d.recvTimeTs AND i.attrName='TimeInstant' WHERE d.attrName='dateObserved' "
        "ORDER BY d.recvTimeTs DESC LIMIT 20")]
    checar("os carimbos do nó e do IoT Agent ficam no histórico (para X1)", atrasos and max(atrasos) < 1000,
           f"nó → IoT Agent: mediana {sorted(atrasos)[len(atrasos) // 2]:.0f} ms em {len(atrasos)} medidas")

    print("4. O modo da estufa")
    http("POST", f"{CTL}/acao", {"acao": "iniciar", "material": "PLA", "duracao_min": 60})
    checar("o controlador mudou o modo → HEATING no histórico", esperar(lambda: sql(
        f"SELECT attrValue FROM {ESTUFA} WHERE attrName='mode' ORDER BY recvTimeTs DESC LIMIT 1")[0][0] == "HEATING", 15))
    http("POST", f"{CTL}/acao", {"acao": "encerrar"})
    checar("e o fim da tarefa → COOLING ou IDLE", esperar(lambda: sql(
        f"SELECT attrValue FROM {ESTUFA} WHERE attrName='mode' ORDER BY recvTimeTs DESC LIMIT 1")[0][0] in ("COOLING", "IDLE"), 15))

    print("5. Cygnus parado por 40 s (X3)")
    antes = linhas_camara()
    subprocess.run(["docker", "stop", "estufa-cygnus"], capture_output=True)
    t_parou = time.time()
    falhou = esperar(lambda: subscricao()[0]["notification"].get("failsCounter", 0) > 0, 20)
    checar("o Orion percebe: failsCounter sobe", falhou, f"status {subscricao()[0]['status']}")
    time.sleep(max(0, 40 - (time.time() - t_parou)))
    checar("nada é gravado enquanto isso", linhas_camara() == antes)
    subprocess.run(["docker", "start", "estufa-cygnus"], capture_output=True)
    volta = esperar(lambda: linhas_camara() > antes, 120, 2)
    checar("ao voltar, o Cygnus grava de novo", volta, f"{time.time() - t_parou:.0f} s depois de parar")
    checar("a subscrição volta a active", esperar(lambda: subscricao()[0]["status"] == "active", 30))
    buracos = sql(f"SELECT (ts - ant)/1000 FROM (SELECT CAST(recvTimeTs AS UNSIGNED) ts, LAG(CAST(recvTimeTs AS UNSIGNED)) "
                  f"OVER (ORDER BY CAST(recvTimeTs AS UNSIGNED)) ant FROM {CAMARA} WHERE attrName='temperature') s "
                  "WHERE ts - ant > 15000 ORDER BY ts DESC LIMIT 1")
    checar("o buraco aparece na consulta de buracos (o Orion não reenvia)", buracos and float(buracos[0][0]) >= 40,
           f"{float(buracos[0][0]):.0f} s sem dados" if buracos else "nenhum")

    print("6. Persistência e idempotência")
    total = int(sql("SELECT COUNT(*) FROM " + CAMARA)[0][0])
    subprocess.run(["docker", "restart", "estufa-mysql"], capture_output=True)
    depois = esperar(lambda: int(sql("SELECT COUNT(*) FROM " + CAMARA)[0][0]), 90, 2)
    checar("reiniciar o MySQL não apaga o histórico", depois and depois >= total, f"{total} → {depois} linhas")
    r = subprocess.run(["docker", "start", "-a", "estufa-provisionador"], capture_output=True, text=True, encoding="utf-8")
    checar("rodar o provisionador de novo não duplica a subscrição",
           "subscrição do histórico já existe" in r.stdout and len(subscricao()) == 1)
    idade = lambda: int(sql(f"SELECT TIMESTAMPDIFF(SECOND, STR_TO_DATE(LEFT(MAX(recvTime), 19), '%Y-%m-%d %H:%i:%s'), "
                            f"UTC_TIMESTAMP()) FROM {CAMARA}")[0][0])
    t0 = time.time()
    checar("o Cygnus reconecta sozinho ao MySQL e segue gravando", esperar(lambda: idade() < 10, 120, 2),
           f"dado mais novo com {idade()} s, {time.time() - t0:.0f} s depois")

    falhas = [n for n, ok in resultados if not ok]
    print(f"\n{'OK' if not falhas else 'FALHOU'}: {len(resultados) - len(falhas)}/{len(resultados)} verificações")
    return 1 if falhas else 0


if __name__ == "__main__":
    sys.exit(main())
