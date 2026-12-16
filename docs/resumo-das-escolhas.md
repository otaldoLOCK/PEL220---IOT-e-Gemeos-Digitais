# Resumo das escolhas: valores, escalas, tempos, métricas e testes

> Documento de consulta único. Reúne, numa só leitura, **todas as escolhas** feitas no desenvolvimento (E0–E13) e
> **todos os números** que as sustentam: constantes do modelo, limites de segurança, escalas e unidades,
> temporizadores, variáveis de configuração, métricas, experimentos e testes com o resultado.
>
> Cada valor traz o arquivo de onde vem. O valor que vale é o do código ou do `config/limites.json`; os documentos
> de cada etapa explicam o porquê. Conferido contra o código em 13/12/2026.

## 0. Para quem lê

**Resumo em prosa.** O projeto é uma estufa (gabinete fechado) para a impressora 3D Creality Hi com o módulo CFS. A
pergunta: **uma impressora sem câmara consegue imprimir ABS se ganhar uma estufa com controle ativo?** O ABS pede a
câmara em torno de 50 °C; só fechar a impressora deixa a câmara em ~37 °C.

A solução tem três camadas de segurança e uma plataforma de conforto:
- o **hardware** (termostato KSD301 a 70 °C e fusível térmico a 102 °C);
- o **nó** (ESP32), que decide a segurança com os próprios sensores e valida cada comando;
- a **plataforma FIWARE** (Orion, IoT Agent, Mosquitto, Cygnus, MySQL, Grafana), com um controlador de tarefa e um
  gêmeo digital.

Tudo o que é físico é **simulado** em contêiner, com o mesmo contrato MQTT do ESP32 real. A plataforma roda de
verdade: TRL 4.

**Resultado principal.** Com controle ativo, a câmara chega a 48 °C em 24,5 min (sala a 25 °C) e fica 100 % do tempo
na faixa, com oscilação de 0,17 °C. O termostato simples chega no mesmo tempo, mas oscila 3,74 °C. Com a porta
aberta, o nó desliga o aquecedor em 0,49 s (p95 0,96 s); pela plataforma levaria 1,49 s (p95 1,95 s).

**Glossário.**

| Termo | Significado |
|---|---|
| alvo (setpoint) | temperatura pedida para a câmara, em °C |
| intertravamento (interlock) | condição que obriga o nó a desligar o aquecedor, qualquer que seja o comando |
| watchdog | relógio do nó: sem comando por 60 s com alvo ativo, desliga o aquecimento |
| SSR | relé de estado sólido que liga o aquecedor; modulado por ciclos numa janela de 10 s |
| PTC | o aquecedor cerâmico de 200 W |
| KSD301 | termostato bimetálico em série com o PTC; abre a 70 °C sem depender de software |
| mediana / p95 | o valor do meio e o valor que 95 % das medidas não passam; sempre com o *n* |
| aceleração | quantas vezes mais rápido que o real o simulador roda (1× = tempo real) |
| B1, B2, S | as configurações comparadas: só fechar; termostato liga/desliga; o sistema proposto |
| M1–M8 | as métricas (seção 2) |

## 1. Pergunta, hipóteses e linhas de base

Fonte: `docs/arquitetura.md` §1.

| Item | Definição |
|---|---|
| Pergunta | Uma impressora sem câmara imprime ABS se ganhar uma estufa com controle ativo de temperatura? |
| H1 | Só fechar não basta: equilíbrio de B1 em ~37 °C (sala 25), ~31 °C (18), ~41 °C (30); a mesa precisaria de ~180 °C |
| H2 | O sistema chega a 48 °C em ≤ 30 min e fica ≥ 95 % do tempo na faixa |
| H3 | Porta aberta 30 s: a câmara cai ≤ 5 °C e volta à faixa em ≤ 5 min |
| H4 | Porta aberta → aquecedor desligado em ≤ 2 s (p95), decidido no dispositivo; a câmara nunca passa de 55 °C |
| B0 | impressora aberta: câmara = sala |
| **B1** (principal) | estufa fechada, sem aquecedor, mesa no padrão do material |
| B2 | aquecedor + termostato liga/desliga: liga com S1 < 48 °C, desliga com S1 > 52 °C, sem intertravamento de porta |
| S | o sistema proposto: nó com controle proporcional + antecipação, intertravamentos, controlador e gêmeo |

## 2. Métricas e requisitos com número

**Métricas** (sempre mediana e p95 com o *n*; média só com desvio). Fonte: `docs/arquitetura.md` §1.6.

| Métrica | O que mede | Unidade |
|---|---|---|
| M1 | porta fechada → câmara a alvo − 2 °C | min |
| M2 | temperatura de equilíbrio | °C |
| M3 | % do tempo de impressão em alvo ± 2 °C | % |
| M4 | erro médio absoluto e desvio máximo em relação ao alvo | °C |
| M5 | queda máxima e tempo de recuperação após porta aberta 30 s | °C, min |
| M6 | latência porta aberta → aquecedor desligado | ms |
| M7 | temperatura máxima da câmara e da eletrônica | °C |
| M8 | oscilação pico a pico em regime | °C |

