"""Gera o painel do Grafana da estufa (E9): grafana/paineis/estufa.json.

O painel responde às três perguntas do RF-07 (docs/painel.md):
  1. A câmara está no alvo agora?
  2. Quanto tempo levou para estabilizar (e a impressão ficou dentro da faixa)?
  3. A sílica da CFS está saturando?

Por que gerar, e não editar na tela: as consultas SQL ficam legíveis aqui, comentadas, e o JSON (que o Grafana
provisiona) sai sempre igual. Para mudar o painel: edite este arquivo e rode
    python plataforma/grafana/gerar_painel.py
O Grafana relê a pasta paineis/ a cada 10 s.

O histórico é o do Cygnus (E8): uma tabela por entidade, uma linha por atributo, tudo em texto. Daí os CAST.
O tempo de cada linha é o recvTimeTs (ms desde 1970, em texto). Só biblioteca padrão.
"""
from __future__ import annotations

import json
from pathlib import Path

SAIDA = Path(__file__).resolve().parent / "paineis" / "estufa.json"
DS = {"type": "mysql", "uid": "mysql-estufa"}
SERVICEPATH = "pel220"


def tab(tipo, n=1):
    """Nome da tabela do Cygnus: <servicepath>_<entityId>_<entityType>, com ':' trocado por '_'."""
    return f"`{SERVICEPATH}_urn_ngsi-ld_{tipo}_{n:03d}_{tipo}`"


TS = "CAST(recvTimeTs AS UNSIGNED)"                       # ms, número
TEMPO = f"{TS} / 1000 AS time"                            # o Grafana aceita época em segundos
JANELA = f"{TS} BETWEEN $__unixEpochFrom() * 1000 AND $__unixEpochTo() * 1000"
NUM = "CAST(attrValue AS DECIMAL(8,2))"

CAMARA1, CAMARA2, CFS = tab("ChamberSensor", 1), tab("ChamberSensor", 2), tab("FilamentBoxSensor")
AQUEC, EXAUST, SILICA, DAMPER = tab("Heater"), tab("Fan", 1), tab("Fan", 3), tab("Damper")
PORTA_CAM, PORTA_CFS, ESTUFA = tab("DoorSensor", 1), tab("DoorSensor", 2), tab("Enclosure")
GEMEO = tab("EnclosureTwin")                              # E10: só o gêmeo escreve nela


def ultimo(tabela, attr, expr=NUM):
    return f"(SELECT {expr} FROM {tabela} WHERE attrName = '{attr}' ORDER BY {TS} DESC LIMIT 1)"


def serie(tabela, attr, nome, expr=NUM, nulo_se_zero=False):
    v = f"NULLIF({expr}, 0)" if nulo_se_zero else expr
    return f"SELECT {TEMPO}, '{nome}' AS metric, {v} AS value FROM {tabela} WHERE attrName = '{attr}' AND {JANELA}"


def estados(tabela, attr, nome):
    return (f"SELECT {TEMPO}, attrValue AS `{nome}` FROM {tabela} "
            f"WHERE attrName = '{attr}' AND {JANELA} ORDER BY {TS}")


# A tabela da estufa (Enclosure) recebe todos os atributos da tarefa num só PATCH do controlador, a cada 5 s:
# as linhas da mesma atualização têm o mesmo recvTimeTs. Isso permite "girar" a tabela (uma coluna por atributo).
ESTUFA_LARGA = f"""(SELECT {TS} AS ts,
         MAX(CASE WHEN attrName = 'mode' THEN attrValue END) AS modo,
         MAX(CASE WHEN attrName = 'chamberTemperature' THEN {NUM} END) AS camara,
         MAX(CASE WHEN attrName = 'targetTemperature' THEN {NUM} END) AS alvo
       FROM {ESTUFA} GROUP BY recvTimeTs)"""

# Transições de modo (sem repetições, com o modo anterior) e o começo do último aquecimento na janela: um HEATING
# que não veio de DOOR_OPEN nem de uma falha (esses retomam um aquecimento que já estava contando).
TRANSICOES = f"""(SELECT ts, modo, anterior FROM (
         SELECT ts, modo, LAG(modo) OVER (ORDER BY ts) AS anterior FROM {ESTUFA_LARGA} e0) t0
       WHERE anterior IS NULL OR modo <> anterior)"""
