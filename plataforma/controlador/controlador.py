"""Controlador da estufa (E7): a aplicação que fecha o laço pela plataforma.

Conforto fica aqui; segurança fica no nó e no hardware (decisão 0002). O controlador:
  1. cria sozinho, na partida, a subscrição no Orion (se ainda não existir) para câmara, portas, aquecedor e relé;
  2. guarda o último valor de cada entidade notificada;
  3. a cada 0,5 s roda a máquina de estados da tarefa (docs/04, Figura C-1) e decide:
       - o alvo do aquecedor (perfil, ajuste do usuário, rampa de resfriamento do ABS, correção do erro de regime);
       - a exaustão (mínimo do PLA, alívio se passar do alvo, 100 % no resfriamento direto);
  4. manda os comandos ao ORION (nunca direto ao nó) e repete o setpoint a cada 20 s, mesmo sem mudança,
     porque o nó desliga o aquecedor após 60 s sem notícia da plataforma (watchdog, E6);
  5. escreve na Enclosure:001 o modo, o alvo, a temperatura da câmara, o prazo e a confirmação.

O usuário fala com ele pela página http://localhost:5001 (iniciar, confirmar a impressão, +30 min, encerrar, ajustar
o alvo). É a "interface do usuário" que o modelo de dados deixou em aberto.

Tempo: as regras da tarefa (45 min de pré-aquecimento, rampa de 1 °C/min…) correm no relógio do PROCESSO, que anda
ACELERACAO vezes o real, igual ao simulador. A repetição do setpoint e o prazo de comunicação correm no relógio REAL.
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
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

AQUI = Path(__file__).resolve().parent
ENV = os.environ.get
ORION = ENV("ORION", "http://localhost:1026")
TENANT = {"fiware-service": ENV("FIWARE_SERVICE", "fei"), "fiware-servicepath": ENV("FIWARE_SERVICEPATH", "/pel220")}
PORTA = int(ENV("PORTA", "5001"))
NOTIFICAR_EM = ENV("NOTIFICAR_EM", f"http://controlador:{PORTA}/notify")
REPETIR_S = float(ENV("REPETIR_S", "20"))          # repetição do setpoint (≤ metade do watchdog de 60 s)
LIMITES = Path(ENV("LIMITES", str(AQUI / "limites.json")))
DESCRICAO = "controlador da estufa E7"   # sem parênteses: o Orion proíbe ( ) < > " ' = ; em textos
ENC = "urn:ngsi-ld:Enclosure:001"
HEATER, EXAUST = "urn:ngsi-ld:Heater:001", "urn:ngsi-ld:Fan:001"
TIPOS = ["ChamberSensor", "DoorSensor", "Heater", "PowerRelay", "FilamentBoxSensor", "ElectronicsSensor"]
ATRIBUTOS = ["temperature", "relativeHumidity", "doorState", "interlock", "heaterPower", "activeSetpoint",
             "relayState", "emergencyStop", "dateObserved"]

trava = threading.Lock()


def log(msg):
    print(f"{datetime.now():%H:%M:%S} {msg}", flush=True)


def agora_iso(dt: datetime | None = None) -> str:
    return (dt or datetime.now(timezone.utc)).isoformat(timespec="milliseconds").replace("+00:00", "Z")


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


class Controlador:
    def __init__(self):
        self.lim = json.loads(LIMITES.read_text(encoding="utf-8"))
        self.perfis = {k: v for k, v in self.lim["perfis_material"].items() if not k.startswith("_")}
        self.tar = self.lim["tarefa"]
        self.aceleracao = float(ENV("ACELERACAO", "1"))
        self.ent: dict[str, dict] = {}            # último estado conhecido de cada entidade (keyValues)
        # a tarefa
        self.estado = "IDLE"                      # IDLE HEATING STABLE PRINTING COOLING DOOR_OPEN + falhas
        self.material: str | None = None
        self.alvo = 0.0                           # alvo do usuário (perfil + ajuste)
        self.duracao_s = 0.0                      # duração informada (fatiador), em tempo de processo
        self.confirmada = False
        self.t_proc = 0.0                         # relógio de processo (s)
        self.t_estado = 0.0                       # quando entrou no estado atual (relógio de processo)
        self.t_perto = None                       # desde quando |T − alvo| < 1 °C
        self.t_estavel = None
        self.restante_s = None                    # contagem da impressão (processo)
        self.avisou_fim = False
        self.rampa: float | None = None           # alvo da rampa de resfriamento do ABS
        self.correcao = 0.0                       # ajuste lento contra o erro de regime do nó (°C)
        self.antes_da_porta = None
        self.antes_da_falha = None
        self.t_inicio = 0.0                       # início do aquecimento (o limite de 45 min não zera ao abrir a porta)
        self.alertou = False
        # comandos
        self.sp_enviado = None
        self.t_sp_real = 0.0
        self.exaust_enviada = None
        self.t_ex_real = 0.0
        self.alivio = False                       # exaustão de alívio (passou do alvo), com histerese
        self.eventos: deque = deque(maxlen=60)
        self.contadores = {"notificacoes": 0, "comandos": 0, "erros": 0}
        self.subscricao = {"id": None, "situacao": "aguardando o Orion"}
        self.t_enc_real = 0.0

    # ---------- leitura do que a plataforma sabe ----------
    def atr(self, eid, nome, padrao=None):
        return self.ent.get(eid, {}).get(nome, padrao)

    def T_camara(self):
        """Média de S1 e S2 (as que existirem). A segurança do nó usa a maior; o conforto usa a melhor estimativa."""
        vs = [self.atr(f"urn:ngsi-ld:ChamberSensor:00{i}", "temperature") for i in (1, 2)]
        vs = [v for v in vs if isinstance(v, (int, float))]
        return sum(vs) / len(vs) if vs else None

    def porta_aberta(self):
        return self.atr("urn:ngsi-ld:DoorSensor:001", "doorState") == "open"

    def evento(self, txt):
        log(txt)
        self.eventos.appendleft(f"{datetime.now():%H:%M:%S} {txt}")

    # ---------- subscrição ----------
    def garantir_subscricao(self):
        while True:
            try:
                st, lista, _ = orion("GET", "/v2/subscriptions?limit=1000")
                if st != 200:
                    raise RuntimeError(f"GET /v2/subscriptions respondeu {st}")
                for s in lista:
                    if s.get("description") == DESCRICAO:
                        self.subscricao = {"id": s["id"], "situacao": "já existia (reaproveitada)"}
                        break
                else:
                    corpo = {"description": DESCRICAO,
                             "subject": {"entities": [{"idPattern": ".*", "type": t} for t in TIPOS],
                                         "condition": {"attrs": ATRIBUTOS[:-1]}},
                             "notification": {"http": {"url": NOTIFICAR_EM}, "attrs": ATRIBUTOS,
                                              "attrsFormat": "keyValues"}}
                    # sem "throttling": ele vale para a subscrição inteira e engoliria notificações de outras entidades
                    st, r, cab = orion("POST", "/v2/subscriptions", corpo)
                    if st != 201:
                        raise RuntimeError(f"POST /v2/subscriptions respondeu {st}: {r}")
                    self.subscricao = {"id": cab.get("Location", "").rsplit("/", 1)[-1], "situacao": "criada"}
                self.evento(f"subscrição {self.subscricao['situacao']}: {self.subscricao['id']}")
                # estado inicial, sem esperar a próxima notificação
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

    # ---------- comandos (sempre pelo Orion) ----------
    def comandar(self, eid, tipo, nome, valor):
        st, r, _ = orion("PATCH", f"/v2/entities/{eid}/attrs?type={tipo}", {nome: {"type": "command", "value": valor}})
        self.contadores["comandos"] += 1
        if st != 204:
            self.contadores["erros"] += 1
            self.evento(f"comando {nome}={valor} para {eid} falhou: {st} {r}")
        return st

    def enviar(self, alvo_no: float, exaustao: float, agora_real: float):
        """Setpoint quando muda ou a cada REPETIR_S (sinal de vida); exaustão só quando muda."""
        sp = round(alvo_no, 1)
        if sp != self.sp_enviado or (sp > 0 and agora_real - self.t_sp_real >= REPETIR_S):
            if self.comandar(HEATER, "Heater", "setpoint", sp) == 204:
                if sp != self.sp_enviado:
                    self.evento(f"setpoint → {sp:g} °C")
                self.sp_enviado, self.t_sp_real = sp, agora_real
        ex = int(round(exaustao * 100 / 5) * 5)
        # no máximo um comando de exaustão a cada 10 s, salvo para desligar ou ir a 100 %
        if ex != self.exaust_enviada and (agora_real - self.t_ex_real >= 10 or ex in (0, 100)):
            self.t_ex_real = agora_real
            if self.comandar(EXAUST, "Fan", "setSpeed", ex) == 204:
                self.evento(f"exaustão → {ex} %")
                self.exaust_enviada = ex

    def publicar_estufa(self, agora_real, forcar=False):
        if not forcar and agora_real - self.t_enc_real < 5:
            return
        self.t_enc_real = agora_real
        T = self.T_camara()
        perfil = self.perfis.get(self.material or "", {})
        prazo = None
        if self.restante_s is not None:
            prazo = datetime.now(timezone.utc) + timedelta(seconds=self.restante_s / self.aceleracao)
        corpo = {
            "mode": {"type": "Text", "value": self.estado},
            "targetTemperature": {"type": "Number", "value": self.alvo if self.estado not in ("IDLE",) else 0,
                                  "metadata": {"unitCode": {"type": "Text", "value": "CEL"}}},
            "printConfirmed": {"type": "Boolean", "value": self.confirmada},
            "taskDeadline": {"type": "DateTime", "value": agora_iso(prazo) if prazo else "1970-01-01T00:00:00.000Z"},
        }
        if self.material:
            corpo["material"] = {"type": "Text", "value": self.material}
            corpo["bedTemperature"] = {"type": "Number", "value": perfil.get("temp_mesa", 0),
                                       "metadata": {"unitCode": {"type": "Text", "value": "CEL"}}}
        if T is not None:
            corpo["chamberTemperature"] = {"type": "Number", "value": round(T, 2),
                                           "metadata": {"unitCode": {"type": "Text", "value": "CEL"}}}
        st, r, _ = orion("PATCH", f"/v2/entities/{ENC}/attrs", corpo)
        if st != 204:
            self.contadores["erros"] += 1
            log(f"Enclosure não atualizada: {st} {r}")

    # ---------- máquina de estados ----------
    def ir(self, novo, motivo=""):
        if novo != self.estado:
            self.evento(f"{self.estado} → {novo}" + (f" ({motivo})" if motivo else ""))
            self.estado, self.t_estado = novo, self.t_proc
            self.publicar_estufa(time.time(), forcar=True)

    def tarefa_ativa(self):
        return self.estado not in ("IDLE",) and self.material is not None and self.estado != "COOLING"

    def encerrar(self, motivo):
        perfil = self.perfis[self.material]
        T = self.T_camara() or 25
        self.rampa = min(self.alvo, T) if perfil["resfriamento"]["modo"] == "rampa" else None
        self.restante_s, self.confirmada, self.correcao = None, False, 0.0
        self.ir("COOLING", motivo)

    def passo(self, dt_real: float):
        """Uma volta da máquina de estados; dt_real em segundos reais."""
        dt = dt_real * self.aceleracao
        self.t_proc += dt
        agora_real = time.time()
        T = self.T_camara()
        interlock = self.atr(HEATER, "interlock", "none")
        rele = self.atr("urn:ngsi-ld:PowerRelay:001", "relayState", "on")
        perfil = self.perfis.get(self.material or "", None)
        c = self.lim["camara"]

        # 1. falhas vindas do nó (o nó já agiu; o controlador só reflete e decide a tarefa)
        if rele == "tripped":
            if self.estado != "EMERGENCY":
                if self.material and self.estado not in ("IDLE", "COOLING"):
                    self.restante_s, self.confirmada = None, False
                self.ir("EMERGENCY", f"relé aberto pelo nó · interlock {interlock}")
            self.enviar(0, 0, agora_real)
            self.publicar_estufa(agora_real)
            return
        if self.estado == "EMERGENCY":                 # rearme feito no nó: tarefa já foi cancelada
            self.material = None
            self.ir("IDLE", "rearme no nó")
        falha = {"overtemp": "CRITICAL", "runaway": "CRITICAL", "fan": "CRITICAL", "sensor": "SAFE_MODE"}.get(interlock)
        if falha:
            if self.estado not in ("CRITICAL", "SAFE_MODE"):
                self.antes_da_falha = self.estado
            self.ir(falha, f"interlock {interlock}")
            self.publicar_estufa(agora_real)
            return                                     # mantém o último setpoint: o nó já desligou o PTC
        if self.estado in ("CRITICAL", "SAFE_MODE"):
            volta = self.antes_da_falha if self.antes_da_falha in ("COOLING", "IDLE") else (
                "PRINTING" if self.confirmada else "HEATING")
            self.ir(volta, "intertravamento liberado")

        # 2. porta (o nó já cortou o PTC; aqui é só o modo e a volta)
        if self.porta_aberta() and self.estado in ("HEATING", "STABLE", "PRINTING"):
            self.antes_da_porta = self.estado
            self.ir("DOOR_OPEN", "porta da câmara aberta")
        elif self.estado == "DOOR_OPEN" and not self.porta_aberta():
            self.ir("PRINTING" if self.antes_da_porta == "PRINTING" else "HEATING", "porta fechada (o nó retoma em rampa)")
            self.t_perto = None

        # 3. a tarefa
        alvo_no, exaust = 0.0, 0.0
        if self.estado in ("HEATING", "STABLE", "PRINTING", "DOOR_OPEN") and perfil:
            perto = T is not None and abs(T - self.alvo) < 1.0
            if self.estado == "HEATING":
                self.t_perto = (self.t_perto if self.t_perto is not None else self.t_proc) if perto else None
                if self.t_perto is not None and self.t_proc - self.t_perto >= 60:
                    self.t_estavel = self.t_proc
                    self.ir("PRINTING" if self.confirmada else "STABLE", "|T − alvo| < 1 °C por 60 s")
                elif self.t_proc - self.t_inicio > self.tar["preaquecimento_max_s"] and not self.confirmada:
                    self.encerrar("pré-aquecimento passou de 45 min")
                    return
            elif self.estado == "STABLE":
                if self.t_proc - self.t_estado > self.tar["confirmacao_impressao_max_s"]:
                    self.encerrar("15 min estável sem confirmar a impressão")
                    return
            if self.estado == "PRINTING" and self.restante_s is not None:
                self.restante_s -= dt
                if not self.avisou_fim and self.restante_s <= self.tar["aviso_antes_do_fim_s"]:
                    self.avisou_fim = True
                    self.evento("faltam 5 min: dá para estender +30 min")
                if self.restante_s <= 0:
                    self.encerrar("tempo da tarefa esgotado")
                    return
            # correção lenta do erro de regime (o nó não sabe a mesa nem a sala): só estável e com a porta fechada
            if self.estado in ("STABLE", "PRINTING") and T is not None and interlock == "none":
                self.correcao = max(-3.0, min(3.0, self.correcao - 0.002 * (T - self.alvo) * dt))
            alvo_no = max(perfil["ajuste_min"] - 3, min(52.0, self.alvo + self.correcao))
            alvo_no = max(25.0, alvo_no)
            # exaustão: mínimo do perfil; alívio proporcional se passar do alvo, com histerese (liga acima de
            # alvo + 1 °C, desliga abaixo de alvo + 0,3 °C). Sem ela, o ruído em torno do alvo virava um comando
            # de exaustão a cada poucos segundos.
            exaust = perfil["exaustao_min_pct"] / 100
            if T is not None:
                if T > self.alvo + 1.0:
                    self.alivio = True
                elif T < self.alvo + 0.3:
                    self.alivio = False
            if self.alivio:
                exaust = max(exaust, min(1.0, 0.3 * (T - self.alvo)))
        elif self.estado == "COOLING" and perfil:
            fim = perfil["resfriamento"]["temp_fim"]
            if self.rampa is not None:                 # ABS: rampa de −1 °C/min até 35 °C
                self.rampa = max(fim, self.rampa - perfil["resfriamento"]["rampa_c_por_min"] * dt / 60)
                alvo_no = self.rampa if self.rampa >= 25 else 0
                if T is not None and T > self.rampa + 0.5:
                    exaust = min(1.0, 0.3 * (T - self.rampa))
            else:                                      # PLA / PETG: aquecedor desligado, exaustão a 100 %
                exaust = 1.0
            terminou = T is not None and T <= fim + (0.5 if self.rampa is not None else 0)
            # com a sala quente (30 °C), o resfriamento direto até 30 °C pode não terminar: limite de 90 min
            if terminou or self.t_proc - self.t_estado > 90 * 60:
                self.material, self.rampa = None, None
                self.ir("IDLE", f"câmara a {T:.1f} °C" + (" ≤ fim do perfil" if terminou else " (90 min resfriando)"))
                alvo_no, exaust = 0.0, 0.0
        self.enviar(alvo_no, exaust, agora_real)
        acima = T is not None and T > c["temp_alerta"]
        if acima and not self.alertou:
            self.evento(f"ALERTA: câmara a {T:.1f} °C (> {c['temp_alerta']} °C)")
        self.alertou = acima
        self.publicar_estufa(agora_real)

    def retomar(self):
        """Na partida, retoma a tarefa gravada na Enclosure:001 (o Orion guarda o presente; ele não some se o
        controlador reiniciar). Sem isso, um reinício do controlador abandonaria a impressão no meio."""
        st, e, _ = orion("GET", f"/v2/entities/{ENC}?options=keyValues")
        if st != 200:
            return
        modo, mat = e.get("mode"), e.get("material")
        if modo not in ("HEATING", "STABLE", "PRINTING", "DOOR_OPEN", "COOLING") or mat not in self.perfis:
            return
        self.material, self.alvo = mat, float(e.get("targetTemperature") or self.perfis[mat]["temp_padrao"])
        self.confirmada = bool(e.get("printConfirmed"))
        if modo == "COOLING":
            T = self.T_camara() or self.alvo
            self.rampa = min(self.alvo, T) if self.perfis[mat]["resfriamento"]["modo"] == "rampa" else None
            self.estado = "COOLING"
        else:
            if self.confirmada and not e.get("taskDeadline", "1970").startswith("1970"):
                fim = datetime.fromisoformat(e["taskDeadline"].replace("Z", "+00:00"))
                self.restante_s = max(0.0, (fim - datetime.now(timezone.utc)).total_seconds() * self.aceleracao)
            self.estado = "PRINTING" if self.confirmada else "HEATING"
            self.t_inicio = self.t_proc
        self.t_estado = self.t_proc
        self.evento(f"tarefa retomada da Enclosure: {mat} · alvo {self.alvo:g} °C · {self.estado}"
                    + (f" · faltam {self.restante_s / 60:.0f} min" if self.restante_s is not None else ""))

    # ---------- ações do usuário ----------
    def acao(self, a: dict) -> str:
        tipo = a.get("acao")
        if tipo == "iniciar":
            if self.estado not in ("IDLE",):
                return f"já há uma tarefa ({self.estado})"
            mat = a.get("material")
            if mat not in self.perfis:
                return f"material desconhecido: {mat}"
            p = self.perfis[mat]
            dur = float(a.get("duracao_min", 0)) * 60
            if not 0 < dur <= self.tar["duracao_max_s"]:
                return "duração entre 1 min e 24 h"
            alvo = float(a.get("alvo", p["temp_padrao"]))
            if not p["ajuste_min"] <= alvo <= p["ajuste_max"]:
                return f"alvo fora da faixa do {mat} ({p['ajuste_min']}–{p['ajuste_max']} °C)"
            self.material, self.alvo, self.duracao_s = mat, alvo, dur
            self.confirmada, self.restante_s, self.avisou_fim, self.correcao = False, None, False, 0.0
            self.t_perto, self.t_inicio = None, self.t_proc
            ur = self.atr("urn:ngsi-ld:FilamentBoxSensor:001", "relativeHumidity")
            if isinstance(ur, (int, float)) and ur > p["ur_max_cfs"]:
                self.evento(f"aviso: UR do CFS {ur:.0f} % acima do recomendado para {mat} ({p['ur_max_cfs']} %)")
            self.ir("HEATING", f"{mat} · alvo {alvo:g} °C · {dur / 60:g} min")
            return "ok"
        if tipo == "confirmar":
            if self.estado not in ("HEATING", "STABLE", "DOOR_OPEN"):
                return f"nada a confirmar em {self.estado}"
            self.confirmada = True
            self.restante_s = self.duracao_s + self.tar["margem_tolerancia_s"]
            self.evento(f"impressão confirmada: contagem de {self.restante_s / 60:.0f} min (duração + 15 min)")
            if self.estado == "STABLE":
                self.ir("PRINTING", "impressão confirmada")
            self.publicar_estufa(time.time(), forcar=True)
            return "ok"
        if tipo == "estender":
            if self.estado != "PRINTING" or self.restante_s is None:
                return "só durante a impressão"
            self.restante_s += self.tar["extensao_s"]
            self.avisou_fim = False
            self.evento("tarefa estendida em 30 min")
            return "ok"
        if tipo == "encerrar":
            if not self.material or self.estado in ("IDLE", "COOLING", "EMERGENCY"):
                return f"nada a encerrar em {self.estado}"
            self.encerrar("encerrada pelo usuário")
            return "ok"
        if tipo == "alvo":
            p = self.perfis.get(self.material or "")
            v = float(a["valor"])
            if not p or self.estado in ("IDLE", "COOLING"):
                return "sem tarefa"
            if not p["ajuste_min"] <= v <= p["ajuste_max"]:
                return f"fora da faixa do {self.material} ({p['ajuste_min']}–{p['ajuste_max']} °C)"
            self.evento(f"alvo ajustado: {self.alvo:g} → {v:g} °C")
            self.alvo, self.correcao = v, 0.0
            if self.estado == "STABLE":
                self.t_perto = None
            return "ok"
        if tipo == "aceleracao":                       # para testes: o mesmo fator do simulador
            self.aceleracao = max(0.1, min(600.0, float(a["valor"])))
            return "ok"
        return f"ação desconhecida: {tipo}"

    def status(self):
        T = self.T_camara()
        return {"estado": self.estado, "material": self.material, "alvo": self.alvo, "correcao": round(self.correcao, 2),
                "setpoint_enviado": self.sp_enviado, "exaustao_enviada": self.exaust_enviada,
                "T_camara": round(T, 2) if T is not None else None, "confirmada": self.confirmada,
                "restante_min": round(self.restante_s / 60, 1) if self.restante_s is not None else None,
                "no_estado_min": round((self.t_proc - self.t_estado) / 60, 1),
                "interlock": self.atr(HEATER, "interlock"), "porta": self.atr("urn:ngsi-ld:DoorSensor:001", "doorState"),
                "rele": self.atr("urn:ngsi-ld:PowerRelay:001", "relayState"),
                "ur_cfs": self.atr("urn:ngsi-ld:FilamentBoxSensor:001", "relativeHumidity"),
                "aceleracao": self.aceleracao, "subscricao": self.subscricao, "contadores": self.contadores,
                "perfis": {k: {"padrao": v["temp_padrao"], "min": v["ajuste_min"], "max": v["ajuste_max"]}
                           for k, v in self.perfis.items()},
                "eventos": list(self.eventos)}


def servidor(ctl: Controlador):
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
            elif self.path == "/status":
                with trava:
                    self._json(ctl.status())
            elif self.path == "/health":
                self._json({"ok": ctl.subscricao["id"] is not None})
            else:
                self._json({"erro": "não encontrado"}, 404)

        def do_POST(self):
            n = int(self.headers.get("Content-Length", 0))
            try:
                corpo = json.loads(self.rfile.read(n) or b"{}")
            except ValueError:
                return self._json({"erro": "JSON inválido"}, 400)
            if self.path == "/notify":
                ctl.notificacao(corpo)
                return self._json({})
            if self.path == "/acao":
                try:
                    with trava:
                        r = ctl.acao(corpo)
                except (KeyError, ValueError, TypeError) as e:
                    r = f"erro: {e}"
                return self._json({"resultado": r}, 200 if r == "ok" else 400)
            self._json({"erro": "não encontrado"}, 404)

    ThreadingHTTPServer(("0.0.0.0", PORTA), H).serve_forever()


def laco(ctl: Controlador):
    ultimo = time.monotonic()
    while True:
        time.sleep(0.5)
        agora = time.monotonic()
        try:
            with trava:
                ctl.passo(agora - ultimo)
        except Exception as e:                          # o laço não pode morrer: o nó desligaria por watchdog
            ctl.contadores["erros"] += 1
            log(f"erro no passo: {e!r}")
        ultimo = agora


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", line_buffering=True)
    c = Controlador()
    log(f"controlador da estufa · aceleração {c.aceleracao:g}× · repete o setpoint a cada {REPETIR_S:g} s · {NOTIFICAR_EM}")
    threading.Thread(target=servidor, args=(c,), daemon=True).start()
    c.garantir_subscricao()
    c.retomar()
    laco(c)