**Requisitos com alvo e o que foi medido.**

| Req. | Alvo | Medido | Onde |
|---|---|---|---|
| RF-01 | publicar medidas a cada ≤ 5 s | a cada 5 s reais e por evento; idade mediana no Orion 2,89 s, p95 5,76 s | E10 |
| RF-03 | só aquecer com tarefa; desligar sem confirmação em 15 min | timers da tarefa (§6), testados | testar_controlador 31/31 |
| RF-04 | desligar ao abrir a porta, retomar ao fechar | intertravamento `door` + rampa de 1 °C/min | X1, X4 |
| RF-05 | ABS: resfriar em rampa de −1 °C/min até 35 °C | perfil ABS `rampa` | testar_controlador |
| RF-08 | comandos só pela plataforma (PATCH no Orion) | ACL: só o IoT Agent publica comandos | testar_broker 13/13 |
| RNF-01 | alvo − 2 °C em ≤ 30 min (ABS, sala 25 °C) | 24,5 min (bancada); 23,1–24,0 min (plataforma) | X2, E10 |
| RNF-02 | ≥ 95 % da impressão em alvo ± 2 °C | 100 % (sala 25 e 30); 95,3 % (sala 18) | X2 |
| RNF-03 | aquecedor off ≤ 2 s (p95) após porta aberta, sem rede | 493 ms mediana, p95 958 ms (*n* = 40) | X1 |
| RNF-04 | câmara ≤ 55 °C em operação; 65 °C emergência por software; 70 °C KSD301 | máx. 50,8 °C (S, p95); 53,1 °C com temperatura falsa | X2, E12 |
| RNF-05 | oscilação pico a pico ≤ 2 °C | 0,17 °C (S); 3,74 °C (B2) | X2 |
| RNF-06 | sobe com `docker compose up -d --wait` | clone limpo, volumes vazios: 28 s | E13 |
| RNF-07 | queda da plataforma não compromete a segurança | sem Orion: a porta ainda corta (165–959 ms); watchdog desliga em ~52 s | X3 |
| RNF-08 | nenhuma senha no repositório; MQTT autenticado | `.env` fora do Git; broker 13/13 | E12 |
| RNF-09 | porta 30 s: queda ≤ 5 °C, volta em ≤ 5 min | queda 1,44 °C (p95 1,90); volta à faixa 0,0 min (p95 0,4) | X4 |

## 3. Escolhas de arquitetura (as oito decisões)

Fonte: `docs/decisoes/0001` a `0008`. Cada uma tem contexto, alternativas e custo no arquivo.

| # | Escolha | Principal alternativa descartada | Custo aceito |
|---|---|---|---|
| 0001 | Mesa no padrão do material (PLA 60, PETG 80, ABS 100 °C) e um **aquecedor PTC próprio** | subir a mesa para aquecer a câmara: não chega a 50 °C e degrada a chapa | PTC + SSR + KSD301 + fusível (~R$ 150); mais um elemento quente |
| 0002 | **Segurança no nó e no hardware**, em três camadas | toda a lógica no controlador, nó "burro" | lógica duplicada; limites num arquivo só (`config/limites.json`) |
| 0003 | **FIWARE**: Orion 4.1.0 + IoT Agent JSON 3.7.0 + Mosquitto 2.0.18 | MQTT direto com um ingestor próprio | 5 contêineres a mais, ~1–1,5 GB de RAM, latência extra no comando |
| 0004 | Histórico **Cygnus → MySQL 8.0** em contêiner (passou por PostgreSQL na E5 e voltou na E8) | QuantumLeap + CrateDB; Cygnus + PostgreSQL | uma linha por atributo, tudo texto; ~30 mil linhas/h, ~9 MB/h; sem reenvio |
| 0005 | **Nó simulado em contêiner**, com o mesmo contrato MQTT do ESP32 | Wokwi | o resultado vale para o modelo (TRL 4) e depende de UA, C e k |
| 0006 | Controle **proporcional + antecipação**, SSR por ciclos | liga/desliga com histerese (é o B2) | erro de regime se UA ou k estiverem errados; corrigido devagar pelo controlador |
| 0007 | Um tipo de entidade por papel, nomes dos Smart Data Models, tenant `fei` `/pel220`, chave `estufa`, UR em % | tipo genérico `Device` | aderência parcial ao SDM; o X1 real exigiria NTP no ESP32 |
| 0008 | **Partida com um comando**: provisionador no Compose, dependências por estado, versões exatas | ordem manual da aula (Postman) | um contêiner a mais; o provisionador não remove dispositivos |

## 4. O modelo físico e as escalas

### 4.1 Equação e constantes