INICIO_AQUEC = f"""(SELECT MAX(ts) FROM {TRANSICOES} t1
       WHERE modo = 'HEATING' AND (anterior IS NULL OR anterior IN ('IDLE', 'COOLING'))
         AND ts BETWEEN $__unixEpochFrom() * 1000 AND $__unixEpochTo() * 1000)"""

# --------------------------------------------------------------------------------------------------------------
# Consultas, uma por painel. Cada uma tem a pergunta que responde.
# --------------------------------------------------------------------------------------------------------------
Q = {
    # 1 · agora
    "camara_agora": f"SELECT ({ultimo(CAMARA1, 'temperature')} + {ultimo(CAMARA2, 'temperature')}) / 2 AS `Câmara`",
    "alvo_agora": f"SELECT {ultimo(ESTUFA, 'targetTemperature')} AS `Alvo`",
    "desvio_agora": f"""SELECT CASE WHEN alvo > 0 THEN camara - alvo END AS `Desvio`
FROM (SELECT ({ultimo(CAMARA1, 'temperature')} + {ultimo(CAMARA2, 'temperature')}) / 2 AS camara,
             {ultimo(ESTUFA, 'targetTemperature')} AS alvo) x""",
    "modo_agora": f"SELECT {ultimo(ESTUFA, 'mode', 'attrValue')} AS `Modo`",
    "interlock_agora": f"SELECT {ultimo(AQUEC, 'interlock', 'attrValue')} AS `Intertravamento`",
    # idade do dado: quanto tempo desde a última linha de cada entidade (o nó parado ou o Cygnus parado aparecem aqui).
    # Uma coluna por entidade: é o formato em que o bar gauge mostra o nome de cada barra.
    "idade": "SELECT\n" + ",\n".join(
        f"  (SELECT (UNIX_TIMESTAMP(NOW(3)) * 1000 - MAX({TS})) / 1000 FROM {t}) AS `{nome}`"
        for nome, t in [("câmara S1", CAMARA1), ("câmara S2", CAMARA2), ("CFS", CFS), ("aquecedor", AQUEC),
                        ("exaustão", EXAUST), ("porta câmara", PORTA_CAM), ("porta CFS", PORTA_CFS),
                        ("estufa (controlador)", ESTUFA)]),
    # linha do tempo
    "temperaturas": "\nUNION ALL\n".join([
        serie(CAMARA1, "temperature", "câmara S1"), serie(CAMARA2, "temperature", "câmara S2"),
        serie(ESTUFA, "targetTemperature", "alvo do usuário", nulo_se_zero=True),
        serie(AQUEC, "activeSetpoint", "alvo enviado ao nó", nulo_se_zero=True),
    ]) + "\nORDER BY time",
    "atuadores": "\nUNION ALL\n".join([
        serie(AQUEC, "heaterPower", "aquecedor PTC"), serie(EXAUST, "speed", "exaustão"),
        serie(DAMPER, "position", "damper"),
    ]) + "\nORDER BY time",
    "est_modo": estados(ESTUFA, "mode", "modo da estufa"),
    "est_porta_cam": estados(PORTA_CAM, "doorState", "porta da câmara"),
    "est_interlock": estados(AQUEC, "interlock", "intertravamento"),
    "est_a9": estados(SILICA, "state", "ventilador da sílica (A9)"),
    "est_porta_cfs": estados(PORTA_CFS, "doorState", "porta da CFS"),
    # 2 · estabilização e qualidade (RNF-01, RNF-02, RNF-05)
    "ate_estavel": f"""SELECT (MIN(t.ts) - MAX(h.inicio)) / 60000 AS `até estável (min)`
FROM {TRANSICOES} t, (SELECT {INICIO_AQUEC} AS inicio) h
WHERE t.ts > h.inicio AND t.modo IN ('STABLE', 'PRINTING')""",
    "ate_faixa": f"""SELECT (MIN(e.ts) - MAX(h.inicio)) / 60000 AS `até alvo − 2 °C (min)`
FROM {ESTUFA_LARGA} e, (SELECT {INICIO_AQUEC} AS inicio) h
WHERE e.ts > h.inicio AND e.alvo > 0 AND e.camara >= e.alvo - 2""",
    # só a última tarefa (do último IDLE → HEATING da janela em diante): duas impressões não se misturam
    "na_faixa": f"""SELECT 100 * AVG(ABS(camara - alvo) <= 2) AS `dentro de ± 2 °C`
FROM {ESTUFA_LARGA} e, (SELECT {INICIO_AQUEC} AS inicio) h WHERE modo = 'PRINTING' AND e.ts >= h.inicio""",
    "oscilacao": f"""SELECT MAX(camara) - MIN(camara) AS `pico a pico`
FROM {ESTUFA_LARGA} e, (SELECT {INICIO_AQUEC} AS inicio) h WHERE modo = 'PRINTING' AND e.ts >= h.inicio""",
    # 3 · umidade e sílica (F17: A9 ligado 30 min e a UR da CFS não caiu 2 pontos → sílica saturada)
    "umidade": "\nUNION ALL\n".join([
        serie(CFS, "relativeHumidity", "UR da CFS"), serie(CAMARA1, "relativeHumidity", "UR da câmara"),
    ]) + "\nORDER BY time",
    "ur_cfs_agora": f"SELECT {ultimo(CFS, 'relativeHumidity')} AS `UR da CFS`",
    # 4 · o gêmeo (E10). A previsão é desenhada no instante PARA o qual foi feita (+10 min): se o modelo acerta,
    # a linha cai em cima da medida.
    "gemeo_serie": "\nUNION ALL\n".join([
        serie(CAMARA1, "temperature", "medida S1"),
        serie(GEMEO, "mirrorTemperature", "espelho do gêmeo"),
        f"SELECT {TS} / 1000 + 600 AS time, 'previsão feita 10 min antes' AS metric, {NUM} AS value "
        f"FROM {GEMEO} WHERE attrName = 'predictedTemperature' AND {TS} + 600000 BETWEEN "
        "$__unixEpochFrom() * 1000 AND $__unixEpochTo() * 1000",
    ]) + "\nORDER BY time",
    "gemeo_ate_alvo": f"SELECT NULLIF({ultimo(GEMEO, 'timeToTarget')}, -1) / 60 AS `até alvo − 2 °C`",
    "gemeo_rms": f"""SELECT SQRT(AVG(POW({NUM}, 2))) AS `RMS do espelho`
FROM {GEMEO}, (SELECT {INICIO_AQUEC} AS inicio) h
WHERE attrName = 'mirrorError' AND {TS} >= COALESCE(h.inicio, $__unixEpochFrom() * 1000)
  AND {TS} <= $__unixEpochTo() * 1000""",
    "gemeo_prev": f"""SELECT AVG(ABS({NUM})) AS `erro médio da previsão`
FROM {GEMEO} WHERE attrName = 'modelError' AND {JANELA}""",
    "gemeo_sala": f"SELECT {ultimo(GEMEO, 'ambientTemperature')} AS `sala estimada`",
    "gemeo_idade": f"SELECT {ultimo(GEMEO, 'syncAge')} AS `idade da medida no gêmeo`",
    "silica": f"""SELECT CASE
    WHEN ligado IS NULL OR cobertura < 0.9 THEN 'menos de 30 min de dados'
    WHEN ligado < 0.95 THEN CONCAT('ok: A9 ligado ', ROUND(100 * ligado), ' % dos últimos 30 min')
    WHEN queda >= 2 THEN CONCAT('secando: −', ROUND(queda, 1), ' pontos em 30 min')
    ELSE CONCAT('SATURADA: −', ROUND(queda, 1), ' ponto em 30 min com o A9 ligado') END AS `Sílica`
FROM (
  SELECT (SELECT AVG(attrValue = 'on') FROM {SILICA}
           WHERE attrName = 'state' AND {TS} >= UNIX_TIMESTAMP(NOW(3)) * 1000 - 1800000) AS ligado,
         (SELECT (UNIX_TIMESTAMP(NOW(3)) * 1000 - MIN({TS})) / 1800000 FROM {SILICA}
           WHERE attrName = 'state' AND {TS} >= UNIX_TIMESTAMP(NOW(3)) * 1000 - 1800000) AS cobertura,
         (SELECT {NUM} FROM {CFS} WHERE attrName = 'relativeHumidity'
           AND {TS} >= UNIX_TIMESTAMP(NOW(3)) * 1000 - 1800000 ORDER BY {TS} LIMIT 1)
         - {ultimo(CFS, 'relativeHumidity')} AS queda) s""",
}


