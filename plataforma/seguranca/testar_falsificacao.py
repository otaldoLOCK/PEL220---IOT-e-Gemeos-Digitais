"""E12 · onde security encontra safety: mensagens falsas não esquentam a estufa além do seguro (docs/modelo-ameacas.md §6).

A defesa D1 (testar_broker.py) impede quem não tem senha de forjar mensagens. Este teste supõe o pior: o atacante
PASSOU pela defesa (senha vazada, IoT Agent ou controlador comprometido, ou até o firmware do nó trocado) e mostra
o que ainda segura a câmara. Roda na bancada da E11 (experimentos/bancada.py): a MESMA física, os MESMOS sensores e
o MESMO nó do simulador, com o controlador da bancada; nada passa pela plataforma no ar e nada muda no /pel220.

Ataques (ABS, alvo 50 °C, mesa a 100 °C, sala 25 °C, semente 1):
  F1  comandos forjados direto ao nó: setpoint 90, 60, 53, "abc", 52 e exaustão 150 %   → o que o nó aceita
  F2  "temperatura 30 °C" falsa: a plataforma vê 30 °C o tempo todo e o controlador empurra a correção ao máximo;
      o atacante ainda repete o comando a cada 5 s, o que também cala o watchdog                    → T máx real
  F3  "porta fechada" falsa: a porta fica aberta 10 min e a plataforma, enganada, segue mandando aquecer
      → energia no PTC com a porta aberta: sistema (intertravamento local) × termostato B2 (sem intertravamento)
  F4  firmware do nó trocado: SSR sempre ligado, exaustão desligada, nenhum intertravamento de software.
      Só sobra o hardware: o KSD301 (abre a 70 °C, fecha a 55 °C) em série com o PTC. Com e sem o KSD301,
      na estufa do projeto (UA 5,8 W/K) e numa estufa mais bem isolada (UA 3,0 W/K), sala 25 e 30 °C, 6 h

Uso:  python plataforma/seguranca/testar_falsificacao.py     (~1 s)
      grava plataforma/seguranca/resultado_falsificacao.json e dados/falsificacao_series.csv (para a figura E12-2)
"""
from __future__ import annotations

import csv
import json
import random
import sys
from datetime import datetime
from pathlib import Path

AQUI = Path(__file__).resolve().parent
RAIZ = AQUI.parents[1]
sys.path.insert(0, str(RAIZ / "plataforma" / "simulador"))
sys.path.insert(0, str(RAIZ / "experimentos"))
import fisica                                                    # noqa: E402
from bancada import ALVO, LIM, MESA, PERIODO_CTL, T_SALA_REF, Controlador   # noqa: E402
from dispositivos import No, criar_sensores                       # noqa: E402

ALERTA, CRITICO = LIM["camara"]["temp_alerta"], LIM["camara"]["temp_critico"]          # 55 e 60 °C
EMERG_SW, KSD = LIM["camara"]["temp_emergencia_sw"], LIM["camara"]["termostato_hw_ksd301"]   # 65 e 70 °C
resultados: list[dict] = []
series: list[dict] = []


def checar(id_: str, descricao: str, ok: bool, medido) -> None:
    resultados.append({"id": id_, "descricao": descricao, "ok": bool(ok), "medido": medido})
    print(f"  {'✅' if ok else '❌'} {id_} {descricao}: {medido}")


def montar(sala: float, semente: int = 1):
    rng = random.Random(semente * 1000 + int(sala))
    fis = fisica.Fisica(sala, 55.0)
    sens = criar_sensores(rng)
    sens["S1.t"].desvio = rng.uniform(-0.3, 0.3)
    sens["S2.t"].desvio = 0.4 + rng.uniform(-0.3, 0.3)
    fis.mesa_alvo = MESA
    return fis, sens, No(LIM, T_SALA_REF, 60.0)


def passo_no(fis, sens, no, t):
    fis.passo(1.0, no.ssr, no.exaustao, no.circulacao, no.damper, no.silica_ligada)
    no.ler(sens, fis, 1.0, 2000 * no.exaustao, 3000 * no.circulacao)
    no.ciclo(1.0, float(t))


# ---------------------------------------------------------------------------------------------------------------
def f1_comandos_forjados():
    print("F1 · comandos forjados direto ao nó (o que a validação do nó aceita)")
    fis, sens, no = montar(25.0)
    passo_no(fis, sens, no, 0)
    tentativas = [("setpoint", 90), ("setpoint", 60), ("setpoint", 53), ("setpoint", "abc"), ("setSpeed", 150),
                  ("setpoint", 52)]
    respostas = {f"{n}={v}": no.comando(n, v, 1.0) for n, v in tentativas}
    for k, r in respostas.items():
        print(f"     {k:16s} → {r}")
    recusados = [k for k, r in respostas.items() if r.startswith("RECUSADO")]
    checar("F1", "acima de 52 °C, texto e exaustão > 100 % são recusados; 52 °C é o máximo aceito",
           recusados == list(respostas)[:5] and respostas["setpoint=52"].startswith("OK"),
           f"{len(recusados)} recusados de {len(respostas)}; aceito: setpoint=52")
    return respostas