Fonte: `plataforma/simulador/fisica.py`, `docs/01-estrutura.md`. O gêmeo usa as mesmas constantes
(`plataforma/gemeo/gemeo.py`).

**C · dT/dt = P_PTC + k · (T_mesa − T) − UA_ef · (T − T_sala)**, com
**UA_ef = UA + 15 · exaustão + 3 · damper aberto + 20 · porta aberta** (W/K).

| Constante | Valor | De onde veio |
|---|---|---|
| UA (perda pelas paredes) | 5,8 W/K | balanço de `docs/01`: porta PC 1,9 + painéis ACM com manta 2,9 + frestas 1,0 W/K |
| C (capacidade térmica) | 12 000 J/K | ar, painéis e impressora; τ = C/UA ≈ 2 070 s ≈ 34 min |
| P_PTC | 200 W, tudo ou nada a cada passo | regime a 50 °C pede ~145 W (25 K × 5,8 W/K) |
| k (mesa → ar) | 1,1 W/K | face de 260 × 260 mm, convecção + radiação ≈ 16 W/m²K; a 100 °C com câmara a 50 °C, 55 W |
| perda da exaustão / damper / porta | 15 / 3 / 20 W/K | estimativas de projeto |
| mesa | 1ª ordem, τ = 120 s, até 60 / 80 / 100 °C | perfis do fatiador |
| KSD301 | abre ≥ 70 °C, fecha ≤ 55 °C | ficha do componente |
| passo de integração | 1 s simulado | — |
| sala padrão | 25 °C, UR 55 % | experimentos em 18, 25 e 30 °C |

### 4.2 Sensores simulados

Fonte: `plataforma/simulador/dispositivos.py`. Semente do ruído: `SEMENTE=1`.

| Sensor | Posição | Ruído σ | Desvio fixo | Resolução |
|---|---|---|---|---|
| S1 SHT31 (T, UR) | câmara, alto | 0,1 °C · 1,0 % | 0 | 0,01 °C · 0,1 % |
| S2 BME280 (T, UR) | câmara, baixo | 0,3 °C · 2,0 % | +0,4 °C · −1,5 % | 0,01 °C · 0,1 % |
| S3 SHT31 (T, UR) | caixa da CFS | 0,1 °C · 1,0 % | 0 | 0,01 °C · 0,1 % |
| S4 DS18B20 | saída do PTC | 0,1 °C | 0 | 0,0625 °C |
| S5 DS18B20 | eletrônica da impressora | 0,1 °C | 0 | 0,0625 °C |
| S7 MQ-2 | fumaça, % do ADC | 0,5 % | 0 | 0,1 % |

Falhas injetáveis: travado, pico (+15 °C uma vez), deriva (+0,5 °C/min), desconectado. Na bancada (E11), o desvio de
fábrica é sorteado: S1 ±0,3 °C, S2 0,4 ± 0,3 °C.

### 4.3 Escalas e unidades

| Grandeza | Escala | `unitCode` | Observação |
|---|---|---|---|
| temperatura | °C | `CEL` | todo número no Orion leva o `unitCode` (decisão 0007) |
| umidade relativa | 0–100 % | `P1` | não 0–1 como no Smart Data Model; dito no artigo |
| potência do aquecedor | 0–100 % | `P1` | % da janela de 10 s em que o SSR fica ligado |
| velocidade dos ventiladores | 0–100 % (PWM) | `P1` | `setSpeed` aceita 0–100 |
| rotação | rpm | `RPM` | exaustão `2000 × v`, circulação `3000 × v` |
| damper | 0 fechado, 100 aberto | `P1` | aberto sempre que a exaustão > 0 |
| fumaça | % do ADC de 12 bits | `P1` | limiar 1800/4095 = 43,95 % |
| tempos do gêmeo | s | `SEC` | `predictionHorizon`, `timeToTarget`, `syncAge` |
| estado da porta | `open` / `closed` | — | texto |
| setpoint aceito pelo nó | 25–52 °C; 0 = desligar | `CEL` | fora disso: "RECUSADO - fora da faixa 25-52" |
| aceleração do relógio | 0,1–600× | — | 1× nos experimentos de latência; 5× a 60× nos testes |

## 5. Segurança local: limites e intertravamentos

### 5.1 As três camadas de limite

Fonte: `config/limites.json` (`camara`, `aquecedor`, `eletronica_impressora`), decisão 0002.

| Limite | Valor | Quem age | O que acontece |
|---|---|---|---|
| alerta | 55 °C (câmara e eletrônica) | controlador | evento de alerta; é o limite da eletrônica da impressora |
| crítico | 60 °C (câmara e eletrônica); 90 °C na saída do PTC | nó | intertravamento `overtemp`: PTC 0, exaustão 100 %; sai 1 °C abaixo |
| emergência por software | 65 °C | nó | trava; só sai com rearme manual |
| KSD301 | 70 °C (volta a fechar a 55 °C) | hardware | abre o circuito do PTC, sem software |
| fusível térmico | 102 °C | hardware | corte definitivo |

