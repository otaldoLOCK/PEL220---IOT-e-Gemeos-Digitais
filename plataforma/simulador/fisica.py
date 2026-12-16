"""A verdade física da estufa: o que de fato acontece com o ar, a mesa, o PTC e o CFS.

Nenhum sensor lê isto diretamente: os sensores (dispositivos.py) somam ruído e falhas. É a "verdade do modelo" que o
gêmeo (E10) tenta acompanhar a partir do que a plataforma sabe.

Modelo térmico de 1ª ordem, nó único (decisão 0005, docs/01-estrutura.md):
    C · dT/dt = P_ptc + k·(T_mesa − T) − UA_ef·(T − T_sala)
    UA_ef = UA + 15·exaustão + 3·(damper aberto) + 20·(porta aberta)      [W/K]
Umidade da câmara: a mesma umidade absoluta da sala (Magnus): UR cai quando o ar esquenta.
Umidade do CFS: entrada lenta pelas frestas (rápida com a porta aberta) contra a absorção da sílica.
"""
from __future__ import annotations

import math

UA, CAP, PTC_W, K_MESA = 5.8, 12000.0, 200.0, 1.1     # W/K, J/K, W, W/K
EXAUST_WK, DAMPER_WK, PORTA_WK = 15.0, 3.0, 20.0         # perdas extras, W/K


def psat(t: float) -> float:
    """Pressão de vapor de saturação (hPa), fórmula de Magnus."""
    return 6.112 * math.exp(17.62 * t / (243.12 + t))


class Fisica:
    def __init__(self, t_sala: float = 25.0, ur_sala: float = 55.0):
        self.t_sala, self.ur_sala = t_sala, ur_sala
        self.T = t_sala                 # ar da câmara
        self.t_saida = t_sala           # saída de ar do PTC
        self.t_eletr = t_sala + 3       # eletrônica da impressora
        self.t_mesa = t_sala            # mesa da impressora
        self.mesa_alvo: float | None = None   # None = impressora parada
        self.ur_cfs, self.sat = 32.0, 1.0     # UR do CFS (%), capacidade da sílica (0–1)
        self.porta_camara = self.porta_cfs = False
        self.fumaca_extra = 0.0               # fumaça injetada (% do ADC)
        # defeitos físicos
        self.ssr_curto = False          # SSR conduz sempre: aquece sem comando (F8)
        self.ptc_queimado = False       # PTC não aquece (F7)
        self.ksd_aberto = False         # termostato KSD301 (P1): abre a 70 °C, fecha a 55 °C
        self.potencia_ptc = 0.0         # W entregues neste passo (para a página e o gêmeo)

    @property
    def ur_camara(self) -> float:
        return min(100.0, self.ur_sala * psat(self.t_sala) / psat(self.T))

    @property
    def t_cfs(self) -> float:
        return self.t_sala + 0.15 * (self.T - self.t_sala)

    @property
    def fumaca(self) -> float:
        """Nível do MQ-2 (% do ADC): linha de base que sobe um pouco com o calor, mais a fumaça injetada."""
        return min(100.0, 5.0 + 0.1 * max(0.0, self.T - 25) + self.fumaca_extra)

    def passo(self, dt: float, ssr: bool, exaustao: float, circulacao: float, damper_aberto: bool,
              silica_ligada: bool) -> None:
        """Avança dt segundos. ssr = o nó mandou o SSR conduzir; exaustão e circulação em 0–1 (já com defeitos)."""
        conduz = (ssr or self.ssr_curto) and not self.ptc_queimado and not self.ksd_aberto
        p = PTC_W if conduz else 0.0
        self.potencia_ptc = p

        alvo_mesa = self.mesa_alvo if self.mesa_alvo is not None else self.t_sala
        self.t_mesa += (alvo_mesa - self.t_mesa) * dt / 120.0          # a mesa chega ao alvo em poucos minutos
        q_mesa = K_MESA * (self.t_mesa - self.T)
        ua = UA + EXAUST_WK * exaustao + (DAMPER_WK if damper_aberto else 0) + (PORTA_WK if self.porta_camara else 0)
        self.T += (p + q_mesa - ua * (self.T - self.t_sala)) / CAP * dt

        # P1: KSD301 em série com o PTC, sem software
        if self.T >= 70:
            self.ksd_aberto = True
        elif self.T <= 55:
            self.ksd_aberto = False

        # saída do PTC: sem circulação o calor não sai e a saída esquenta muito mais (F11)
        ganho = 35.0 if circulacao > 0.3 else 70.0
        alvo_saida = self.T + (ganho if p > 0 else 0)
        self.t_saida += (alvo_saida - self.t_saida) * min(1.0, dt / 30.0)

        imprimindo = self.mesa_alvo is not None
        alvo_eletr = self.t_sala + 0.3 * (self.T - self.t_sala) + (8 if imprimindo else 3)
        self.t_eletr += (alvo_eletr - self.t_eletr) * min(1.0, dt / 300.0)

        # CFS: entrada de umidade × sílica (passiva + forçada pelo ventilador A9), como no wireframe
        k_in = 1 / 120 if self.porta_cfs else 1 / 10800
        k_abs = self.sat / 7200 + (self.sat / 900 if silica_ligada else 0)
        absorvido = k_abs * max(0.0, self.ur_cfs - 10)
        self.ur_cfs += (k_in * (self.ur_sala - self.ur_cfs) - absorvido) * dt
        self.ur_cfs = max(0.0, min(100.0, self.ur_cfs))
        self.sat = max(0.02, self.sat - absorvido * dt / 20000)

    def verdade(self) -> dict:
        return {"T_camara": round(self.T, 3), "T_saida_ptc": round(self.t_saida, 2), "T_eletronica": round(self.t_eletr, 2),
                "T_mesa": round(self.t_mesa, 1), "T_sala": self.t_sala, "UR_camara": round(self.ur_camara, 2),
                "T_cfs": round(self.t_cfs, 2), "UR_cfs": round(self.ur_cfs, 2), "silica_capacidade": round(self.sat, 3),
                "fumaca": round(self.fumaca, 1), "potencia_ptc_w": self.potencia_ptc, "ksd301_aberto": self.ksd_aberto,
                "porta_camara": self.porta_camara, "porta_cfs": self.porta_cfs,
                "imprimindo": self.mesa_alvo is not None, "mesa_alvo": self.mesa_alvo}