# --------------------------------------------------------------------------------------------------------------
# Construção dos painéis
# --------------------------------------------------------------------------------------------------------------
_id = 0


def alvo(sql, fmt="table", ref="A"):
    return {"refId": ref, "datasource": DS, "rawSql": sql, "rawQuery": True, "editorMode": "code", "format": fmt}


def painel(tipo, titulo, x, y, w, h, alvos, descricao="", **extra):
    global _id
    _id += 1
    p = {"id": _id, "type": tipo, "title": titulo, "description": descricao, "datasource": DS,
         "gridPos": {"x": x, "y": y, "w": w, "h": h}, "targets": alvos}
    p.update(extra)
    return p


def faixas(*passos):
    """Limiares de cor: faixas('green', (60, 'yellow'), (300, 'red'))."""
    out = [{"color": passos[0], "value": None}]
    out += [{"color": c, "value": v} for v, c in passos[1:]]
    return {"mode": "absolute", "steps": out}


def stat(titulo, x, y, w, h, sql, unidade="none", decimais=1, cores=None, mapas=None, descricao="", texto=False):
    return painel("stat", titulo, x, y, w, h, [alvo(sql)], descricao,
                  fieldConfig={"defaults": {"unit": unidade, "decimals": decimais, "noValue": "—",
                                            "thresholds": cores or faixas("blue"), "mappings": mapas or [],
                                            "color": {"mode": "thresholds"}}, "overrides": []},
                  options={"reduceOptions": {"calcs": ["lastNotNull"], "fields": "/.*/" if texto else "",
                                             "values": False},
                           "colorMode": "background", "graphMode": "none", "textMode": "value",
                           "justifyMode": "center", "orientation": "auto"})