### 5.2 Os oito intertravamentos, por prioridade

Fonte: `plataforma/simulador/dispositivos.py`. Prioridade fixa: **estop > smoke > overtemp > runaway > sensor > fan >
door > comms**. Qualquer um deles zera o aquecedor e faz o nó recusar setpoints.

| Intertravamento | Dispara quando | Trava? |
|---|---|---|
| `estop` | botão de emergência | sim (EMERGÊNCIA) |
| `smoke` | MQ-2 > 43,95 % do ADC | sim (EMERGÊNCIA) |
| `overtemp` | câmara > 60 °C, saída do PTC > 90 °C ou eletrônica > 60 °C | só acima de 65 °C |
| `runaway` ineficaz | PTC > 80 % por 300 s, câmara a > 3 °C do alvo, subida < 30 % da prevista (com previsão > 0,5 °C) | sim |
| `runaway` SSR em curto | PTC desligado por 180 s e a câmara sobe > 1,5 °C | sim (EMERGÊNCIA, abre o relé) |
| `sensor` | nenhuma leitura válida de S1/S2 por > 5 s; faixa válida −10 a 100 °C | não |
| `fan` | circulação > 30 % e rotação < 300 rpm | não |
| `door` | porta da câmara aberta: PTC a 0 no mesmo ciclo | não |
| `comms` | alvo ativo e nenhum comando há mais de 60 s (watchdog) | não |

O nó usa a **maior** leitura válida entre S1 e S2 para a segurança; o controlador usa a **média** para o conforto.
O rearme manual é recusado com o botão acionado, com fumaça ou com a câmara acima de 60 °C.

## 6. Lógica de controle e da tarefa

### 6.1 O nó (`plataforma/simulador/dispositivos.py`)

| Item | Valor |
|---|---|
| lei de controle | h = clamp(0,25 · (alvo − T) + UA · (alvo − 25) / 200, 0, 1): ganho 0,25 /°C (faixa proporcional de 4 °C) + antecipação |
| T usada | maior leitura válida, filtrada por média exponencial de ~20 s |
| SSR | janela de 10 s; ligado enquanto o tempo na janela < h × 10 s |
| retomada depois da porta | rampa de 1 °C/min a partir da temperatura atual |
| circulação | 60 % com alvo > 0 ou câmara > 35 °C |
| sílica (ventilador A9, automático) | liga com UR da CFS > 20 %, desliga < 17 %; UR filtrada ~30 s |
| comandos | `setpoint` (25–52 °C ou 0), `setSpeed` (0–100 %), `on`/`off`/`auto` (sílica); o relé não tem comando remoto |
| ciclo | 1 s de processo |

### 6.2 O controlador da tarefa (`plataforma/controlador/controlador.py`)

**Perfis** (`config/limites.json`, `perfis_material`):

| Material | Alvo padrão | Ajuste | Exaustão mínima | UR máx. CFS | Mesa | Resfriamento |
|---|---|---|---|---|---|---|
| PLA | 30 °C | 25–35 °C | 20 % | 30 % | 60 °C | direto até 30 °C |
| PETG | 38 °C | 32–42 °C | 0 | 25 % | 80 °C | direto até 30 °C |
| ABS | 50 °C | 40–52 °C | 0 | 30 % | 100 °C | rampa −1 °C/min até 35 °C |

**Máquina de estados** (IDLE → HEATING → STABLE → PRINTING → COOLING → IDLE, mais DOOR_OPEN, CRITICAL, SAFE_MODE,
EMERGENCY):

| Transição | Condição |
|---|---|
| IDLE → HEATING | iniciar com material, duração (0 < d ≤ 24 h) e alvo dentro do ajuste |
| HEATING → STABLE | \|T − alvo\| < 1,0 °C por 60 s seguidos |
| HEATING → COOLING | 45 min (2700 s) sem confirmar a impressão |
| STABLE → PRINTING | o usuário confirma; contagem = duração + 15 min de tolerância |
| STABLE → COOLING | 15 min (900 s) em STABLE sem confirmar |
| PRINTING | aviso a 5 min (300 s) do fim; "estender" soma 30 min (1800 s) |
| PRINTING → COOLING | tempo esgotado ou "encerrar" |
| → DOOR_OPEN → volta | porta aberta; ao fechar, volta para PRINTING ou HEATING |
| COOLING → IDLE | T ≤ fim do perfil (+0,5 °C na rampa) ou 90 min resfriando |
| → CRITICAL / SAFE_MODE | intertravamento `overtemp`, `runaway`, `fan` / `sensor`; volta quando sai |
| qualquer → EMERGENCY | relé aberto pelo nó; manda setpoint 0; volta a IDLE com o rearme |

