"""Simulador da estufa (E6): faz o papel do ESP32 e da física, com o mesmo contrato MQTT (decisão 0005).

Laços:
  - física + nó: um passo de 1 s simulado; ACELERACAO passos por segundo real;
  - publicação: a cada PUBLICAR_S segundos REAIS, com "ts" na hora real (o X1 compara com o TimeInstant);
    portas, intertravamento e relé publicam também na hora em que mudam (evento);
  - comandos: assinatura de /<apikey>/+/cmd; a resposta vai em /json/<apikey>/<id>/cmdexe;
  - página e API em http://localhost:8080 (estado, porta, falhas, cenário).

Regra de ouro da Aula 8: não publica nada antes de os 13 dispositivos estarem provisionados no IoT Agent.
"""
from __future__ import annotations

import json
import os
import random
import sys
import threading
import time
import urllib.request
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import paho.mqtt.client as mqtt

from dispositivos import FALHAS_SENSOR, No, criar_sensores
from fisica import Fisica

AQUI = Path(__file__).resolve().parent
ENV = os.environ.get
MQTT_HOST, MQTT_PORT = ENV("MQTT_HOST", "localhost"), int(ENV("MQTT_PORT", "1883"))
MQTT_USUARIO, MQTT_SENHA = ENV("MQTT_USUARIO", ""), ENV("MQTT_SENHA", "")   # E12: broker com senha e ACL
APIKEY, IOTA = ENV("APIKEY", "estufa"), ENV("IOTA", "http://localhost:4041")
SERVICE, SERVICEPATH = ENV("FIWARE_SERVICE", "fei"), ENV("FIWARE_SERVICEPATH", "/pel220")
ACELERACAO = float(ENV("ACELERACAO", "1"))
PUBLICAR_S = float(ENV("PUBLICAR_S", "5"))
WATCHDOG_S = float(ENV("WATCHDOG_S", "60"))
PORTA_HTTP = int(ENV("PORTA", "8080"))
LIMITES = Path(ENV("LIMITES", str(AQUI / "limites.json")))
DISPOSITIVOS = Path(ENV("DISPOSITIVOS", str(AQUI / "dispositivos.json")))

trava = threading.Lock()


def agora_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def log(msg: str) -> None:
    print(f"{datetime.now():%H:%M:%S} {msg}", flush=True)