def mapa_texto(*pares):
    """Cores para valores em texto: mapa_texto(('IDLE', 'gray', 'ocioso'), ...)."""
    return [{"type": "value", "options": {v: {"color": c, "text": t, "index": i} for i, (v, c, t) in enumerate(pares)}}]


def mapa_regex(*pares):
    return [{"type": "regex", "options": {"pattern": p, "result": {"color": c, "index": i}}}
            for i, (p, c) in enumerate(pares)]


MODOS = mapa_texto(("IDLE", "#8e8e8e", "IDLE · ocioso"), ("HEATING", "orange", "HEATING · aquecendo"),
                   ("STABLE", "green", "STABLE · no alvo"), ("PRINTING", "dark-green", "PRINTING · imprimindo"),
                   ("DOOR_OPEN", "yellow", "DOOR_OPEN · porta aberta"), ("COOLING", "blue", "COOLING · resfriando"),
                   ("CRITICAL", "red", "CRITICAL"), ("SAFE_MODE", "red", "SAFE_MODE"),
                   ("EMERGENCY", "dark-red", "EMERGENCY"))
ESTADOS = mapa_texto(("closed", "green", "fechada"), ("open", "yellow", "aberta"), ("none", "green", "nenhum"),
                     ("on", "blue", "ligado"), ("off", "#8e8e8e", "desligado"),
                     *[(m, c, m) for m, c in (("IDLE", "#8e8e8e"), ("HEATING", "orange"), ("STABLE", "green"),
                                              ("PRINTING", "dark-green"), ("DOOR_OPEN", "yellow"), ("COOLING", "blue"),
                                              ("CRITICAL", "red"), ("SAFE_MODE", "red"), ("EMERGENCY", "dark-red"))],
                     *[(i, "red", i) for i in ("overtemp", "runaway", "sensor", "fan", "door", "comms", "estop",
                                               "smoke")])