**Regras numéricas:**
- correção lenta do erro de regime: −0,002 · (T − alvo) por segundo, limitada a ±3 °C, só em STABLE/PRINTING;
- o alvo enviado ao nó fica entre 25 e 52 °C, arredondado a 0,1 °C;
- alívio pela exaustão: liga com T > alvo + 1,0 °C, desliga com T < alvo + 0,3 °C, velocidade min(1; 0,3 · (T − alvo));
  no máximo 1 comando a cada 10 s, arredondado a 5 %;
- alerta de evento com T > 55 °C.

## 7. O gêmeo digital

Fonte: `plataforma/gemeo/gemeo.py`, `docs/gemeo-digital.md`.

| Item | Valor |
|---|---|
| modelo | a mesma equação da §4.1, com as mesmas constantes e a lei do nó |
| espelho | o modelo com as entradas medidas (potência, porta, exaustão), sem correção pela medida |
| previsão | a partir da medida atual, horizonte de 600 s; passo de integração 2 s |
| tempo até o alvo | até alvo − 2 °C, simulando no máximo 3 h; −1 se não chega |
| sala | aprendida em IDLE com a câmara parada (variação < 0,5 °C em 600 s), filtro de 1800 s; chute inicial 25 °C |
| mesa | suposta quente em PRINTING, ou com a impressão confirmada |
| sincronização | escreve na `EnclosureTwin:001` a cada 5 s reais; o nó publica a cada 5 s ou por evento |
| por que 5 s | τ ≈ 34 min: 5 s dá ~400 amostras por constante de tempo (a Aula 2 pede 4 a 10 por tempo de subida) |
| classe (Kritzinger, 2018) | o sistema inteiro é **gêmeo** (físico → digital e digital → físico automáticos); o serviço sozinho é **sombra** |
| maturidade (Madni et al., 2019) | **nível 2**, com um traço do nível 3 (a sala aprendida) |
| IA | previsão do tempo até o alvo e da temperatura a 10 min, comparadas à medida (critério 5) |

**Validação** (rodada 2, 13/12/2026; dados não usados no ajuste; `testar_gemeo.py`, 14/14):

| Grandeza | Resultado | Critério |
|---|---|---|
| espelho × medida, aquecimento ABS (*n* = 543) | RMS 0,46 °C (máx. 1,06) | < 1 °C |
| espelho × medida, porta aberta 30 s (*n* = 647) | RMS 0,19 °C (máx. 0,54) | < 1 °C |
| tempo até 48 °C, previsto × medido | 24,0 × 23,1 min (erro 4 %) | < 20 % |
| previsão a 10 min, erro mediano (*n* = 24) | 0,41 °C | < 0,5 °C |
| idade do dado no Orion, mediana / p95 (*n* = 116) | 2,89 / 5,76 s | p95 ≤ 6 s |
| Orion × verdade, mediana / p95 | 0,066 / 0,179 °C | p95 < 0,5 °C |

A primeira rodada (a 10×, antes das correções) ficou guardada como registro em `resultado_validacao_10x.json`.

## 8. A plataforma

| Item | Valor | Fonte |
|---|---|---|
| tenant | `fiware-service: fei`, `fiware-servicepath: /pel220` | decisão 0007 |
| chave (apikey) | `estufa` | idem |
| tópicos MQTT | medidas `/json/estufa/<id>/attrs`; comandos `/estufa/<id>/cmd`; respostas `/json/estufa/<id>/cmdexe` | `docs/modelo-de-dados.md` |
| QoS | medidas 0; comandos e respostas 1 | `simulador.py` |
| entidades | 15 de 11 tipos: `Enclosure:001`, `EnclosureTwin:001` e 13 dispositivos | `provisionador/dispositivos.json` |
| ids | `urn:ngsi-ld:<Tipo>:<nnn>` | decisão 0007 |
| carimbos de tempo | `dateObserved` (quando o nó mediu), `TimeInstant` (quando o IoT Agent recebeu), `recvTime` (Cygnus) | idem |
| subscrições | 3: histórico (provisionador, 29 atributos, condição vazia, sem *throttling*), controlador e gêmeo (criadas por eles) | decisão 0008 |
| histórico | banco `fei` no MySQL; uma tabela por entidade, uma linha por atributo, valores em texto (consultas com `CAST`) | decisão 0004 |
| painel | Grafana provisionado por arquivo; atualiza a cada 5 s; janela padrão 1 h | `grafana/gerar_painel.py` |
| idade do dado no painel | verde < 15 s, amarelo ≥ 15 s, vermelho ≥ 60 s | idem |
| sílica saturada (painel) | A9 ligado ≥ 95 % de 30 min e a UR caiu < 2 pontos | idem |
| portas (no PC, só `127.0.0.1`) | Grafana 3000, controlador 5001, gêmeo 5002, simulador 8080, Orion 1026, IoT Agent 4041, MQTT 1883, MySQL 3306, Cygnus API 5080, Mongo 27017 | `.env.example` |

## 9. Todos os temporizadores