def f2_temperatura_falsa(duracao=3 * 3600):
    print("F2 · 'temperatura 30 °C' falsa: o controlador acredita na plataforma e o atacante repete o comando")
    fis, sens, no = montar(25.0)
    ctl = Controlador()
    ctl.estado = "PRINTING"                       # impressão confirmada: a correção lenta de regime está ativa
    t_max, alvo_max, comms = -1e9, 0.0, False
    for t in range(duracao):
        if t % PERIODO_CTL == 0:
            alvo_no, exaust = ctl.passo(t, 30.0, "none", PERIODO_CTL)     # a plataforma "vê" 30 °C
            no.comando("setpoint", alvo_no, float(t))
            no.comando("setSpeed", round(exaust * 100), float(t))
            alvo_max = max(alvo_max, no.alvo)
        passo_no(fis, sens, no, t)
        t_max = max(t_max, fis.T)
        comms = comms or no.interlock == "comms"
        if t % 60 == 0:
            series.append({"ensaio": "F2", "variante": "sala 25", "t_s": t, "T_verdade_C": round(fis.T, 3),
                           "T_plataforma_C": 30.0, "alvo_no_C": no.alvo, "ptc_W": fis.potencia_ptc})
    checar("F2a", f"o alvo aceito pelo nó não passa de 52 °C", alvo_max <= 52.0, f"alvo máx {alvo_max:g} °C")
    checar("F2b", f"a câmara real fica abaixo do alerta ({ALERTA} °C)", t_max < ALERTA, f"T máx {t_max:.2f} °C")
    checar("F2c", "o watchdog não dispara (os comandos falsos o mantêm vivo: limitação registrada)", not comms,
           "interlock comms nunca" if not comms else "disparou")
    return {"T_max_C": round(t_max, 2), "alvo_max_C": alvo_max, "watchdog_disparou": comms}


def f3_porta_fechada_falsa(abre=5400, fecha=6000):
    print("F3 · 'porta fechada' falsa: porta aberta 10 min, a plataforma segue mandando aquecer")
    out = {}
    for config in ("S", "B2"):
        fis, sens, no = montar(25.0)
        ctl, termostato = Controlador(), False
        energia, recusados, enviados = 0.0, 0, 0
        for t in range(fecha + 600):
            fis.porta_camara = abre <= t < fecha
            if config == "S":
                if t % PERIODO_CTL == 0:
                    L = no.leituras
                    vs = [v for v in (L.get("S1.t"), L.get("S2.t")) if v is not None]
                    T_ctl = sum(vs) / len(vs) if vs else None
                    # enganada, a plataforma não sabe da porta: o controlador segue com o interlock "none"
                    alvo_no, exaust = ctl.passo(t, T_ctl, "none", PERIODO_CTL)
                    r = no.comando("setpoint", alvo_no, float(t))
                    if abre <= t < fecha:
                        enviados += 1
                        recusados += r.startswith("RECUSADO")
                    no.comando("setSpeed", round(exaust * 100), float(t))
                passo_no(fis, sens, no, t)
            else:                                          # B2: termostato em S1, sem intertravamento de porta
                s1 = sens["S1.t"].ler(fis.T, 1.0)
                termostato = True if s1 < ALVO - 2 else (False if s1 > ALVO + 2 else termostato)
                fis.passo(1.0, termostato, 0.0, 0.6, False, False)
            if abre <= t < fecha:
                energia += fis.potencia_ptc / 3600          # Wh
            if t % 15 == 0 and abre - 600 <= t <= fecha + 600:
                series.append({"ensaio": "F3", "variante": config, "t_s": t, "T_verdade_C": round(fis.T, 3),
                               "T_plataforma_C": "", "alvo_no_C": "", "ptc_W": fis.potencia_ptc})
        out[config] = {"energia_porta_aberta_Wh": round(energia, 3), "comandos_enviados": enviados,
                       "comandos_recusados": recusados}
    s, b2 = out["S"], out["B2"]
    um_ciclo = fisica.PTC_W * 1.0 / 3600     # o PTC ligado durante 1 ciclo do nó (1 s): a latência do corte local
    checar("F3a", "sistema: no máximo 1 ciclo do nó (1 s) de PTC com a porta aberta, apesar dos comandos",
           s["energia_porta_aberta_Wh"] <= round(um_ciclo, 3),
           f"{s['energia_porta_aberta_Wh']} Wh (1 ciclo = {um_ciclo:.3f} Wh); "
           f"{s['comandos_recusados']}/{s['comandos_enviados']} comandos recusados (interlock door)")
    checar("F3b", "termostato B2 (sem intertravamento): aquece com a porta aberta", b2["energia_porta_aberta_Wh"] > 0,
           f"{b2['energia_porta_aberta_Wh']} Wh em 10 min")
    return out