def linha(titulo, y):
    global _id
    _id += 1
    return {"id": _id, "type": "row", "title": titulo, "collapsed": False, "gridPos": {"x": 0, "y": y, "w": 24, "h": 1},
            "panels": []}


def serie_tempo(titulo, x, y, w, h, sql, unidade, descricao="", min_=None, max_=None, limiares=None, overrides=None):
    d = {"unit": unidade, "min": min_, "max": max_, "custom": {"lineWidth": 2, "spanNulls": 30000, "fillOpacity": 0,
                                                               "showPoints": "never", "axisSoftMin": min_}}
    if limiares:
        d["thresholds"] = limiares
        d["custom"]["thresholdsStyle"] = {"mode": "line+area"}
        d["color"] = {"mode": "palette-classic"}
    return painel("timeseries", titulo, x, y, w, h, [alvo(sql, "time_series")], descricao,
                  fieldConfig={"defaults": d, "overrides": overrides or []},
                  options={"legend": {"displayMode": "list", "placement": "bottom", "showLegend": True},
                           "tooltip": {"mode": "multi", "sort": "none"}})


def tracejada(nome, cor):
    return {"matcher": {"id": "byName", "options": nome},
            "properties": [{"id": "custom.lineStyle", "value": {"fill": "dash", "dash": [10, 6]}},
                           {"id": "color", "value": {"mode": "fixed", "fixedColor": cor}}]}