| Temporizador | Valor | Onde |
|---|---|---|
| ciclo do nó (física e controle) | 1 s de processo | simulador |
| publicação do nó | 5 s **reais** (`PUBLICAR_S`) e por evento | simulador |
| watchdog do nó | 60 s sem comando com alvo ativo (`WATCHDOG_S`) | simulador |
| janela do SSR | 10 s | nó |
| filtro da temperatura / da UR da CFS | ~20 s / ~30 s | nó |
| sensor sem leitura | 5 s | nó |
| runaway ineficaz / SSR em curto | 300 s / 180 s | nó |
| rampa de retomada e de resfriamento do ABS | 1 °C/min | nó, controlador |
| repetição do setpoint pelo controlador | 20 s reais (`REPETIR_S`, ≤ metade do watchdog) | controlador |
| laço do controlador e do gêmeo | 0,5 s reais | controlador, gêmeo |
| estável | 60 s dentro de ± 1 °C | controlador |
| pré-aquecimento máximo sem confirmar | 2700 s (45 min) | `limites.json` |
| confirmação da impressão depois de estável | 900 s (15 min) | idem |
| tolerância somada à duração | 900 s (15 min) | idem |
| aviso antes do fim | 300 s (5 min) | idem |
| extensão | 1800 s (30 min) | idem |
| duração máxima da tarefa | 86 400 s (24 h) | idem |
| resfriamento máximo | 90 min | controlador |
| exaustão: intervalo mínimo entre comandos | 10 s | controlador |
| escrita na `Enclosure:001` | no máximo a cada 5 s reais (ou na transição) | controlador |
| escrita do gêmeo | 5 s reais (`PUBLICAR_S`) | gêmeo |
| horizonte da previsão | 600 s de processo (`HORIZONTE_S`) | gêmeo |
| mesa (1ª ordem) | τ = 120 s | física, gêmeo |
| aprendizado da sala | janela 600 s, filtro 1800 s | gêmeo |
| espera do provisionamento pelo simulador | consulta a cada 3 s, timeout 5 s | simulador |
| espera do provisionador | até 120 s, a cada 2 s | provisionador |
| MQTT keepalive | 30 s | simulador |
| healthchecks | a cada 5 s, timeout 5 s (3 s nos serviços Python), 10 a 30 tentativas | `docker-compose.yml` |
| atualização do painel | 5 s | Grafana |

## 10. Variáveis de configuração

Fonte: `plataforma/.env.example` (copiado para `.env`, fora do Git) e `docker-compose.yml`.

| Variável | Padrão | Para que serve |
|---|---|---|
| `BIND` | `127.0.0.1` | só este PC vê as portas; `0.0.0.0` abre para a rede (ESP32 real) |
| `FIWARE_SERVICE`, `FIWARE_SERVICEPATH`, `APIKEY` | `fei`, `/pel220`, `estufa` | tenant e chave (mudar um exige mudar a ACL) |
| `PORTA_*` (10) | tabela da §8 | portas no computador |
| `ACELERACAO` | 1 | relógio do simulador; 60 = uma hora por minuto |
| `WATCHDOG_S` | 60 | watchdog do nó |
| `T_SALA` | 25 | temperatura da sala no começo |
| `MYSQL_SENHA`, `GRAFANA_SENHA`, `GRAFANA_MYSQL_SENHA` | exemplo | histórico, admin do painel, usuário só leitura |
| `MQTT_SENHA_NO`, `MQTT_SENHA_IOTA`, `MQTT_SENHA_OBSERVADOR` | exemplo | os três usuários do broker |
| fixas no compose | `PUBLICAR_S=5`, `T_SALA_REF=25`, `UR_SALA=55`, `SEMENTE=1`, `REPETIR_S=20`, `HORIZONTE_S=600` | ver as seções acima |
| IoT Agent | `IOTA_TIMESTAMP=true`, `IOTA_AUTOCAST=true`, transporte MQTT, registro no Mongo | carimbo e tipos numéricos |

## 11. Experimentos (E11)

Fonte: `docs/experimentos.md`; dados brutos em `experimentos/dados/`.

| | X1 latência | X2 controle | X3 robustez | X4 porta aberta |
|---|---|---|---|---|
| pergunta | porta → aquecedor off: local × plataforma | chega e fica no alvo? | e se o Cygnus ou o Orion caírem? | quanto cai e em quanto volta? |
| variável | caminho | B1, B2, S × sala 18/25/30 °C | componente e duração da parada | B2, S × sala 18/25/30 °C |
| *n* | 40 aberturas | 10 sementes × 3 salas = 30 por configuração | 3 por condição, 5 condições | 30 por configuração |
| duração | — | 3 h por ensaio; regime = última hora | Cygnus 30/60/120 s; Orion 30/90 s | 2 h; porta aberta de 5400 a 5430 s |
| onde | plataforma a 1× | bancada (física + nó, sem relógio) | plataforma a 1× | bancada |

**Resultados principais** (mediana / p95):