class Simulador:
    def __init__(self):
        self.lim = json.loads(LIMITES.read_text(encoding="utf-8"))
        self.ids = [d["device_id"] for d in json.loads(DISPOSITIVOS.read_text(encoding="utf-8"))["dispositivos"]]
        self.rng = random.Random(int(ENV("SEMENTE", "1")))
        self.fis = Fisica(float(ENV("T_SALA", "25")), float(ENV("UR_SALA", "55")))
        self.sens = criar_sensores(self.rng)
        self.no = No(self.lim, float(ENV("T_SALA_REF", "25")), WATCHDOG_S)
        self.falhas_atuador = {"exaustao": False, "circulacao": False, "silica": False}
        self.desconectado = False              # nó parou de publicar (falha de comunicação)
        self.aceleracao = ACELERACAO
        self.pronto = False                    # provisionamento conferido
        self.ultimo_pub = 0.0
        self.publicados = 0
        self.eventos: list[str] = []
        self.ultimo_estado_evento = None
        self.cli = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="estufa-simulada")
        if MQTT_USUARIO:
            self.cli.username_pw_set(MQTT_USUARIO, MQTT_SENHA)
        self.cli.on_connect = self._conectou
        self.cli.on_message = self._mensagem

    # ---- MQTT ----
    def _conectou(self, cli, _u, _f, rc, _p=None):
        if rc.is_failure:      # E12: senha errada ou usuário sem permissão → o broker recusa; paho tenta de novo
            log(f"MQTT RECUSADO por {MQTT_HOST}:{MQTT_PORT} ({rc}): confira MQTT_USUARIO e MQTT_SENHA")
            return
        log(f"MQTT conectado a {MQTT_HOST}:{MQTT_PORT} como {MQTT_USUARIO or 'anônimo'} ({rc})")
        cli.subscribe(f"/{APIKEY}/+/cmd", qos=1)

    def _mensagem(self, _cli, _u, msg):
        dev = msg.topic.split("/")[2]
        try:
            corpo = json.loads(msg.payload.decode())
        except ValueError:
            log(f"comando ilegível em {msg.topic}: {msg.payload!r}")
            return
        respostas = {}
        with trava:
            for nome, valor in corpo.items():
                respostas[nome] = self.no.comando(nome, valor, time.time())
        for nome, info in respostas.items():
            self.evento(f"comando {dev}.{nome}={corpo[nome]} → {info}")
        if not self.desconectado:
            self.cli.publish(f"/json/{APIKEY}/{dev}/cmdexe", json.dumps(respostas), qos=1)

    def evento(self, txt: str) -> None:
        log(txt)
        self.eventos = ([f"{datetime.now():%H:%M:%S} {txt}"] + self.eventos)[:40]

    # ---- provisionamento ----
    def esperar_provisionamento(self) -> None:
        cab = {"fiware-service": SERVICE, "fiware-servicepath": SERVICEPATH}
        while True:
            try:
                req = urllib.request.Request(f"{IOTA}/iot/devices?limit=1000", headers=cab)
                with urllib.request.urlopen(req, timeout=5) as r:
                    existentes = {d["device_id"] for d in json.load(r).get("devices", []) if d.get("apikey") == APIKEY}
                faltam = [i for i in self.ids if i not in existentes]
                if not faltam:
                    log(f"provisionamento conferido: {len(self.ids)} dispositivos. Começando a publicar.")
                    self.pronto = True
                    return
                log(f"aguardando provisionamento: faltam {len(faltam)} ({', '.join(faltam[:4])}…)")
            except OSError as e:
                log(f"IoT Agent indisponível ({e}); tentando de novo")
            time.sleep(3)

    # ---- o que vai para a plataforma ----
    def cargas(self) -> dict[str, dict]:
        no, L, ts = self.no, self.no.leituras, agora_iso()

        def m(d):
            d = {k: (round(v, 2) if isinstance(v, float) else v) for k, v in d.items() if v is not None}
            return {**d, "ts": ts} if d else None

        return {
            "camara001": m({"t": L["S1.t"], "h": L["S1.h"]}),
            "camara002": m({"t": L["S2.t"], "h": L["S2.h"]}),
            "cfs001": m({"t": L["S3.t"], "h": L["S3.h"]}),
            "eletr001": m({"t": L["S5.t"]}),
            "porta001": m({"s": "open" if L["porta_camara"] else "closed"}),
            "porta002": m({"s": "open" if L["porta_cfs"] else "closed"}),
            "fumaca001": m({"g": L["S7.g"], "a": (L["S7.g"] or 0) > no.FUMACA}),
            "aquec001": m({"p": round(no.h * 100), "t": L["S4.t"], "i": no.interlock, "a": no.alvo_atual}),
            "exaust001": m({"v": round(no.exaustao * 100), "r": round(L["rpm_exaust"])}),
            "circ001": m({"v": round(no.circulacao * 100), "r": round(L["rpm_circ"])}),
            "silica001": m({"s": "on" if no.silica_ligada else "off", "m": no.silica_modo}),
            "damper001": m({"o": 100 if no.damper else 0}),
            "rele001": m({"s": "tripped" if no.emergencia else "on", "e": no.botao_emergencia}),
        }

    def publicar(self, apenas: list[str] | None = None) -> None:
        if not self.pronto or self.desconectado:
            return
        for dev, carga in self.cargas().items():
            if carga and (apenas is None or dev in apenas):
                self.cli.publish(f"/json/{APIKEY}/{dev}/attrs", json.dumps(carga), qos=0)
                self.publicados += 1

    # ---- um passo de 1 s simulado ----
    def passo(self) -> None:
        dt, no, fis, fa = 1.0, self.no, self.fis, self.falhas_atuador
        exaust = 0.0 if fa["exaustao"] else no.exaustao
        circ = 0.0 if fa["circulacao"] else no.circulacao
        silica = no.silica_ligada and not fa["silica"]
        fis.passo(dt, no.ssr, exaust, circ, no.damper, silica)
        rpm_e = 2000 * exaust + (self.rng.gauss(0, 20) if exaust else 0)
        rpm_c = 3000 * circ + (self.rng.gauss(0, 30) if circ else 0)
        no.ler(self.sens, fis, dt, max(0.0, rpm_e), max(0.0, rpm_c))
        no.ciclo(dt, time.time())
        estado = (fis.porta_camara, fis.porta_cfs, no.interlock, no.emergencia, no.silica_ligada)
        if estado != self.ultimo_estado_evento:
            if self.ultimo_estado_evento is not None:
                mud = [n for n, a, b in zip(("porta da câmara", "porta do CFS", "interlock", "emergência", "sílica"),
                                            self.ultimo_estado_evento, estado) if a != b]
                self.evento(f"mudou: {', '.join(mud)} · interlock={no.interlock} · T={no.T_cam}")
                self.publicar(["porta001", "porta002", "aquec001", "rele001", "silica001", "exaust001", "damper001"])
            self.ultimo_estado_evento = estado

    def rodar(self) -> None:
        self.cli.connect_async(MQTT_HOST, MQTT_PORT, keepalive=30)
        self.cli.loop_start()
        threading.Thread(target=self.esperar_provisionamento, daemon=True).start()
        prox = time.monotonic()
        while True:
            with trava:
                self.passo()
                agora = time.time()
                if agora - self.ultimo_pub >= PUBLICAR_S:
                    self.ultimo_pub = agora
                    self.publicar()
            prox += 1.0 / max(0.1, self.aceleracao)
            espera = prox - time.monotonic()
            if espera > 0:
                time.sleep(espera)
            else:
                prox = time.monotonic()        # atrasou: não tenta recuperar passos perdidos

    # ---- página e API ----
    def estado(self) -> dict:
        no = self.no
        return {"verdade": self.fis.verdade(), "leituras": no.leituras, "cargas": self.cargas() if no.leituras else {},
                "no": {"alvo": no.alvo, "alvo_atual": no.alvo_atual, "interlock": no.interlock,
                       "travas": sorted(no.travas), "emergencia": no.emergencia, "potencia_pct": round(no.h * 100),
                       "ssr": no.ssr, "exaustao_pct": round(no.exaustao * 100), "circulacao_pct": round(no.circulacao * 100),
                       "damper": no.damper, "silica": no.silica_ligada, "silica_modo": no.silica_modo,
                       "botao_emergencia": no.botao_emergencia, "T_camara_no": no.T_cam,
                       "watchdog": {"armado": no.armado, "s_sem_mensagem": round(time.time() - no.ultimo_msg_real, 1)
                                    if no.armado else None, "limite_s": no.watchdog_s},
                       "relogio_s": no.t},
                "falhas": {"sensores": {k: s.falha for k, s in self.sens.items()}, "atuadores": self.falhas_atuador,
                           "ssr_curto": self.fis.ssr_curto, "ptc_queimado": self.fis.ptc_queimado,
                           "no_desconectado": self.desconectado},
                "config": {"aceleracao": self.aceleracao, "publicar_s": PUBLICAR_S, "provisionado": self.pronto,
                           "publicacoes": self.publicados, "apikey": APIKEY},
                "eventos": self.eventos}

    def acao(self, a: dict) -> str:
        """Ações do "mundo" (o que a física ou uma pessoa faz), nunca da plataforma."""
        fis, no, tipo = self.fis, self.no, a.get("acao")
        perfis = self.lim["perfis_material"]
        if tipo == "porta_camara":
            fis.porta_camara = bool(a["aberta"])
        elif tipo == "porta_cfs":
            fis.porta_cfs = bool(a["aberta"])
        elif tipo == "imprimir":
            mat = a.get("material", "ABS")
            fis.mesa_alvo = float(perfis[mat]["temp_mesa"])
        elif tipo == "parar_impressao":
            fis.mesa_alvo = None
        elif tipo == "t_sala":
            fis.t_sala = float(a["valor"])
        elif tipo == "botao_emergencia":
            no.botao_emergencia = bool(a["acionado"])
        elif tipo == "rearmar":
            r = no.rearmar()
            self.evento(f"rearme: {r}")
            return r
        elif tipo == "falha_sensor":
            if a["sensor"] not in self.sens or a.get("falha") not in FALHAS_SENSOR + [None]:
                return "sensor ou falha desconhecidos"
            self.sens[a["sensor"]].injetar(a.get("falha"))
        elif tipo == "falha_atuador":
            self.falhas_atuador[a["atuador"]] = bool(a["ativa"])
        elif tipo == "ssr_curto":
            fis.ssr_curto = bool(a["ativa"])
        elif tipo == "ptc_queimado":
            fis.ptc_queimado = bool(a["ativa"])
        elif tipo == "fumaca":
            fis.fumaca_extra = float(a.get("nivel", 0))
        elif tipo == "no_desconectado":
            self.desconectado = bool(a["ativa"])
        elif tipo == "silica_trocada":
            fis.sat = 1.0
        elif tipo == "watchdog":                 # só para testes: encurtar o watchdog de comunicação
            no.watchdog_s = max(1.0, float(a["valor"]))
        elif tipo == "aceleracao":
            self.aceleracao = max(0.1, min(600.0, float(a["valor"])))
        else:
            return f"ação desconhecida: {tipo}"
        self.evento(f"mundo: {json.dumps(a, ensure_ascii=False)}")
        return "ok"


