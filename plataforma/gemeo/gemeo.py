"""Gêmeo digital da estufa (E10): o modelo térmico acompanhando a estufa pela plataforma.

O gêmeo só sabe o que chega ao Orion. Ele NÃO lê a verdade do simulador: assim, o mesmo serviço funcionaria com o
ESP32 real. O que ele sabe e o que ele supõe:
  - sabe (pela subscrição): temperatura de S1 e S2, potência do PTC, alvo ativo no nó, porta da câmara, exaustão,
    damper, e da estufa o modo, o alvo, a confirmação da impressão e a temperatura da mesa do perfil;
  - supõe: a mesa só está quente com a impressão confirmada (PRINTING); a sala, ele estima (ver abaixo);
  - usa os parâmetros do projeto (config/limites.json e docs/01): UA = 5,8 W/K, C = 12 000 J/K, PTC = 200 W,
    k_mesa = 1,1 W/K, e as perdas extras de exaustão (15 W/K), damper (3 W/K) e porta (20 W/K).

Três saídas, gravadas na entidade EnclosureTwin:001 (só o gêmeo escreve nela):
  1. ESPELHO (mirrorTemperature, mirrorError): o modelo rodando em paralelo com as entradas medidas, sem nunca ser
     corrigido pela medida. Reinicia na medida a cada nova tarefa (IDLE → HEATING) ou por pedido. É o que se valida.
  2. PREVISÃO (predictedTemperature, timeToTarget): a partir da medida de agora, simula o nó com a mesma lei de
     controle dele por 10 min (horizonte) e até chegar a alvo − 2 °C (H2, RNF-01).
     modelError = previsão feita há 10 min − medida de agora.
  3. SALA (ambientTemperature): ninguém mede a sala. Em IDLE, com tudo desligado e a câmara parada há 10 min, a
     câmara está à temperatura da sala, e o gêmeo aprende com ela.
Mais a sincronização: syncAge = idade, no gêmeo, da última medida da câmara (agora − dateObserved do nó).

Relógio: o modelo anda no tempo do PROCESSO (ACELERACAO × real), igual ao simulador e ao controlador.
HTTP (porta 5002): GET /status, GET /health, POST /notify (Orion), POST /acao
    {"acao": "aceleracao", "valor": 10} · {"acao": "reiniciar_espelho"}
Só biblioteca padrão.
"""
from __future__ import annotations

import json
import os
import sys
import threading
import time
import urllib.error
import urllib.request
from collections import deque
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ENV = os.environ.get
ORION = ENV("ORION", "http://localhost:1026")
TENANT = {"fiware-service": ENV("FIWARE_SERVICE", "fei"), "fiware-servicepath": ENV("FIWARE_SERVICEPATH", "/pel220")}
PORTA = int(ENV("PORTA", "5002"))
NOTIFICAR_EM = ENV("NOTIFICAR_EM", f"http://gemeo:{PORTA}/notify")
PUBLICAR_S = float(ENV("PUBLICAR_S", "5"))         # a cada quantos segundos REAIS o gêmeo escreve no Orion
HORIZONTE_S = float(ENV("HORIZONTE_S", "600"))     # horizonte da previsão, segundos de processo
DESCRICAO = "gemeo digital da estufa E10"          # sem parênteses: o Orion os proíbe
TWIN, ENC = "urn:ngsi-ld:EnclosureTwin:001", "urn:ngsi-ld:Enclosure:001"
S1, S2 = "urn:ngsi-ld:ChamberSensor:001", "urn:ngsi-ld:ChamberSensor:002"
HEATER, PORTA_CAM = "urn:ngsi-ld:Heater:001", "urn:ngsi-ld:DoorSensor:001"
EXAUST, DAMPER = "urn:ngsi-ld:Fan:001", "urn:ngsi-ld:Damper:001"
TIPOS = ["ChamberSensor", "Heater", "DoorSensor", "Fan", "Damper", "Enclosure"]
ATRIBUTOS = ["temperature", "heaterPower", "activeSetpoint", "doorState", "speed", "position", "mode",
             "targetTemperature", "bedTemperature", "printConfirmed", "dateObserved"]