| Experimento | Resultado |
|---|---|
| X2, B1 | não chega a 48 °C; equilíbrio 36,9 °C (sala 25); 0 % na faixa |
| X2, B2 | 48 °C em 24,5 min; 98,0 % na faixa; oscilação **3,74 / 3,81 °C** |
| X2, S | 48 °C em 24,5 min (36,9 com sala a 18 °C); **100 %** na faixa; erro 0,20 / 0,38 °C; oscilação **0,17 / 0,21 °C**; máx. 50,5 / 50,8 °C |
| X1 local | **493 / 958 ms** (máx. 1011) |
| X1 pela plataforma | **1490 / 1950 ms** (máx. 2029; 1 de 40 passou de 2 s) |
| X3 Cygnus parado | o histórico perde a parada + 6 a 15 s; o controle não percebe |
| X3 Orion parado 90 s | a porta ainda corta (182–279 ms); o watchdog desliga em 51,8–53,0 s; câmara máx. 45,6 °C |
| X4, S | queda 1,44 / 1,90 °C; volta à faixa 0,0 / 0,4 min; a ± 0,5 °C em 3,0 / 4,3 min |
| X4, B2 | queda 1,29 / 2,67 °C, mas **não desliga o PTC com a porta aberta** |

## 12. Testes automáticos

Todos rodam com a plataforma no ar (exceto os marcados "bancada"), a partir de `plataforma/`. Cada um devolve a
plataforma ao normal no fim.

| Teste | O que verifica | Resultado | Tempo |
|---|---|---|---|
| `modelo-de-dados/testar_modelo.py` (E4) | cada um dos 11 JSON é aceito pelo Orion e lido igual (tipo, valor, `unitCode`, URN) | 11/11 tipos, 80 atributos | — |
| `simulador/testar_simulador.py` (E6) | 13 dispositivos no Orion; ABS a 50 °C; porta; SSR em curto; PTC queimado; circulação travada; sensores; fumaça | 36/36 | ~2 min |
| `controlador/testar_controlador.py` (E7) | ABS completo; PLA até o fim; PETG sem confirmar; controlador parado (watchdog); retomada | 31/31 | ~4 min |
| `historico/testar_historico.py` (E8) | subscrição; tabelas; `CAST`; unidade; buraco com o Cygnus parado; persistência; idempotência | 19/19 | ~3 min |
| `grafana/testar_painel.py` (E9) | provisionado; anônimo só lê; usuário do banco só lê; cada consulta de cada painel | 31/31 logo depois do teste do controlador e com 10 min de plataforma no ar; fora disso 26–30/31 (painéis da última tarefa vazios) | < 1 min |
| `gemeo/testar_gemeo.py` (E10) | espelho, previsão, tempo até o alvo, idade do dado (§7) | 14/14 | ~25 min |
| `seguranca/testar_broker.py` (E12) | anônimo e senha errada recusados; 4 falsificações descartadas; caminho legítimo; broker sem defesa como controle | 13/13 | ~1 min |
| `seguranca/testar_falsificacao.py` (E12, bancada) | comandos forjados; temperatura falsa; "porta fechada" falsa; firmware trocado com e sem KSD301 | 8/8 | ~1 s |
| `experimentos/bancada.py` (E11, bancada) | X2 e X4 | refeito no clone limpo: CSVs idênticos byte a byte | ~20 s |

Os tempos do caminho legítimo no teste do broker variam de rodada para rodada: idade do dado 0,4 s e comando em 0,1 s
na rodada da E12; 3,8 s e 0,0 s na rodada gravada por último em `resultado_broker.json`. O critério (idade < 10 s,
resposta ao comando) passou nas duas.

## 13. Segurança (E12)

| Item | Valor |
|---|---|
| método | STRIDE por fluxo sobre um diagrama de fluxo de dados com fronteiras de confiança |
| tamanho | 10 fluxos, **14 ameaças** (T1–T14) |
| defesa implementada (D1) | Mosquitto sem anônimo, 3 usuários com ACL por tópico, senhas do `.env` geradas na subida em memória |
| usuários | `no-estufa` publica medidas e lê só comandos; `iot-agent` é o único que publica comandos; `observador` só lê |
| resultado da defesa | 13/13; num broker sem a defesa, as 4 falsificações chegariam |
| mensagens falsas (defesa vencida) | comandos: 5 de 6 recusados (o 52 °C é aceito, é o máximo válido); temperatura falsa por 3 h: câmara máx. 53,1 °C; "porta fechada" falsa por 10 min: 119 de 120 comandos recusados, PTC ligado 1 s (0,056 Wh), contra 33,3 Wh do termostato |
| firmware trocado | só o KSD301 protege: 65,9 °C (sala 25), 70,0 °C (sala 30), 70,0 °C numa estufa mais isolada (UA 3), que sem ele chegaria a 93,9 °C |
| riscos que sobram | MQTT sem TLS; Orion e página do controlador sem login (só o próprio PC alcança); nenhum registro de quem mandou cada comando; comandos falsos repetidos mantêm o watchdog vivo |

