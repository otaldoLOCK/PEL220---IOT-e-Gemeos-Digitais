"""Os dispositivos do nó: sensores com erro e falhas, e o nó (ESP32) com o controle e os intertravamentos.

Separação que a E10 usa (verdade × medida × o que a plataforma sabe):
  - fisica.py      → a verdade
  - Sensor.ler()   → o que o sensor mede (ruído, erro sistemático, quantização, falha)
  - No             → o que o nó decide com as medidas, e o que ele publica (o que a plataforma vai saber)

Intertravamentos (docs/dispositivos.md §1.4), testados a cada 1 s, por prioridade:
    estop > smoke > overtemp > runaway > sensor > fan > door > comms
Nenhum depende da rede, nenhum é desfeito por comando remoto.
"""
from __future__ import annotations

import random
from collections import deque

from fisica import CAP, PTC_W, UA

PRIORIDADE = ["estop", "smoke", "overtemp", "runaway", "sensor", "fan", "door", "comms"]
FALHAS_SENSOR = ["travado", "pico", "deriva", "desconectado"]


class Sensor:
    """Um canal de medida: verdade + erro sistemático + ruído gaussiano, quantizado; com falha injetável."""

    def __init__(self, rng: random.Random, sigma: float, desvio: float = 0.0, quant: float = 0.01,
                 lim: tuple[float, float] | None = None):
        self.rng, self.sigma, self.desvio, self.quant, self.lim = rng, sigma, desvio, quant, lim
        self.falha: str | None = None
        self.deriva = 0.0
        self.ultimo: float | None = None

    def ler(self, verdade: float, dt: float) -> float | None:
        if self.falha == "desconectado":
            return None
        if self.falha == "travado" and self.ultimo is not None:
            return self.ultimo
        if self.falha == "deriva":
            self.deriva += 0.5 / 60 * dt            # 0,5 °C (ou ponto de UR) por minuto
        v = verdade + self.desvio + self.deriva + self.rng.gauss(0, self.sigma)
        if self.falha == "pico":
            v += 15.0
            self.falha = None                        # um pico só
        v = round(v / self.quant) * self.quant
        if self.lim:
            v = max(self.lim[0], min(self.lim[1], v))
        self.ultimo = round(v, 4)
        return self.ultimo

    def injetar(self, falha: str | None) -> None:
        self.falha = falha
        if falha is None:
            self.deriva = 0.0


def criar_sensores(rng: random.Random) -> dict[str, Sensor]:
    """Erros da tabela real × simulado (docs/dispositivos.md §6). S2 (BME280) é pior e lê 0,4 °C acima."""
    ur = (0.0, 100.0)
    return {
        "S1.t": Sensor(rng, 0.1), "S1.h": Sensor(rng, 1.0, lim=ur, quant=0.1),
        "S2.t": Sensor(rng, 0.3, desvio=0.4), "S2.h": Sensor(rng, 2.0, desvio=-1.5, lim=ur, quant=0.1),
        "S3.t": Sensor(rng, 0.1), "S3.h": Sensor(rng, 1.0, lim=ur, quant=0.1),
        "S4.t": Sensor(rng, 0.1, quant=0.0625),     # DS18B20 na saída do PTC
        "S5.t": Sensor(rng, 0.1, quant=0.0625),     # DS18B20 na eletrônica
        "S7.g": Sensor(rng, 0.5, lim=(0.0, 100.0), quant=0.1),
    }