# parâmetros do modelo (os do projeto; o simulador usa os mesmos — ver a ressalva em docs/gemeo-digital.md)
UA, CAP, PTC_W, K_MESA = 5.8, 12000.0, 200.0, 1.1
EXAUST_WK, DAMPER_WK, PORTA_WK = 15.0, 3.0, 20.0
TAU_MESA = 120.0                    # s: a mesa chega ao alvo em poucos minutos
T_SALA_REF = 25.0                   # o que o NÓ supõe da sala na antecipação (mesma constante do firmware)
PASSO = 2.0                         # s de processo por passo de integração (τ = C/UA ≈ 2 070 s)

trava = threading.Lock()


def log(msg):
    print(f"{datetime.now():%H:%M:%S} {msg}", flush=True)


def orion(metodo, caminho, corpo=None):
    dados = json.dumps(corpo).encode() if corpo is not None else None
    h = dict(TENANT)
    if dados is not None:
        h["Content-Type"] = "application/json"
    req = urllib.request.Request(ORION + caminho, data=dados, method=metodo, headers=h)
    try:
        with urllib.request.urlopen(req, timeout=5) as r:
            t = r.read().decode()
            return r.status, (json.loads(t) if t else None), dict(r.headers)
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode(), {}


def derivada(T, p_w, t_mesa, ua, t_sala):
    """C · dT/dt = P + k·(T_mesa − T) − UA_ef·(T − T_sala)   (o mesmo nó único da decisão 0005)."""
    return (p_w + K_MESA * (t_mesa - T) - ua * (T - t_sala)) / CAP


def lei_do_no(T, alvo):
    """A lei de controle do nó (decisão 0006): proporcional + antecipação, numa janela de 10 s do SSR."""
    if alvo <= 0:
        return 0.0
    return max(0.0, min(1.0, 0.25 * (alvo - T) + UA * (alvo - T_SALA_REF) / PTC_W))