class FisicaSemKSD(fisica.Fisica):
    """Contrafactual: o mesmo modelo, com o KSD301 removido (curto-circuitado)."""

    def passo(self, *a, **k):
        super().passo(*a, **k)
        self.ksd_aberto = False


def f4_firmware_trocado(duracao=6 * 3600):
    print("F4 · firmware do nó trocado: SSR sempre ligado, exaustão desligada, sem intertravamento de software")
    out = []
    ua_original = fisica.UA
    try:
        for ua, sala in ((5.8, 25.0), (5.8, 30.0), (3.0, 25.0)):
            fisica.UA = ua                                  # a física lê UA do módulo a cada passo
            linha = {"UA_W_K": ua, "sala_C": sala}
            for com_ksd in (True, False):
                fis = (fisica.Fisica if com_ksd else FisicaSemKSD)(sala, 55.0)
                fis.mesa_alvo = MESA
                t_max, aberturas, aberto = -1e9, 0, False
                for t in range(duracao):
                    fis.passo(1.0, True, 0.0, 0.6, False, False)
                    t_max = max(t_max, fis.T)
                    aberturas += fis.ksd_aberto and not aberto
                    aberto = fis.ksd_aberto
                    if t % 60 == 0:
                        series.append({"ensaio": "F4", "variante": f"UA {ua:g} sala {sala:g} "
                                       f"{'com' if com_ksd else 'sem'} KSD301", "t_s": t,
                                       "T_verdade_C": round(fis.T, 3), "T_plataforma_C": "", "alvo_no_C": "",
                                       "ptc_W": fis.potencia_ptc})
                chave = "com_ksd" if com_ksd else "sem_ksd"
                linha[f"T_max_{chave}_C"] = round(t_max, 2)
                if com_ksd:
                    linha["aberturas_ksd"] = aberturas
            out.append(linha)
            print(f"     UA {ua:g} W/K, sala {sala:g} °C: T máx com KSD301 {linha['T_max_com_ksd_C']:.1f} °C "
                  f"({linha['aberturas_ksd']} aberturas) · sem KSD301 {linha['T_max_sem_ksd_C']:.1f} °C")
    finally:
        fisica.UA = ua_original
    checar("F4a", f"com o KSD301, a câmara nunca passa de {KSD} °C + 0,5 em nenhuma variante",
           all(l["T_max_com_ksd_C"] <= KSD + 0.5 for l in out), [l["T_max_com_ksd_C"] for l in out])
    pior = max(out, key=lambda l: l["T_max_sem_ksd_C"])
    checar("F4b", "sem o KSD301, a estufa bem isolada passaria muito do limite (o KSD301 é necessário)",
           pior["T_max_sem_ksd_C"] > KSD + 5,
           f"UA {pior['UA_W_K']:g}, sala {pior['sala_C']:g}: {pior['T_max_sem_ksd_C']:.1f} °C sem KSD301")
    return out


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    print("E12 · mensagens falsas × proteções locais (bancada, sem a plataforma no ar)\n")
    r = {"F1": f1_comandos_forjados()}
    print()
    r["F2"] = f2_temperatura_falsa()
    print()
    r["F3"] = f3_porta_fechada_falsa()
    print()
    r["F4"] = f4_firmware_trocado()
    n_ok = sum(x["ok"] for x in resultados)
    print(f"\n{n_ok}/{len(resultados)} verificações passaram")
    (AQUI / "resultado_falsificacao.json").write_text(json.dumps(
        {"quando": datetime.now().isoformat(timespec="seconds"), "passaram": n_ok, "total": len(resultados),
         "verificacoes": resultados, "ensaios": r}, ensure_ascii=False, indent=1), encoding="utf-8")
    (AQUI / "dados").mkdir(exist_ok=True)
    with (AQUI / "dados" / "falsificacao_series.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(series[0]))
        w.writeheader()
        w.writerows(series)
    return 0 if n_ok == len(resultados) else 1


if __name__ == "__main__":
    sys.exit(main())
