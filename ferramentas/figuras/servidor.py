"""Servidor local que gera as figuras do projeto (SVG e PNG) a partir dos diagramas Mermaid dos .md.

Uso, na pasta do projeto:
    python ferramentas/figuras/servidor.py
e abra http://127.0.0.1:8765/ferramentas/figuras/renderizar.html no navegador. A página desenha cada diagrama que
tenha uma legenda "**Figura X.**" logo acima e manda o SVG e o PNG de volta para este servidor, que os grava em
docs/figuras/. Depois, rode python wireframe/atualizar_estado.py para a aba "Figuras e decisões" mostrar as novas.

O Mermaid vem de ferramentas/figuras/mermaid.min.js se o arquivo existir (funciona sem internet); senão, do CDN.
Só biblioteca padrão. Só aceita conexões do próprio computador e só grava em docs/figuras/.
"""
from __future__ import annotations

import json
import re
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

RAIZ = Path(__file__).resolve().parents[2]
DESTINO = RAIZ / "docs" / "figuras"
FONTES = ["docs/03-falhas-e-seguranca.md", "docs/arquitetura.md", "docs/dispositivos.md", "docs/modelo-de-dados.md", "docs/plataforma.md", "docs/simulador.md", "docs/controlador.md", "docs/historico.md", "docs/painel.md", "docs/gemeo-digital.md", "docs/experimentos.md", "docs/modelo-ameacas.md", "docs/reprodutibilidade.md"]
NOME_OK = re.compile(r"^[A-Za-z0-9-]+\.(svg|png)$")
PORTA = 8765


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *a, **k):
        super().__init__(*a, directory=str(RAIZ), **k)

    def do_GET(self):
        if urlparse(self.path).path == "/fontes":
            corpo = json.dumps(FONTES).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(corpo)))
            self.end_headers()
            self.wfile.write(corpo)
            return
        super().do_GET()

    def do_POST(self):
        u = urlparse(self.path)
        nome = parse_qs(u.query).get("arquivo", [""])[0]
        if u.path != "/salvar" or not NOME_OK.match(nome):
            self.send_error(400, "nome de arquivo inválido")
            return
        dados = self.rfile.read(int(self.headers.get("Content-Length", 0)))
        DESTINO.mkdir(parents=True, exist_ok=True)
        (DESTINO / nome).write_bytes(dados)
        print(f"gravado docs/figuras/{nome} ({len(dados) // 1024} kB)")
        self.send_response(204)
        self.end_headers()

    def log_message(self, *a):  # silencia o log de cada GET
        pass


if __name__ == "__main__":
    print(f"Abra http://127.0.0.1:{PORTA}/ferramentas/figuras/renderizar.html  (Ctrl+C para parar)")
    ThreadingHTTPServer(("127.0.0.1", PORTA), Handler).serve_forever()