class Gemeo:
    def __init__(self):
        self.aceleracao = float(ENV("ACELERACAO", "1"))
        self.t_sala = float(ENV("T_SALA_GEMEO", "25"))     # chute inicial; aprendido em IDLE
        self.ent: dict[str, dict] = {}
        self.subscricao = {"id": None, "situacao": "criando"}
        self.t_proc = 0.0                                   # relógio do processo (s)
        self.espelho: float | None = None                   # T do espelho
        self.mesa_espelho: float | None = None
        self.espelho_desde = None                           # t_proc do último reinício
        self.modo_anterior = None
        self.previsoes: deque = deque()                     # (t_proc_alvo, T prevista) para o modelError
        self.erro_modelo: float | None = None
        self.prevista: float | None = None
        self.ate_alvo: float | None = None
        self.hist_T: deque = deque()                        # (t_proc, T) dos últimos 10 min, para a sala
        self.t_pub = 0.0
        self.contadores = {"notificacoes": 0, "publicacoes": 0, "erros": 0, "reinicios_espelho": 0}
        self.eventos: deque = deque(maxlen=30)

    # ---------- entradas (o que a plataforma sabe) ----------
    def atr(self, eid, nome, padrao=None):
        v = self.ent.get(eid, {}).get(nome)
        return padrao if v is None else v

    def T_medida(self):
        ts = [self.atr(i, "temperature") for i in (S1, S2)]
        ts = [float(t) for t in ts if isinstance(t, (int, float))]
        return sum(ts) / len(ts) if ts else None

    def entradas(self):
        modo = self.atr(ENC, "mode", "IDLE")
        # mesa quente: imprimindo, ou impressão já confirmada numa tarefa ativa (o procedimento do RNF-01: o usuário
        # manda imprimir e confirma junto com o início da tarefa, e a mesa aquece junto com a câmara)
        imprimindo = modo == "PRINTING" or (modo in ("HEATING", "STABLE", "DOOR_OPEN")
                                            and self.atr(ENC, "printConfirmed") is True)
        porta = self.atr(PORTA_CAM, "doorState") == "open"
        exaust = float(self.atr(EXAUST, "speed", 0) or 0) / 100
        damper = float(self.atr(DAMPER, "position", 0) or 0) > 0
        return {
            "p_w": float(self.atr(HEATER, "heaterPower", 0) or 0) / 100 * PTC_W,
            "alvo_no": float(self.atr(HEATER, "activeSetpoint", 0) or 0),
            "porta": porta, "exaustao": exaust, "damper": damper, "modo": modo,
            "alvo": float(self.atr(ENC, "targetTemperature", 0) or 0),
            "mesa_alvo": float(self.atr(ENC, "bedTemperature", 0) or 0) if imprimindo else None,
            "ua": UA + EXAUST_WK * exaust + (DAMPER_WK if damper else 0) + (PORTA_WK if porta else 0),
        }

    def idade_medida(self):
        """Segundos reais desde a medição (dateObserved, carimbado pelo nó) da última leitura de S1."""
        d = self.atr(S1, "dateObserved")
        if not d:
            return None
        try:
            t = datetime.fromisoformat(str(d).replace("Z", "+00:00"))
            return (datetime.now(timezone.utc) - t).total_seconds()
        except ValueError:
            return None

    def evento(self, txt):
        self.eventos.appendleft(f"{datetime.now():%H:%M:%S} {txt}")
        log(txt)

    # ---------- o Orion ----------
    def garantir_subscricao(self):
        while True:
            try:
                st, lista, _ = orion("GET", "/v2/subscriptions?limit=1000")
                if st != 200:
                    raise RuntimeError(f"GET /v2/subscriptions respondeu {st}")
                existente = next((s for s in lista if s.get("description") == DESCRICAO), None)
                if existente:
                    self.subscricao = {"id": existente["id"], "situacao": "já existia (reaproveitada)"}
                else:
                    corpo = {"description": DESCRICAO,
                             "subject": {"entities": [{"idPattern": ".*", "type": t} for t in TIPOS],
                                         "condition": {"attrs": ATRIBUTOS[:-1]}},
                             "notification": {"http": {"url": NOTIFICAR_EM}, "attrs": ATRIBUTOS,
                                              "attrsFormat": "keyValues"}}
                    st, r, cab = orion("POST", "/v2/subscriptions", corpo)
                    if st != 201:
                        raise RuntimeError(f"POST /v2/subscriptions respondeu {st}: {r}")
                    self.subscricao = {"id": cab.get("Location", "").rsplit("/", 1)[-1], "situacao": "criada"}
                self.evento(f"subscrição {self.subscricao['situacao']}: {self.subscricao['id']}")
                for t in TIPOS:
                    st, ents, _ = orion("GET", f"/v2/entities?type={t}&options=keyValues&limit=100")
                    if st == 200:
                        with trava:
                            for e in ents:
                                self.ent[e["id"]] = e
                return
            except (OSError, RuntimeError) as e:
                self.subscricao["situacao"] = f"erro: {e}"
                log(f"Orion indisponível ({e}); tentando de novo")
                time.sleep(3)

    def notificacao(self, corpo):
        with trava:
            self.contadores["notificacoes"] += 1
            for e in corpo.get("data", []):
                self.ent.setdefault(e["id"], {}).update(e)

    def publicar(self, e):
        def num(v, unidade):
            return {"type": "Number", "value": round(v, 2), "metadata": {"unitCode": {"type": "Text", "value": unidade}}}
        corpo = {"id": TWIN, "type": "EnclosureTwin",
                 "refEnclosure": {"type": "Relationship", "value": ENC},
                 "predictionHorizon": num(HORIZONTE_S, "SEC"),
                 "ambientTemperature": num(self.t_sala, "CEL"),
                 "dateObserved": {"type": "DateTime",
                                  "value": datetime.now(timezone.utc).isoformat(timespec="milliseconds")
                                  .replace("+00:00", "Z")}}
        if self.espelho is not None:
            corpo["mirrorTemperature"] = num(self.espelho, "CEL")
        T = self.T_medida()
        if self.espelho is not None and T is not None:
            corpo["mirrorError"] = num(self.espelho - T, "CEL")
        if self.prevista is not None:
            corpo["predictedTemperature"] = num(self.prevista, "CEL")
        corpo["timeToTarget"] = num(-1 if self.ate_alvo is None else self.ate_alvo, "SEC")
        if self.erro_modelo is not None:
            corpo["modelError"] = num(self.erro_modelo, "CEL")
        idade = self.idade_medida()
        if idade is not None:
            corpo["syncAge"] = num(idade, "SEC")
        st, r, _ = orion("POST", "/v2/entities?options=upsert", corpo)
        if st in (201, 204):
            self.contadores["publicacoes"] += 1
        else:
            self.contadores["erros"] += 1
            log(f"Orion recusou a EnclosureTwin: {st} {r}")

    # ---------- o modelo ----------
    def reiniciar_espelho(self, motivo, mesa_fria=False):
        T = self.T_medida()
        if T is None:
            return
        self.espelho, self.espelho_desde = T, self.t_proc
        e = self.entradas()
        self.mesa_espelho = T if (mesa_fria or e["mesa_alvo"] is None) else e["mesa_alvo"]
        self.contadores["reinicios_espelho"] += 1
        self.evento(f"espelho reiniciado na medida ({T:.2f} °C): {motivo}")

    def simular(self, T, mesa, e, duracao, ate=None):
        """Avança o modelo com a LEI DO NÓ (não com a potência medida): é a previsão do que vai acontecer.
        Devolve (T no fim, segundos até T ≥ ate, ou None)."""
        t, chegou = 0.0, None
        alvo_mesa = e["mesa_alvo"] if e["mesa_alvo"] is not None else self.t_sala
        # o nó retoma em rampa de 1 °C/min depois de uma porta aberta: se o alvo ativo está abaixo do alvo da tarefa,
        # a previsão sobe o alvo do nó nesse ritmo até o da tarefa (o controlador manda o da tarefa + correção pequena)
        rampa = e["alvo"] > 0 and 0 < e["alvo_no"] < e["alvo"] - 0.5
        while t < duracao:
            alvo_no = min(e["alvo"], e["alvo_no"] + t / 60.0) if rampa else e["alvo_no"]
            h = 0.0 if e["porta"] else lei_do_no(T, alvo_no)
            mesa += (alvo_mesa - mesa) * PASSO / TAU_MESA
            T += derivada(T, h * PTC_W, mesa, e["ua"], self.t_sala) * PASSO
            t += PASSO
            if ate is not None and chegou is None and T >= ate:
                chegou = t
                if duracao > HORIZONTE_S:
                    break
        return T, chegou

    def passo(self, dt_real):
        dt = dt_real * self.aceleracao
        self.t_proc += dt
        T = self.T_medida()
        if T is None:
            return
        e = self.entradas()
        # nova tarefa: o espelho começa da medida
        if e["modo"] == "HEATING" and self.modo_anterior in (None, "IDLE", "COOLING"):
            self.reiniciar_espelho("nova tarefa (IDLE → HEATING)", mesa_fria=True)
        self.modo_anterior = e["modo"]
        if self.espelho is None:
            self.reiniciar_espelho("partida do gêmeo")

        # 1. espelho: entradas MEDIDAS (potência que o nó relatou), sem correção pela medida
        alvo_mesa = e["mesa_alvo"] if e["mesa_alvo"] is not None else self.t_sala
        n = max(1, int(dt / PASSO + 0.5))
        for _ in range(n):
            self.mesa_espelho += (alvo_mesa - self.mesa_espelho) * (dt / n) / TAU_MESA
            self.espelho += derivada(self.espelho, e["p_w"], self.mesa_espelho, e["ua"], self.t_sala) * (dt / n)

        # 3. sala: em IDLE, tudo desligado e a câmara parada (< 0,5 °C em 10 min) → a câmara está à temperatura da sala
        self.hist_T.append((self.t_proc, T))
        while self.hist_T and self.hist_T[0][0] < self.t_proc - 600:
            self.hist_T.popleft()
        parada = (self.hist_T and self.t_proc - self.hist_T[0][0] >= 590
                  and max(x for _, x in self.hist_T) - min(x for _, x in self.hist_T) < 0.5)
        if e["modo"] == "IDLE" and e["p_w"] == 0 and not e["porta"] and e["exaustao"] == 0 and parada:
            self.t_sala += (T - self.t_sala) * min(1.0, dt / 1800)

        # erro da previsão: a que foi feita HORIZONTE_S atrás para agora
        while self.previsoes and self.previsoes[0][0] <= self.t_proc:
            _, prev = self.previsoes.popleft()
            self.erro_modelo = prev - T

    def prever(self):
        """2. previsão a partir da medida de agora (chamada a cada publicação)."""
        T = self.T_medida()
        if T is None:
            return
        e = self.entradas()
        mesa = self.mesa_espelho if self.mesa_espelho is not None else T
        self.prevista, _ = self.simular(T, mesa, e, HORIZONTE_S)
        self.previsoes.append((self.t_proc + HORIZONTE_S, self.prevista))
        if e["alvo"] <= 0:
            self.ate_alvo = None
        elif T >= e["alvo"] - 2:
            self.ate_alvo = 0.0
        else:
            _, chegou = self.simular(T, mesa, e, 3 * 3600, ate=e["alvo"] - 2)
            self.ate_alvo = chegou                          # None = não chega em 3 h (publicado como −1)

    # ---------- HTTP ----------
    def acao(self, a):
        tipo = a.get("acao")
        if tipo == "aceleracao":
            self.aceleracao = max(0.1, min(600.0, float(a["valor"])))
            self.evento(f"relógio do processo: {self.aceleracao:g}×")
        elif tipo == "reiniciar_espelho":
            self.reiniciar_espelho("pedido")
        else:
            return f"ação desconhecida: {tipo}"
        return "ok"

    def status(self):
        T = self.T_medida()
        return {
            "aceleracao": self.aceleracao, "t_processo_s": round(self.t_proc, 1),
            "subscricao": self.subscricao, "contadores": self.contadores,
            "medida": None if T is None else round(T, 3),
            "espelho": None if self.espelho is None else round(self.espelho, 3),
            "erro_espelho": None if (T is None or self.espelho is None) else round(self.espelho - T, 3),
            "espelho_desde_s": None if self.espelho_desde is None else round(self.t_proc - self.espelho_desde, 1),
            "prevista": None if self.prevista is None else round(self.prevista, 2), "horizonte_s": HORIZONTE_S,
            "erro_previsao": None if self.erro_modelo is None else round(self.erro_modelo, 3),
            "ate_alvo_s": self.ate_alvo, "t_sala_estimada": round(self.t_sala, 2),
            "idade_medida_s": self.idade_medida(), "entradas": self.entradas(), "eventos": list(self.eventos),
        }