def montar():
    P = []
    # ---- 1 ------------------------------------------------------------------------------------------------
    P.append(linha("1 · A câmara está no alvo agora?", 0))
    P.append(stat("Câmara (média de S1 e S2)", 0, 1, 4, 4, Q["camara_agora"], "celsius",
                  descricao="Média dos dois sensores da câmara, última leitura gravada."))
    P.append(stat("Alvo do usuário", 4, 1, 3, 4, Q["alvo_agora"], "celsius", 0,
                  mapas=[{"type": "value", "options": {"0": {"text": "sem tarefa", "color": "#8e8e8e"}}}],
                  descricao="targetTemperature da estufa, escrito pelo controlador (E7)."))
    P.append(stat("Desvio do alvo", 7, 1, 3, 4, Q["desvio_agora"], "celsius",
                  cores=faixas("blue", (-2, "green"), (2.0001, "orange")),
                  descricao="Câmara − alvo. Verde: dentro de ± 2 °C (RNF-02). Azul: abaixo. Laranja: acima."))
    P.append(stat("Modo da estufa", 10, 1, 5, 4, Q["modo_agora"], mapas=MODOS, texto=True,
                  descricao="Estado da máquina de estados do controlador (Figura E7-2)."))
    P.append(stat("Intertravamento do nó", 15, 1, 3, 4, Q["interlock_agora"], texto=True,
                  mapas=mapa_texto(("none", "green", "nenhum")) + mapa_regex((".+", "red")),
                  descricao="Quem desliga o aquecedor por segurança é o nó (decisão 0002); aqui só se vê."))
    P.append(painel("bargauge", "Idade do dado", 18, 1, 6, 8, [alvo(Q["idade"])],
                    "Segundos desde a última linha gravada de cada entidade. Normal: até ~6 s. Cresce se o nó, "
                    "o Orion, o Cygnus ou o controlador param (X3).",
                    fieldConfig={"defaults": {"unit": "s", "decimals": 0, "min": 0, "max": 60,
                                              "thresholds": faixas("green", (15, "yellow"), (60, "red")),
                                              "color": {"mode": "thresholds"}}, "overrides": []},
                    options={"reduceOptions": {"values": False, "calcs": ["lastNotNull"], "fields": ""},
                             "orientation": "horizontal", "displayMode": "basic", "showUnfilled": True,
                             "valueMode": "color", "namePlacement": "left", "sizing": "auto"}))
    P.append(serie_tempo("Temperatura da câmara × alvo", 0, 5, 18, 9, Q["temperaturas"], "celsius",
                         "S1 e S2 são os dois sensores da câmara. O alvo enviado ao nó difere do alvo do usuário "
                         "pela correção de regime do controlador (E7).",
                         overrides=[tracejada("alvo do usuário", "red"), tracejada("alvo enviado ao nó", "purple")]))
    P.append(serie_tempo("Aquecedor, exaustão e damper", 18, 9, 6, 5, Q["atuadores"], "percent",
                         "Potência do PTC (%), velocidade da exaustão (%) e abertura do damper (%).", 0, 100))
    P.append(painel("state-timeline", "Estados", 0, 14, 24, 7,
                    [alvo(Q["est_modo"], ref="A"), alvo(Q["est_porta_cam"], ref="B"),
                     alvo(Q["est_interlock"], ref="C"), alvo(Q["est_porta_cfs"], ref="D"),
                     alvo(Q["est_a9"], ref="E")],
                    "Uma faixa por estado: o modo da estufa, as portas, o intertravamento do nó e o ventilador da "
                    "sílica. Buracos em branco são intervalos sem dados no histórico.",
                    fieldConfig={"defaults": {"mappings": ESTADOS, "color": {"mode": "thresholds"},
                                              "thresholds": faixas("#8e8e8e"), "custom": {"fillOpacity": 80,
                                                                                         "lineWidth": 0}},
                                 "overrides": []},
                    options={"mergeValues": True, "showValue": "auto", "alignValue": "left", "rowHeight": 0.8,
                             "legend": {"showLegend": False}}))
    # ---- 2 ------------------------------------------------------------------------------------------------
    P.append(linha("2 · Quanto tempo levou para estabilizar? A impressão ficou na faixa?", 21))
    P.append(stat("Aquecimento até alvo − 2 °C", 0, 22, 6, 4, Q["ate_faixa"], "m", 1,
                  cores=faixas("green", (30, "red")),
                  descricao="Do último IDLE → HEATING da janela até a câmara chegar a alvo − 2 °C. RNF-01: ≤ 30 min "
                            "(ABS, sala a 25 °C). Em tempo real: com o simulador acelerado, divida pelo fator."))
    P.append(stat("Aquecimento até estável", 6, 22, 6, 4, Q["ate_estavel"], "m", 1,
                  descricao="Do último IDLE → HEATING da janela até STABLE (|T − alvo| < 1 °C por 60 s) ou PRINTING."))
    P.append(stat("Imprimindo dentro de ± 2 °C", 12, 22, 6, 4, Q["na_faixa"], "percent", 1,
                  cores=faixas("red", (95, "green")),
                  descricao="Fração das leituras em PRINTING com |câmara − alvo| ≤ 2 °C, na última tarefa da janela. RNF-02: ≥ 95 %."))
    P.append(stat("Oscilação imprimindo (pico a pico)", 18, 22, 6, 4, Q["oscilacao"], "celsius", 2,
                  cores=faixas("green", (2.0001, "red")),
                  descricao="Máximo − mínimo da câmara em PRINTING, na última tarefa da janela. RNF-05: ≤ 2 °C. Inclui o ruído dos "
                            "sensores; uma porta aberta durante a impressão também entra aqui."))
    # ---- 3 ------------------------------------------------------------------------------------------------
    P.append(linha("3 · A sílica da CFS está saturando?", 26))
    P.append(serie_tempo("Umidade da CFS e da câmara", 0, 27, 16, 8, Q["umidade"], "percent",
                         "Linhas: o A9 liga acima de 20 % e desliga abaixo de 17 %; 35 % é o aviso de filamento "
                         "úmido. A UR da câmara cai sozinha ao aquecer.", 0, 70,
                         limiares=faixas("transparent", (17, "green"), (20, "yellow"), (35, "red"))))
    P.append(stat("UR da CFS agora", 16, 27, 8, 4, Q["ur_cfs_agora"], "percent", 1,
                  cores=faixas("green", (20, "yellow"), (35, "orange"), (50, "red")),
                  descricao="Alvo 20 %, aviso 35 %, alerta 50 % (config/limites.json, cfs)."))
    P.append(stat("Sílica (F17)", 16, 31, 8, 4, Q["silica"], texto=True,
                  mapas=mapa_regex(("^SATURADA.*", "red"), ("^secando.*", "green"), ("^ok.*", "green"),
                                   (".*", "#8e8e8e")),
                  descricao="Saturada se o A9 ficou ligado os últimos 30 min e a UR da CFS não caiu 2 pontos. "
                            "Usa sempre os últimos 30 min reais, não a janela do painel."))
    # ---- 4 ------------------------------------------------------------------------------------------------
    P.append(linha("4 · O gêmeo acompanha a estufa?", 35))
    P.append(serie_tempo("Medida × espelho × previsão do gêmeo", 0, 36, 16, 9, Q["gemeo_serie"], "celsius",
                         "Espelho: o modelo com as entradas medidas (potência, porta, exaustão), sem correção pela "
                         "medida; reinicia a cada nova tarefa. Previsão: feita 10 min antes, com a lei de controle do "
                         "nó, desenhada no instante para o qual foi feita.",
                         overrides=[tracejada("espelho do gêmeo", "purple"),
                                    tracejada("previsão feita 10 min antes", "green")]))
    P.append(stat("Tempo previsto até alvo − 2 °C", 16, 36, 4, 3, Q["gemeo_ate_alvo"], "m", 0,
                  descricao="Previsão do gêmeo (H2, RNF-01). Vazio: sem alvo, ou o alvo não é alcançável em 3 h."))
    P.append(stat("Erro do espelho (RMS)", 20, 36, 4, 3, Q["gemeo_rms"], "celsius", 2,
                  cores=faixas("green", (1, "yellow"), (2, "red")),
                  descricao="Raiz do erro quadrático médio espelho − medida desde o começo da última tarefa."))
    P.append(stat("Erro médio da previsão a 10 min", 16, 39, 4, 3, Q["gemeo_prev"], "celsius", 2,
                  cores=faixas("green", (1, "yellow"), (2, "red")),
                  descricao="Média de |previsto − medido| na janela. Cresce quando o modo muda dentro do horizonte "
                            "(a previsão supõe o alvo de agora mantido)."))
    P.append(stat("Sala estimada", 20, 39, 4, 3, Q["gemeo_sala"], "celsius", 1,
                  descricao="Ninguém mede a sala: o gêmeo a aprende em IDLE, com tudo desligado e a câmara parada."))
    P.append(stat("Idade da medida no gêmeo", 16, 42, 8, 3, Q["gemeo_idade"], "s", 1,
                  cores=faixas("green", (6, "yellow"), (15, "red")),
                  descricao="Agora − dateObserved da última medida da câmara que o gêmeo recebeu (sincronização)."))
    return P