## 14. Versões

| Componente | Versão |
|---|---|
| Orion | `quay.io/fiware/orion:4.1.0` |
| MongoDB | `mongo:6.0.28` |
| Mosquitto | `eclipse-mosquitto:2.0.18` |
| IoT Agent JSON | `quay.io/fiware/iotagent-json:3.7.0-distroless` |
| Cygnus | `fiware/cygnus-ngsi:3.11.0` |
| MySQL | `mysql:8.0.46` |
| Grafana | `grafana/grafana:10.4.0` |
| imagens do projeto | `python:3.12.14-slim`; `paho-mqtt==2.1.0` no simulador; o resto só biblioteca padrão |
| no computador | Python 3.10+; `matplotlib` só para as figuras |

## 15. As escolhas de cada etapa, em uma linha

O porquê e o custo de cada uma estão em `docs/07-guia-visual-e-decisoes.md` (no repositório de desenvolvimento) e
nos documentos de cada etapa.

| Etapa | Escolhas |
|---|---|
| Concepção | estados com nomes fixos; todos os limites num arquivo só (`config/limites.json`) |
| E0 | desenvolver numa pasta, entregar por outra; tudo sobe com `docker compose up -d --wait` |
| E1 | a pergunta sobre o ABS; comparar com B0, B1 e B2 |
| E2 | as decisões 0001 a 0006 (§3) |
| E3 | SHT31 no alto + BME280 embaixo, segurança pelo maior; a plataforma manda só o setpoint; 8 intertravamentos com prioridade fixa; relé sem comando remoto, rearme manual |
| E4 | um tipo por papel; `unitCode` em todo número; dois carimbos de tempo; tenant e chave; teste do modelo no Orion |
| E5 | Orion definitivo em volumes; provisionador na partida; portas só em 127.0.0.1 |
| E6 | física, sensores e nó separados; acelera até 600× publicando a cada 5 s reais; detectores de runaway revistos (1,5 °C em 180 s; < 30 % do previsto em 300 s); médias móveis 20 s e 30 s; watchdog de 60 s armado no primeiro comando |
| E7 | o controlador só fala com o Orion; conforto no controlador, segurança no nó; correção lenta até ±3 °C; alívio pela exaustão com histerese +1 / +0,3 °C |
| E8 | volta ao MySQL 8.0; subscrição com condição vazia (cada medida vira linha); sem fila de reenvio, buraco medido |
| E9 | painel gerado por código e provisionado; usuário do banco só leitura; anônimo só vê |
| E10 | contêiner próprio do gêmeo; espelho sem correção; aquecimento validado a 5×, porta e sincronização a 1× |
| E11 | ensaios térmicos na bancada, latência e robustez na plataforma; métricas na temperatura verdadeira; mediana e p95 por sala |
| E12 | broker com senha e ACL; senhas nascem do `.env`; o teste de mensagem falsa supõe a defesa vencida |
| E13 | o cadastro faz parte da partida; clone limpo como outro projeto do Compose; versões exatas |

## 16. Valores declarados que o código não usa

Estão em `config/limites.json` e descrevem o comportamento do produto (`docs/03-falhas-e-seguranca.md`), mas **não
foram implementados** no simulador nem no controlador: divergência máxima entre S1 e S2 (5 °C), sensor travado
(600 s), buzzer com a porta aberta (30 s), aviso de empenamento (300 s), aviso de UR da CFS (35 / 50 %), temperatura
máxima da CFS (40 °C), aviso de porta da CFS aberta (120 s). São trabalhos futuros, não resultados.

## 17. Correções feitas ao conferir este resumo (13/12/2026)

A conferência do código contra os documentos achou textos desatualizados. Todos foram corrigidos no texto; nenhum
mudava um resultado:
- o comentário do detector de SSR em curto dizia "2 °C em 60 s"; o valor usado é 1,5 °C em 180 s;
- `docs/modelo-de-dados.md`: a temperatura da câmara na `Enclosure` é a **média** de S1 e S2; a subscrição do
  controlador é criada por ele mesmo; o histórico guarda 29 atributos, não 16;
- o README prometia "alertas de anomalia" no gêmeo; ele entrega previsão, tempo até o alvo e erro do modelo;
- a decisão 0006 dizia que a antecipação desconta o calor da mesa; o nó não o desconta (não mede a mesa);
- `docs/01-estrutura.md`: o alvo máximo é 50 °C no perfil, ajustável até 52 °C;
- `docs/controlador.md`: a emergência vale de qualquer estado, não só de PRINTING;
- tempos nos cabeçalhos da bancada (~20 s) e do teste de falsificação (~1 s).

Ainda diverge e fica registrado: o calor da mesa a 100 °C aparece como "60–100 W" na estimativa inicial de
`docs/01` e como 55 W (k · ΔT = 1,1 × 50) no modelo usado. O modelo é o que vale para os resultados.
