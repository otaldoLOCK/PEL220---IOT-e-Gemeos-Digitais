"""Testa o modelo de dados no Orion: cada JSON desta pasta é aceito e volta igual (marco da Aula 7).

Para cada arquivo NN-<Tipo>.json:
  1. apaga a entidade, se ela já existir (o teste pode ser repetido);
  2. POST /v2/entities com o JSON normalizado;
  3. GET /v2/entities/<id> (normalizado) e confere, atributo por atributo:
     - o tipo NGSI voltou igual ao enviado;
     - o valor voltou igual;
     - o valor é coerente com o tipo (regra da seção 6.7 da Aula 6);
     - o metadado unitCode, quando enviado, voltou;
  4. confere o id em URN com o tipo (urn:ngsi-ld:<Tipo>:...).
No fim, consulta tudo o que pertence à estufa (q=refEnclosure==...) e apaga as entidades, salvo com --manter.

Uso (com o Orion no ar):
    python testar_modelo.py                       # Orion em http://localhost:1026, tenant fei, caminho /teste_modelo
    python testar_modelo.py --orion http://localhost:1026 --manter
    python testar_modelo.py --postman             # também gera a coleção do Postman com os mesmos testes

Só biblioteca padrão.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import urllib.error
import urllib.request
from datetime import datetime
from pathlib import Path

PASTA = Path(__file__).resolve().parent
ENCLOSURE = "urn:ngsi-ld:Enclosure:001"

REGRAS = {
    "Number": lambda v: isinstance(v, (int, float)) and not isinstance(v, bool),
    "Boolean": lambda v: isinstance(v, bool),
    "Text": lambda v: isinstance(v, str),
    "DateTime": lambda v: isinstance(v, str) and _data(v),
    "Relationship": lambda v: isinstance(v, str) and re.match(r"^urn:ngsi-ld:[A-Z][A-Za-z]+:", v) is not None,
}
PROIBIDOS = set('<>"\'=;()')  # o Orion recusa estes caracteres em valores de texto


def _data(v: str) -> bool:
    try:
        datetime.fromisoformat(v.replace("Z", "+00:00"))
        return True
    except ValueError:
        return False


def pedir(metodo: str, url: str, cab: dict, corpo: dict | None = None) -> tuple[int, object]:
    dados = json.dumps(corpo).encode() if corpo is not None else None
    h = dict(cab)
    if dados is not None:
        h["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=dados, method=metodo, headers=h)
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            txt = r.read().decode()
            return r.status, (json.loads(txt) if txt else None)
    except urllib.error.HTTPError as e:
        txt = e.read().decode()
        return e.code, (json.loads(txt) if txt.startswith("{") else txt)


def conferir(enviado: dict, lido: dict) -> list[str]:
    erros = []
    if not re.match(rf"^urn:ngsi-ld:{enviado['type']}:", lido.get("id", "")):
        erros.append(f"id {lido.get('id')} não é urn:ngsi-ld:{enviado['type']}:…")
    for nome, a in enviado.items():
        if nome in ("id", "type"):
            continue
        b = lido.get(nome)
        if b is None:
            erros.append(f"{nome}: não voltou")
            continue
        if b["type"] != a["type"]:
            erros.append(f"{nome}: tipo {a['type']} voltou {b['type']}")
        if a["type"] == "DateTime":
            iguais = _data(b["value"]) and datetime.fromisoformat(a["value"].replace("Z", "+00:00")) == \
                datetime.fromisoformat(b["value"].replace("Z", "+00:00"))
        else:
            iguais = b["value"] == a["value"]
        if not iguais:
            erros.append(f"{nome}: valor {a['value']!r} voltou {b['value']!r}")
        regra = REGRAS.get(b["type"])
        if regra and not regra(b["value"]):
            erros.append(f"{nome}: valor {b['value']!r} incoerente com o tipo {b['type']}")
        if a["type"] == "Text" and PROIBIDOS & set(a["value"]):
            erros.append(f"{nome}: texto com caractere proibido pelo Orion")
        u = a.get("metadata", {}).get("unitCode")
        if u and b.get("metadata", {}).get("unitCode", {}).get("value") != u["value"]:
            erros.append(f"{nome}: unitCode {u['value']} não voltou")
    return erros


def gerar_postman(arquivos: list[Path], destino: Path) -> None:
    teste = (PASTA / "teste_postman.js").read_text(encoding="utf-8").splitlines()
    itens = []
    for p in arquivos:
        e = json.loads(p.read_text(encoding="utf-8"))
        url_ent = "{{orion}}/v2/entities"
        itens.append({"name": f"{e['type']} — cria", "request": {
            "method": "POST", "header": [{"key": "Content-Type", "value": "application/json"}],
            "body": {"mode": "raw", "raw": json.dumps(e, ensure_ascii=False, indent=2)},
            "url": url_ent},
            "event": [{"listen": "test", "script": {"exec": [
                'pm.test("201 Created", () => pm.response.to.have.status(201));']}}]})
        itens.append({"name": f"{e['type']} — lê de volta", "request": {
            "method": "GET", "header": [], "url": f"{url_ent}/{e['id']}"},
            "event": [{"listen": "test", "script": {"exec": teste}}]})
    for p in arquivos:
        e = json.loads(p.read_text(encoding="utf-8"))
        itens.append({"name": f"{e['type']} — remove", "request": {
            "method": "DELETE", "header": [], "url": f"{{{{orion}}}}/v2/entities/{e['id']}?type={e['type']}"},
            "event": [{"listen": "test", "script": {"exec": [
                'pm.test("204 No Content", () => pm.response.to.have.status(204));']}}]})
    col = {
        "info": {"name": "Estufa — modelo de dados (E4)",
                 "description": "Cria cada entidade do modelo de dados, lê de volta e confere os tipos (Aula 6, seção 6.7). "
                                "Gerada por plataforma/modelo-de-dados/testar_modelo.py --postman.",
                 "schema": "https://schema.getpostman.com/json/collection/v2.1.0/collection.json"},
        "item": itens,
        "variable": [{"key": "orion", "value": "http://localhost:1026"}],
        "auth": None,
        "event": [{"listen": "prerequest", "script": {"exec": [
            "pm.request.headers.upsert({key: 'fiware-service', value: 'fei'});",
            "pm.request.headers.upsert({key: 'fiware-servicepath', value: '/teste_modelo'});"]}}],
    }
    destino.write_text(json.dumps(col, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Coleção do Postman: {destino.name} ({len(itens)} requisições)")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--orion", default="http://localhost:1026")
    ap.add_argument("--service", default="fei")
    ap.add_argument("--servicepath", default="/teste_modelo",
                    help="caminho só dos testes: o /pel220 é da plataforma (Orion definitivo) e o teste apaga o que cria")
    ap.add_argument("--manter", action="store_true", help="não apaga as entidades no fim")
    ap.add_argument("--postman", action="store_true", help="gera também a coleção do Postman")
    a = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")  # o console do Windows não imprime ✓ e ✗ em cp1252

    cab = {"fiware-service": a.service, "fiware-servicepath": a.servicepath}
    arquivos = sorted(PASTA.glob("[0-9][0-9]-*.json"))
    if a.postman:
        gerar_postman(arquivos, PASTA / "estufa-modelo-de-dados.postman_collection.json")

    st, ver = pedir("GET", f"{a.orion}/version", {})
    if st != 200:
        print(f"Orion fora do ar em {a.orion}")
        return 2
    print(f"Orion {ver['orion']['version']} · {a.service}{a.servicepath}\n")

    falhas = 0
    for p in arquivos:
        e = json.loads(p.read_text(encoding="utf-8"))
        url = f"{a.orion}/v2/entities/{e['id']}"
        pedir("DELETE", f"{url}?type={e['type']}", cab)
        st, resp = pedir("POST", f"{a.orion}/v2/entities", cab, e)
        if st != 201:
            print(f"✗ {p.name}: POST {st} {resp}")
            falhas += 1
            continue
        st, lido = pedir("GET", url, cab)
        erros = conferir(e, lido) if st == 200 else [f"GET {st}"]
        n = len(e) - 2
        if erros:
            falhas += 1
            print(f"✗ {p.name}: {len(erros)} problema(s)")
            for x in erros:
                print("    -", x)
        else:
            print(f"✓ {p.name:28} {e['type']:18} {n:2} atributos voltaram iguais")

    st, lista = pedir("GET", f"{a.orion}/v2/entities?q=refEnclosure=={ENCLOSURE}&options=keyValues&attrs=id&limit=100", cab)
    print(f"\nPertencem à estufa (q=refEnclosure==…): {len(lista) if st == 200 else st} entidades")

    if not a.manter:
        for p in arquivos:
            e = json.loads(p.read_text(encoding="utf-8"))
            pedir("DELETE", f"{a.orion}/v2/entities/{e['id']}?type={e['type']}", cab)
        print("Entidades de teste removidas (use --manter para deixá-las no Orion).")

    print(f"\n{'OK' if not falhas else 'FALHOU'}: {len(arquivos) - falhas}/{len(arquivos)} tipos aceitos e lidos sem surpresa.")
    return 1 if falhas else 0


if __name__ == "__main__":
    sys.exit(main())