class No:
    """O ESP32: lê, protege, controla e publica. Ciclo de 1 s simulado (docs/dispositivos.md, Figura E3-2)."""

    def __init__(self, lim: dict, t_sala_ref: float, watchdog_s: float):
        self.lim, self.t_sala_ref, self.watchdog_s = lim, t_sala_ref, watchdog_s
        c = lim["camara"]
        self.T_CRIT, self.T_EMERG, self.HIST = c["temp_critico"], c["temp_emergencia_sw"], c["histerese"]
        self.SAIDA_CRIT = lim["aquecedor"]["temp_saida_critico"]
        self.ELETR_CRIT = lim["eletronica_impressora"]["temp_critico"]
        self.FUMACA = lim["fumaca_mq2"]["limiar_adc"] / 4095 * 100     # 1800 de 4095 → 44 %
        self.RW = lim["runaway"]
        self.SENS_TIMEOUT = lim["sensores"]["timeout_s"]
        self.FAIXA = lim["sensores"]["faixa_valida_c"]
        self.RPM_MIN, self.PWM_MIN = lim["ventiladores"]["rpm_min"], lim["ventiladores"]["pwm_min_verificacao_pct"] / 100
        a9 = lim["cfs"]["ventilador_a9"]
        self.A9_LIGA, self.A9_DESLIGA = a9["liga_acima_ur"], a9["desliga_abaixo_ur"]

        self.alvo = 0.0                 # setpoint aceito (°C; 0 = desligado)
        self.alvo_atual = 0.0           # alvo em uso agora (menor que o aceito durante a rampa) → activeSetpoint
        self.exaustao_cmd = 0.0         # 0–1, comandada pela plataforma
        self.silica_modo, self.silica_manual = "auto", False
        self.silica_ligada = False
        self.ur_cfs_filtrada: float | None = None   # média móvel exponencial de ~30 s da UR do CFS
        self.travas: set[str] = set()   # intertravamentos que só saem com rearme manual
        self.emergencia = False         # relé A7 aberto (impressora sem energia)
        self.overtemp = False
        self.sensor_invalido_s = 0.0
        self.rw_alto_s, self.rw_T0, self.rw_esperado = 0.0, None, 0.0
        self.hist_T: deque = deque()    # (tempo, T, ptc ligado?) dos últimos 60 s
        self.rampa_T0: float | None = None
        self.rampa_t = 0.0
        self.interlock = "none"
        self.h = 0.0                    # fração de potência pedida (0–1)
        self.ssr = False
        self.janela = 0.0               # posição na janela de 10 s do SSR
        self.exaustao = self.circulacao = 0.0
        self.damper = False
        self.t = 0.0                    # relógio do nó (s simulados)
        self.armado = False             # o watchdog de comunicação só vale depois do primeiro comando
        self.ultimo_msg_real = 0.0
        self.botao_emergencia = False   # C6 (estado físico do botão)
        self.T_cam: float | None = None
        self.T_filtrada: float | None = None   # média de ~20 s: tendências (runaway) não podem ver o ruído
        self.leituras: dict = {}

    # ---- medidas ----
    def _valida(self, v):
        return v is not None and self.FAIXA[0] <= v <= self.FAIXA[1]

    def ler(self, sens: dict[str, Sensor], fis, dt: float, rpm_exaust: float, rpm_circ: float) -> None:
        L = {
            "S1.t": sens["S1.t"].ler(fis.T, dt), "S1.h": sens["S1.h"].ler(fis.ur_camara, dt),
            "S2.t": sens["S2.t"].ler(fis.T, dt), "S2.h": sens["S2.h"].ler(fis.ur_camara, dt),
            "S3.t": sens["S3.t"].ler(fis.t_cfs, dt), "S3.h": sens["S3.h"].ler(fis.ur_cfs, dt),
            "S4.t": sens["S4.t"].ler(fis.t_saida, dt), "S5.t": sens["S5.t"].ler(fis.t_eletr, dt),
            "S7.g": sens["S7.g"].ler(fis.fumaca, dt),
            "porta_camara": fis.porta_camara, "porta_cfs": fis.porta_cfs,
            "rpm_exaust": rpm_exaust, "rpm_circ": rpm_circ,
        }
        self.leituras = L
        validas = [v for v in (L["S1.t"], L["S2.t"]) if self._valida(v)]
        self.T_cam = max(validas) if validas else None          # conservador: o maior valor válido
        self.sensor_invalido_s = 0.0 if validas else self.sensor_invalido_s + dt
        if self.T_cam is not None:
            f = self.T_filtrada
            self.T_filtrada = self.T_cam if f is None else f + (self.T_cam - f) * min(1.0, dt / 20.0)

    # ---- intertravamentos ----
    def condicoes(self, agora_real: float, ignorar_comms: bool = False) -> set[str]:
        L, ativas = self.leituras, set(self.travas)
        if self.botao_emergencia:
            ativas.add("estop")
        if L.get("S7.g") is not None and L["S7.g"] > self.FUMACA:
            ativas.add("smoke")
        if self.overtemp:
            ativas.add("overtemp")
        if self.sensor_invalido_s > self.SENS_TIMEOUT:
            ativas.add("sensor")
        if self.circulacao > self.PWM_MIN and L.get("rpm_circ", 0) < self.RPM_MIN:
            ativas.add("fan")
        if L.get("porta_camara"):
            ativas.add("door")
        # só com um alvo ativo: com o aquecedor desligado não há o que proteger (e o painel não mostra alarme falso)
        if (not ignorar_comms and self.armado and self.alvo > 0
                and agora_real - self.ultimo_msg_real > self.watchdog_s):
            ativas.add("comms")
        return ativas

    def _avaliar_temperaturas(self) -> None:
        L, T = self.leituras, self.T_cam
        saida, eletr = L.get("S4.t"), L.get("S5.t")
        acima = ((T is not None and T > self.T_CRIT) or (saida is not None and saida > self.SAIDA_CRIT)
                 or (eletr is not None and eletr > self.ELETR_CRIT))
        abaixo = ((T is None or T < self.T_CRIT - self.HIST) and (saida is None or saida < self.SAIDA_CRIT - self.HIST)
                  and (eletr is None or eletr < self.ELETR_CRIT - self.HIST))
        if acima:
            self.overtemp = True
        elif abaixo:
            self.overtemp = False
        if T is not None and T > self.T_EMERG:          # > 65 °C: EMERGÊNCIA (só sai com rearme)
            self.travas.add("overtemp")
            self.emergencia = True

    def _avaliar_runaway(self, dt: float) -> None:
        # Tendência com a temperatura FILTRADA: com a leitura crua, o ruído do maior entre S1 e S2 somado ao calor
        # da mesa já passava de 1,5 °C em 180 s e disparava um falso "SSR em curto" no começo da impressão.
        T = self.T_filtrada
        if T is None:
            return
        # aquecimento ineficaz (PTC queimado, porta mal vedada): com o PTC > 80 % por 300 s, a câmara subiu menos
        # de 30 % do que o balanço de energia do próprio nó previa. Comparar com um valor fixo ("1 °C em 120 s")
        # disparava à toa perto do alvo, onde as perdas comem quase toda a potência.
        # Só longe do alvo (> 3 °C): perto do regime o nó não mede a sala e não consegue prever a subida
        # (sala a 18 °C e alvo 50 °C: o PTC passa de 90 % em regime, com a câmara parada).
        longe = self.alvo_atual - T > self.RW["distancia_min_alvo_c"]
        if self.h * 100 > self.RW["potencia_min_pct"] and longe:
            if self.rw_T0 is None:
                self.rw_T0, self.rw_esperado = T, 0.0
            self.rw_alto_s += dt
            self.rw_esperado += (self.h * PTC_W - UA * (T - self.t_sala_ref)) / CAP * dt
            if self.rw_alto_s >= self.RW["janela_s"]:
                if (self.rw_esperado > self.RW["esperado_min_c"]
                        and T - self.rw_T0 < self.RW["fracao_min_esperado"] * self.rw_esperado):
                    self.travas.add("runaway")
                self.rw_alto_s, self.rw_T0, self.rw_esperado = 0.0, T, 0.0
        else:
            self.rw_alto_s, self.rw_T0, self.rw_esperado = 0.0, None, 0.0
        # SSR em curto: sobe > ssr_curto_subida_c (1,5 °C) em ssr_curto_janela_s (180 s) com o PTC desligado o tempo todo
        self.hist_T.append((self.t, T, self.ssr))
        while self.hist_T and self.t - self.hist_T[0][0] > self.RW["ssr_curto_janela_s"]:
            self.hist_T.popleft()
        if (self.t - self.hist_T[0][0] >= self.RW["ssr_curto_janela_s"] - 1
                and not any(s for _, _, s in self.hist_T)
                and T - self.hist_T[0][1] > self.RW["ssr_curto_subida_c"]):
            self.travas.add("runaway")
            self.emergencia = True              # F8: o PTC escapou do controle → EMERGÊNCIA e relé A7

    # ---- o ciclo de 1 s ----
    def ciclo(self, dt: float, agora_real: float) -> None:
        self.t += dt
        L = self.leituras
        self._avaliar_temperaturas()
        self._avaliar_runaway(dt)
        if (L.get("S7.g") or 0) > self.FUMACA:
            self.travas.add("smoke")
            self.emergencia = True
        if self.botao_emergencia:
            self.travas.add("estop")
            self.emergencia = True

        ativas = self.condicoes(agora_real)
        anterior = self.interlock
        self.interlock = next((p for p in PRIORIDADE if p in ativas), "none")

        # porta fechou depois de um corte: o aquecimento volta em rampa de 1 °C/min a partir da temperatura atual
        # (só com aquecimento pedido: uma rampa criada com o aquecedor desligado ficaria guardada e atrasaria a próxima
        # tarefa inteira, achado do gêmeo na E10)
        if anterior == "door" and self.interlock == "none" and self.T_cam is not None and self.alvo > 0:
            self.rampa_T0, self.rampa_t = self.T_cam, 0.0

        # potência: P·(alvo − T) + antecipação UA·(alvo − T_sala_ref)/P_PTC (decisão 0006). O nó não sabe a
        # temperatura da mesa nem a da sala: usa T_sala_ref, e o erro que sobra fica com o ganho P.
        alvo = self.alvo_efetivo(dt)
        self.alvo_atual = round(alvo, 2) if alvo > 0 else 0.0
        if self.interlock != "none" or alvo <= 0 or self.T_cam is None:
            self.h = 0.0
        else:
            ff = max(0.0, UA * (alvo - self.t_sala_ref) / PTC_W)
            self.h = min(1.0, max(0.0, 0.25 * (alvo - self.T_cam) + ff))
        # SSR por ciclos numa janela de 10 s
        self.janela = (self.janela + dt) % 10.0
        self.ssr = self.janela < self.h * 10.0

        # ventiladores e damper
        aquecendo = self.alvo > 0 or (self.T_cam or 0) > self.t_sala_ref + 10
        self.circulacao = 0.6 if aquecendo else 0.0
        self.exaustao = 1.0 if (self.overtemp or "overtemp" in self.travas) else self.exaustao_cmd
        self.damper = self.exaustao > 0
        # sílica (A9): histerese local 20 / 17 %UR sobre a UR FILTRADA (média de ~30 s), ou o que a plataforma
        # mandar. Sem o filtro, o ruído do sensor (σ = 1 %UR) atravessa a histerese e o ventilador liga e desliga
        # a cada poucos segundos.
        bruta = L.get("S3.h")
        if bruta is not None:
            f = self.ur_cfs_filtrada
            self.ur_cfs_filtrada = bruta if f is None else f + (bruta - f) * min(1.0, dt / 30.0)
        ur = self.ur_cfs_filtrada
        if self.silica_modo == "manual":
            self.silica_ligada = self.silica_manual
        elif ur is not None:
            if ur > self.A9_LIGA:
                self.silica_ligada = True
            elif ur < self.A9_DESLIGA:
                self.silica_ligada = False

    def alvo_efetivo(self, dt: float) -> float:
        if self.alvo <= 0:
            self.rampa_T0 = None
        if self.rampa_T0 is None:
            return self.alvo
        self.rampa_t += dt
        a = self.rampa_T0 + self.rampa_t / 60.0
        if a >= self.alvo:
            self.rampa_T0 = None
            return self.alvo
        return a

    # ---- comandos ----
    def comando(self, nome: str, valor, agora_real: float) -> str:
        """Valida e guarda; quem age é o próximo ciclo. Devolve o texto que vai para <comando>_info."""
        self.ultimo_msg_real, self.armado = agora_real, True     # qualquer comando prova que a plataforma está viva
        if nome == "setpoint":
            try:
                v = float(valor)
            except (TypeError, ValueError):
                return "RECUSADO - valor invalido"
            if v == 0:
                self.alvo = 0.0
                self.rampa_T0 = None
                return "OK - desligado"
            if not 25 <= v <= 52:
                return "RECUSADO - fora da faixa 25-52"
            ativas = self.condicoes(agora_real, ignorar_comms=True)
            motivo = next((p for p in PRIORIDADE if p in ativas), None)
            if motivo:
                return f"RECUSADO - interlock {motivo}"
            self.alvo = v
            return f"OK - alvo {v:g}"
        if nome == "setSpeed":
            try:
                v = float(valor)
            except (TypeError, ValueError):
                return "RECUSADO - valor invalido"
            if not 0 <= v <= 100:
                return "RECUSADO - fora da faixa 0-100"
            self.exaustao_cmd = v / 100
            return f"OK - exaustao {v:g}"
        if nome in ("on", "off"):
            self.silica_modo, self.silica_manual = "manual", nome == "on"
            return f"OK - silica {nome} manual"   # sem parênteses: o Orion os proíbe em valores
        if nome == "auto":
            self.silica_modo = "auto"
            return "OK - silica auto"
        return f"RECUSADO - comando desconhecido {nome}"

    def rearmar(self) -> str:
        """Rearme manual (encoder C3, na página). Só limpa o que já não está acontecendo."""
        L = self.leituras
        if self.botao_emergencia:
            return "botão de emergência ainda acionado"
        if (L.get("S7.g") or 0) > self.FUMACA:
            return "ainda há fumaça"
        if self.T_cam is not None and self.T_cam > self.T_CRIT:
            return "câmara ainda acima do limite crítico"
        self.travas.clear()
        self.emergencia = False
        self.rw_alto_s, self.rw_T0, self.rw_esperado = 0.0, None, 0.0
        self.hist_T.clear()
        return "rearmado"