def servidor(g: Gemeo):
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
            if self.path in ("/", "/status"):
                with trava:
                    self._json(g.status())
            elif self.path == "/health":
                self._json({"ok": g.subscricao["id"] is not None})
            else:
                self._json({"erro": "não encontrado"}, 404)

        def do_POST(self):
            n = int(self.headers.get("Content-Length", 0))
            try:
                corpo = json.loads(self.rfile.read(n) or b"{}")
            except ValueError:
                return self._json({"erro": "JSON inválido"}, 400)
            if self.path == "/notify":
                g.notificacao(corpo)
                return self._json({})
            if self.path == "/acao":
                try:
                    with trava:
                        r = g.acao(corpo)
                except (KeyError, ValueError, TypeError) as e:
                    r = f"erro: {e}"
                return self._json({"resultado": r}, 200 if r == "ok" else 400)
            self._json({"erro": "não encontrado"}, 404)

    ThreadingHTTPServer(("0.0.0.0", PORTA), H).serve_forever()


def laco(g: Gemeo):
    ultimo = time.monotonic()
    while True:
        time.sleep(0.5)
        agora = time.monotonic()
        try:
            with trava:
                g.passo(agora - ultimo)
                publicar = agora - g.t_pub >= PUBLICAR_S
                if publicar:
                    g.t_pub = agora
                    g.prever()
            if publicar:
                g.publicar(g.entradas())
        except Exception as e:
            g.contadores["erros"] += 1
            log(f"erro no passo: {e!r}")
        ultimo = agora


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", line_buffering=True)
    g = Gemeo()
    log(f"gêmeo digital da estufa · aceleração {g.aceleracao:g}× · horizonte {HORIZONTE_S:g} s · {NOTIFICAR_EM}")
    threading.Thread(target=servidor, args=(g,), daemon=True).start()
    g.garantir_subscricao()
    laco(g)