def servidor_http(sim: Simulador) -> None:
    pagina = (AQUI / "pagina.html").read_bytes()

    class H(BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass

        def _json(self, obj, st=200):
            b = json.dumps(obj, ensure_ascii=False).encode()
            self.send_response(st)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(b)))
            self.end_headers()
            self.wfile.write(b)

        def do_GET(self):
            if self.path in ("/", "/index.html"):
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.end_headers()
                self.wfile.write(pagina)
            elif self.path == "/estado":
                with trava:
                    self._json(sim.estado())
            elif self.path == "/health":
                self._json({"ok": True, "provisionado": sim.pronto})
            else:
                self._json({"erro": "não encontrado"}, 404)

        def do_POST(self):
            if self.path != "/acao":
                return self._json({"erro": "não encontrado"}, 404)
            try:
                a = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
                with trava:
                    r = sim.acao(a)
                self._json({"resultado": r}, 200 if r in ("ok", "rearmado") else 400)
            except (ValueError, KeyError) as e:
                self._json({"erro": str(e)}, 400)

    ThreadingHTTPServer(("0.0.0.0", PORTA_HTTP), H).serve_forever()


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", line_buffering=True)
    s = Simulador()
    log(f"simulador da estufa · aceleração {ACELERACAO:g}× · publica a cada {PUBLICAR_S:g} s · watchdog {WATCHDOG_S:g} s")
    threading.Thread(target=servidor_http, args=(s,), daemon=True).start()
    s.rodar()