def main():
    painel_json = {
        "uid": "estufa", "title": "Estufa · Creality Hi + CFS", "tags": ["estufa", "E9"],
        "description": "Painel da estufa inteligente (E9). Responde às três perguntas do RF-07. "
                       "Gerado por plataforma/grafana/gerar_painel.py: não edite o JSON.",
        "timezone": "browser", "refresh": "5s", "schemaVersion": 39, "version": 1, "editable": False,
        "graphTooltip": 1, "time": {"from": "now-1h", "to": "now"},
        "timepicker": {"refresh_intervals": ["5s", "10s", "30s", "1m", "5m"]},
        "links": [{"title": "Tarefa (controlador)", "url": "http://localhost:5001", "type": "link", "targetBlank": True,
                   "icon": "external link"},
                  {"title": "Simulador", "url": "http://localhost:8080", "type": "link", "targetBlank": True,
                   "icon": "external link"}],
        "templating": {"list": []}, "annotations": {"list": []},
        "panels": montar(),
    }
    SAIDA.parent.mkdir(parents=True, exist_ok=True)
    SAIDA.write_text(json.dumps(painel_json, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"{SAIDA.name}: {sum(p['type'] != 'row' for p in painel_json['panels'])} painéis")


if __name__ == "__main__":
    main()
