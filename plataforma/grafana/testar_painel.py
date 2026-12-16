"""Teste de aceitação da E9: o painel do Grafana, provisionado e com dados.

Confere que o Grafana subiu com a fonte de dados e o painel prontos (sem nenhum clique), que o painel abre sem login,
que o usuário do banco só lê, e roda cada consulta de cada painel pela API do Grafana, como a tela faria.

Uso (com a plataforma no ar):  python plataforma/grafana/testar_painel.py [--janela 1h]
Só biblioteca padrão. As senhas vêm do plataforma/.env (ou do ambiente).
"""
from __future__ import annotations

import argparse
import base64
import json
import os
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path

GRAFANA = "http://127.0.0.1:3000"
DS_UID = "mysql-estufa"
# painéis que precisam ter valor quando houve um ciclo completo na janela (o teste do controlador faz um)
COM_VALOR = {"Câmara (média de S1 e S2)", "Alvo do usuário", "Modo da estufa", "Intertravamento do nó",
             "Idade do dado", "Temperatura da câmara × alvo", "Aquecedor, exaustão e damper", "Estados",
             "Aquecimento até alvo − 2 °C", "Aquecimento até estável", "Imprimindo dentro de ± 2 °C",
             "Oscilação imprimindo (pico a pico)", "Umidade da CFS e da câmara", "UR da CFS agora", "Sílica (F17)",
             "Medida × espelho × previsão do gêmeo", "Erro do espelho (RMS)", "Erro médio da previsão a 10 min",
             "Sala estimada", "Idade da medida no gêmeo"}
resultados: list[tuple[str, bool]] = []


def env(nome):
    if os.getenv(nome):
        return os.environ[nome]
    for linha in (Path(__file__).resolve().parents[1] / ".env").read_text(encoding="utf-8").splitlines():
        if linha.startswith(nome + "="):
            return linha.split("=", 1)[1].strip()
    sys.exit(f"{nome} não encontrada (.env)")


ADMIN = "Basic " + base64.b64encode(f"admin:{env('GRAFANA_SENHA')}".encode()).decode()


def http(metodo, caminho, corpo=None, auth=True):
    h = {"Content-Type": "application/json"}
    if auth:
        h["Authorization"] = ADMIN
    dados = json.dumps(corpo).encode() if corpo is not None else None
    try:
        with urllib.request.urlopen(urllib.request.Request(GRAFANA + caminho, data=dados, method=metodo, headers=h),
                                    timeout=30) as r:
            return r.status, json.loads(r.read().decode() or "null")
    except urllib.error.HTTPError as e:
        t = e.read().decode()
        try:
            return e.code, json.loads(t)
        except ValueError:
            return e.code, t


def consultar(sql, fmt, janela):
    st, r = http("POST", "/api/ds/query", {"from": f"now-{janela}", "to": "now", "queries": [
        {"refId": "A", "datasource": {"type": "mysql", "uid": DS_UID}, "rawSql": sql, "format": fmt}]})
    res = (r or {}).get("results", {}).get("A", {}) if isinstance(r, dict) else {}
    erro = res.get("error") or (None if st == 200 else f"HTTP {st}: {r}")
    linhas, valores = 0, []
    for f in res.get("frames", []):
        cols = f.get("data", {}).get("values", [])
        if cols:
            linhas += len(cols[0])
            valores += [v for c in cols for v in c if v is not None]
    return erro, linhas, valores


def checar(nome, ok, detalhe=""):
    resultados.append((nome, bool(ok)))
    print(f"  {'✓' if ok else '✗'} {nome}" + (f" — {detalhe}" if detalhe else ""), flush=True)


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--janela", default="1h")
    a = ap.parse_args()
    print(f"Teste da E9 · painel do Grafana · janela {a.janela}\n")

    print("1. Provisionado, sem cliques")
    st, r = http("GET", "/api/health", auth=False)
    checar("Grafana no ar", st == 200 and r.get("database") == "ok", f"versão {r.get('version')}")
    st, ds = http("GET", f"/api/datasources/uid/{DS_UID}")
    checar("fonte de dados MySQL provisionada", st == 200 and ds.get("type") == "mysql" and ds.get("readOnly"),
           f"{ds.get('name')} · usuário {ds.get('user')} · banco {ds.get('jsonData', {}).get('database')}")
    st, r = http("GET", f"/api/datasources/uid/{DS_UID}/health")
    checar("o Grafana conecta ao MySQL", st == 200 and r.get("status") == "OK", r.get("message", ""))
    st, d = http("GET", "/api/dashboards/uid/estufa")
    meta = d.get("meta", {}) if st == 200 else {}
    checar("painel provisionado na pasta Estufa", st == 200 and meta.get("provisioned") and meta.get("folderTitle") == "Estufa",
           f"{d.get('dashboard', {}).get('title')}")
    st, _ = http("GET", "/api/dashboards/uid/estufa", auth=False)
    checar("abre sem login (só leitura)", st == 200)
    st, r = http("POST", "/api/dashboards/db", {"dashboard": {"title": "teste anônimo"}}, auth=False)
    checar("sem login não dá para criar painel", st in (401, 403), f"HTTP {st}")
    st, home = http("GET", "/api/dashboards/home", auth=False)
    checar("é a página inicial", st == 200 and home.get("dashboard", {}).get("uid") == "estufa")

    print("2. O usuário do banco só lê")
    # o Grafana devolve só "query failed"; o motivo (Error 1142 ... command denied) fica no log dele
    for comando, sql in (("DELETE", "DELETE FROM `pel220_urn_ngsi-ld_ChamberSensor_001_ChamberSensor` WHERE 1 = 0"),
                         ("CREATE", "CREATE TABLE fei.teste_grafana (x INT)")):
        erro, _, _ = consultar(sql, "table", a.janela)
        log = subprocess.run(["docker", "logs", "--since", "30s", "estufa-grafana"], capture_output=True, text=True,
                             encoding="utf-8", errors="replace")
        negado = f"{comando} command denied to user 'grafana'" in log.stdout + log.stderr
        checar(f"{comando} é recusado pelo MySQL", erro and negado, "Error 1142: command denied" if negado else erro)

    print(f"3. Cada consulta de cada painel (como a tela, janela {a.janela})")
    paineis = [p for p in d["dashboard"]["panels"] if p["type"] != "row"]
    for p in paineis:
        erros, linhas, valores = [], 0, []
        for t in p["targets"]:
            e, n, v = consultar(t["rawSql"], t.get("format", "table"), a.janela)
            if e:
                erros.append(e)
            linhas += n
            valores += v
        precisa = p["title"] in COM_VALOR
        amostra = next((v for v in valores if not isinstance(v, (int, float)) or v < 1e9), None)
        det = (erros[0][:120] if erros else f"{linhas} linha(s)" + (f", ex.: {amostra}" if amostra is not None else ""))
        checar(f"{p['type']:15} {p['title']}", not erros and (valores or not precisa), det)

    falhas = [n for n, ok in resultados if not ok]
    print(f"\n{'OK' if not falhas else 'FALHOU'}: {len(resultados) - len(falhas)}/{len(resultados)} verificações")
    return 1 if falhas else 0


if __name__ == "__main__":
    sys.exit(main())
