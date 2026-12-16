# Dispositivos — sensores, atuadores e o nó ESP32

> Etapa E3. Especificação dos dispositivos no modelo da "ficha do caso resolvido" da Aula 3, a partir da BOM
> (`docs/02-lista-de-materiais.md`). Para cada um: o que mede ou aciona, com que exatidão, por qual interface, com
> que período, **como aparece na plataforma** e **o que é real e o que é simulado** no projeto (decisão 0005).
>
> Os valores de exatidão são das folhas de dados dos fabricantes (valores típicos) e devem ser conferidos antes de ir
> para o artigo.

## 0. Como ler este documento

**Para quem vai escrever o artigo.** Este documento é a fonte da Seção IV (Implementação) e de parte da Seção III. A
ordem sugerida de leitura:
1. o **resumo** abaixo (§0.1), que já está em prosa e pode ser adaptado direto;
2. o **diagrama de blocos** (§0.3): as ligações de sinal e o caminho da energia;
3. o **ciclo do nó** e os **intertravamentos** (§1.3 e §1.4), que explicam como o nó decide;
4. o **caminho de uma medida e de um comando** (§5.1), que liga o hardware à plataforma;
5. as tabelas (§2 a §6), para consultar números quando precisar.

Os identificadores (S1, A2, P1, C6, F7…) são os mesmos da lista de materiais (`02-lista-de-materiais.md`) e da
matriz de falhas (`03-falhas-e-seguranca.md`). Os números de limites vêm de
`config/limites.json`: se um valor mudar lá, ele muda aqui.

### 0.1 Resumo (texto-base para o artigo)

A estufa é instrumentada por um único microcontrolador ESP32, montado numa caixa de controle fora da câmara quente.
Ele lê oito tipos de sensor:
- temperatura e umidade do ar em dois pontos da câmara, com dois sensores de fabricantes diferentes;
- temperatura e umidade do compartimento dos filamentos;
- temperatura da saída do aquecedor e da eletrônica da impressora;
- estado das duas portas;
- fumaça;
- rotação dos ventiladores.

Ele aciona seis atuadores: um aquecedor PTC de 200 W por relé de estado sólido, três ventiladores, um damper e o
relé que alimenta a impressora.

O nó lê os sensores a cada 1 s e verifica os intertravamentos de segurança nessa mesma leitura, sem depender da rede.
A cada 5 s publica as medidas por MQTT. Da plataforma recebe só a **temperatura-alvo** e ajustes de conforto. A
decisão de ligar ou desligar o aquecedor, e de cortar a impressora numa emergência, é sempre do nó. Abaixo do nó,
três proteções de hardware (termostato bimetálico de 70 °C, fusível térmico de 102 °C e botão de emergência) agem
mesmo com o microcontrolador travado.

No trabalho, o nó é **simulado**: um contêiner publica o mesmo contrato MQTT, a partir de um modelo térmico da câmara,
com ruído e falhas injetáveis. Trocar o contêiner pelo ESP32 real não muda nada na plataforma.

### 0.2 Glossário

| Termo | Significado neste projeto |
|---|---|
| **Nó** | o ESP32 (real) ou o contêiner `estufa-simulada` (no trabalho): quem lê sensores, aciona atuadores e fala MQTT |
| **PTC** | aquecedor cerâmico cuja resistência sobe com a temperatura; limita a própria potência |
| **SSR zero-cross** | relé de estado sólido que só liga ou desliga na passagem da tensão da rede por zero. Não tem contato mecânico, por isso não se desgasta com chaveamentos frequentes |
| **Janela de 10 s** | o PTC é controlado por "quantos ciclos de rede ligado a cada 10 s". 40 % = 4 s ligado e 6 s desligado |
| **Intertravamento** | condição de segurança que impede o aquecedor de ligar (ou o desliga), verificada no próprio nó |
| **Alvo / setpoint** | temperatura que a plataforma pede para a câmara; o nó decide quanto aquecer para chegar lá |
| **MQTT** | protocolo de mensagens publicar/assinar; o Mosquitto é o servidor (*broker*) |
| **IoT Agent** | tradutor FIWARE: recebe o MQTT do nó e escreve no Orion; leva comandos do Orion para o MQTT |
| **Orion** | *Context Broker* FIWARE: guarda o **estado atual** de cada entidade |
| **Entidade NGSI** | registro no Orion que representa uma coisa (um sensor, a estufa), com atributos |
| **`device_id` / `object_id`** | nome do dispositivo no IoT Agent / nome curto de cada medida no MQTT (ex.: `t` → `temperature`) |
| **Real × simulado** | o que existe fisicamente (só no projeto de hardware) × o que o contêiner imita no trabalho |

### 0.3 Diagrama de blocos do nó

**Figura E3-1a.** As ligações de sinal: à esquerda o que o ESP32 lê, à direita o que ele aciona, com a interface
de cada ligação. A seta tracejada é a única que sai da estufa: a rede até a plataforma.

```mermaid
flowchart LR
  subgraph SEN["Sensores (entradas)"]
    direction TB
    S1["S1 SHT31 · T/UR câmara alto"]
    S2["S2 BME280 · T/UR câmara baixo"]
    S3["S3 SHT31 · T/UR do CFS"]
    S4["S4 DS18B20 · saída do PTC"]
    S5["S5 DS18B20 · eletrônica da Hi"]
    S6["S6 MC-38 ×2 · portas câmara e CFS"]
    S7["S7 MQ-2 · fumaça"]
    S8["S8 tacômetros · exaustão e circulação"]
  end
  ESP["<b>C1 ESP32</b><br/>caixa de controle, fora do calor<br/>leitura 1 s · publicação 5 s<br/><br/>interface local: C2 OLED · C3 encoder<br/>C4 buzzer · C5 LEDs"]
  subgraph ATU["Atuadores (saídas)"]
    direction TB
    A2["A2 SSR zero-cross → A1 PTC 200 W"]
    A6["A6 MOSFETs → A3 exaustão · A4 circulação · A9 sílica"]
    A5["A5 damper (servo)"]
    A7["A7 relé NF → alimentação da impressora"]
  end
  NET(["Wi-Fi · MQTT<br/>→ plataforma"])

  S1 & S2 & S3 -- I²C --> ESP
  S4 & S5 -- 1-Wire --> ESP
  S6 & S8 -- GPIO --> ESP
  S7 -- ADC --> ESP
  ESP -- GPIO 26 --> A2
  ESP -- PWM 25 kHz --> A6
  ESP -- PWM 50 Hz --> A5
  ESP -- GPIO 27 --> A7
  NET <-. MQTT .-> ESP
```

**Figura E3-1b.** O caminho da energia do aquecedor e da impressora. Nada aqui passa pelo software: o ESP32 só
comanda o SSR e o relé; as barreiras em série abrem o circuito sozinhas.

```mermaid
flowchart LR
  REDE(["rede<br/>127/220 V"]) --> C6["C6 botão de<br/>emergência NF"]
  C6 --> P3["P3 fusível<br/>3 A"] --> P1["P1 KSD301<br/>abre a 70 °C"] --> P2["P2 fusível térmico<br/>102 °C"] --> A2["A2 SSR"] --> A1["A1 PTC<br/>200 W"]
  C6 --> A7["A7 relé NF"] --> HI["impressora<br/>Creality Hi"]
  ESP["C1 ESP32"] -. comanda .-> A2
  ESP -. comanda .-> A7
  C6 -. estado (GPIO 36) .-> ESP
```

**Como descrever no texto:** "o ESP32 só *pede* para o aquecedor ligar (pelo SSR). Entre a rede e o PTC há três
barreiras físicas em série e o botão de emergência, que cortam a energia sem passar pelo software."

## 1. O nó

| Item | Valor |
|---|---|
| Plataforma | ESP32 DevKitC (WROOM-32), 240 MHz, Wi-Fi 2,4 GHz, 3,3 V (C1) |
| Onde fica | caixa de controle **fora** da câmara quente (C7): o ESP32 e as fontes não trabalham a 50 °C |
| Alimentação | rede → fonte 12 V 5 A (ventiladores) → buck 5 V 3 A (ESP32, servo, LEDs, buzzer). Sem bateria: a estufa só opera ligada à rede |
| Comunicação | MQTT sobre Wi-Fi até o Mosquitto do computador (`/json/estufa/<device_id>/attrs`) |
| Interface local | display OLED (C2), encoder com botão (C3), buzzer (C4), fita LED de estado (C5), botão de emergência (C6) |
| Proteção do próprio nó | *watchdog* interno; *pull-down* na entrada do SSR (o aquecedor fica desligado durante o boot) — P4 |

### 1.1 Plano de pinos (proposta)

| GPIO | Função | Observação |
|---|---|---|
| 21 / 22 | I²C SDA / SCL | S1 (0x44), S3 (0x45), S2 (0x76), OLED (0x3C) no mesmo barramento, todos dentro da estufa, cabo curto (I²C não vai para o campo, Aula 3) |
| 4 | 1-Wire | S4 e S5 (DS18B20), *pull-up* de 4,7 kΩ |
| 32 / 33 | portas da câmara e da CFS (S6) | entrada com *pull-up*; interrupção + filtro de trepidação de 50 ms |
| 34 | MQ-2 (S7) | ADC1, só entrada; **divisor de tensão** porque o módulo sai em 0–5 V |
| 35 / 39 | tacômetros da exaustão e da circulação (S8) | só entrada, *pull-up* externo; 2 pulsos por volta |
| 36 | estado do botão de emergência (C6) | o botão corta a carga **no circuito**; o GPIO só informa |
| 26 | SSR do aquecedor (A2) | *pull-down* de 10 kΩ |
| 27 | relé da impressora (A7) | relé NF: a impressora fica ligada sem sinal; corta em EMERGÊNCIA |
| 16 / 17 / 18 | PWM dos MOSFETs: exaustão (A3), circulação (A4), sílica (A9) | 25 kHz para ventiladores de 4 fios |
| 19 | servo do damper (A5) | PWM 50 Hz |
| 23 | buzzer (C4) | |
| 25 | fita WS2812B (C5) | |
| 13 / 14 / 5 | encoder: CLK / DT / botão (C3) | GPIO 5 é *strapping*, mas o *pull-up* mantém o boot normal |

### 1.2 Períodos

| O quê | Período | Por quê |
|---|---|---|
| Leitura interna dos sensores para os intertravamentos | 1 s | prazo de 2 s da segurança (RNF-03) com folga de duas leituras |
| Porta | por interrupção, filtro de 50 ms | evento: não dá para esperar o próximo ciclo |
| Publicação na plataforma | 5 s | RF-01; τ da câmara ≈ 34 min, então 5 s fica muito acima de 4–10 amostras por tempo de subida (Aula 2) |
| Laço de potência do PTC (decisão 0006) | janela de 10 s, ciclos de rede | o SSR zero-cross liga e desliga na passagem por zero |

### 1.3 O ciclo do nó

**Figura E3-2.** O que o nó faz a cada segundo. A ordem importa: a segurança é verificada **antes** de calcular a
potência, e o cálculo só roda se nenhum intertravamento estiver ativo. A publicação na plataforma é a última coisa do
ciclo e não atrasa a segurança. Comandos que chegam da plataforma só **guardam** um novo alvo; quem age é o próximo
ciclo.

```mermaid
flowchart TD
  INI([a cada 1 s]) --> LER["Ler S1–S8<br/>(valor + validade)"]
  LER --> VAL{"Leituras<br/>válidas?"}
  VAL -- "S1 ou S2 válido" --> TC["T da câmara = maior<br/>valor válido (conservador)"]
  VAL -- "S1 e S2 inválidos" --> INTF["interlock = sensor<br/>(modo seguro)"]
  TC --> ITV{"Algum<br/>intertravamento?<br/>(Figura E3-3)"}
  ITV -- sim --> OFF["PTC = 0 %<br/>registrar o motivo em interlock"]
  INTF --> OFF
  ITV -- não --> CALC["Potência = P·(alvo − T) + feedforward<br/>limitada a 0–100 % (decisão 0006)"]
  CALC --> APL["Aplicar: SSR na janela de 10 s,<br/>ventiladores, damper"]
  OFF --> APL
  APL --> PUB{"Passaram 5 s<br/>desde a última<br/>publicação?"}
  PUB -- sim --> MQ["Publicar medidas<br/>(MQTT /attrs)"]
  PUB -- não --> FIM([espera o próximo ciclo])
  MQ --> FIM

  CMD(["Comando da plataforma<br/>(MQTT /cmd)"]) --> GUARDA["Validar e guardar o alvo<br/>(faixa do perfil)"]
  GUARDA --> RESP["Responder em /cmdexe:<br/>aceito, ou recusado + motivo"]
  PORTA(["Interrupção da porta<br/>(filtro de 50 ms)"]) --> CORTE["PTC = 0 % na hora,<br/>sem esperar o ciclo"]
```

### 1.4 Intertravamentos do aquecedor

Um intertravamento desliga o PTC e fica registrado no atributo `interlock` do aquecedor (§5). Todos são avaliados no
nó, com os sensores dele, a cada ciclo de 1 s. **Nenhum depende da rede** e nenhum pode ser desfeito por comando
remoto.

Se mais de um estiver ativo ao mesmo tempo, `interlock` mostra o de **maior prioridade** (a primeira linha da tabela
é a mais grave). Os limites estão em `config/limites.json`; as falhas F1–F17 estão no documento 03.

| Prioridade | Valor de `interlock` | Condição (limite) | Falha | Como sai do intertravamento |
|---|---|---|---|---|
| 1 | `estop` | botão de emergência acionado (C6) | — | destravar o botão **e** rearmar no encoder |
| 2 | `smoke` | MQ-2 acima do limiar (ADC > 1800) | F4 | rearme manual no encoder (estado EMERGÊNCIA) |
| 3 | `overtemp` | câmara > 60 °C (crítico) ou > 65 °C (emergência); saída do PTC > 90 °C; eletrônica > 60 °C | F3, F4, F5, F6 | temperatura volta abaixo do limite − histerese (1 °C); em EMERGÊNCIA, só com rearme manual |
| 4 | `runaway` | PTC > 80 % por 300 s e a câmara subiu < 30 % do previsto pelo balanço de energia, com a câmara a mais de 3 °C do alvo (revisto na E6); ou T sobe > 1,5 °C em 180 s com o PTC desligado (SSR em curto: também EMERGÊNCIA; limite revisto na E6) | F7, F8 | rearme manual (indica defeito físico) |
| 5 | `sensor` | S1 e S2 sem leitura válida por > 5 s | F9 | voltar a ter um sensor válido |
| 6 | `fan` | circulação (A4) < 300 rpm com PWM > 30 % | F11 | ventilador volta a girar |
| 7 | `door` | porta da câmara aberta | F1 | fechar a porta; o aquecimento volta com rampa |
| 8 | `comms` | nenhuma mensagem da plataforma por N s (*watchdog* de comunicação) | — | voltar a receber mensagens |
| — | `none` | nenhum ativo: o PTC segue o controle | — | — |

**Figura E3-3.** A mesma tabela como fluxograma de decisão, na ordem em que o nó testa. O primeiro "sim" define o
valor de `interlock` (primeira linha da caixa) e a ação do nó; os testes abaixo dele não mudam o resultado.

```mermaid
flowchart TD
  A([início da verificação · a cada 1 s]) --> E{"Botão de emergência<br/>acionado?"}
  E -- sim --> R1["estop<br/>PTC off · A7 corta a impressora"]
  E -- não --> F{"Fumaça acima<br/>do limiar?"}
  F -- sim --> R2["smoke<br/>EMERGÊNCIA · A7 corta"]
  F -- não --> T{"Câmara > 60 °C,<br/>PTC > 90 °C ou<br/>eletrônica > 60 °C?"}
  T -- sim --> R3["overtemp<br/>exaustão 100 % · damper aberto<br/>(> 65 °C: EMERGÊNCIA)"]
  T -- não --> U{"Aquecimento ineficaz<br/>ou SSR em curto?"}
  U -- sim --> R4["runaway<br/>PTC off · rearme manual"]
  U -- não --> S{"S1 e S2<br/>inválidos?"}
  S -- sim --> R5["sensor<br/>PTC off (modo seguro)"]
  S -- não --> V{"Circulação<br/>parada?"}
  V -- sim --> R6["fan<br/>PTC off"]
  V -- não --> D{"Porta da câmara<br/>aberta?"}
  D -- sim --> R7["door<br/>PTC off · retoma com rampa"]
  D -- não --> C{"Sem mensagens da<br/>plataforma por N s?"}
  C -- sim --> R8["comms<br/>PTC off"]
  C -- não --> OK(["none<br/>controle normal (Figura E3-2)"])
```

> **Decidido na E6:** N = **60 s** (12 publicações perdidas), contado a partir do último comando recebido, armado só
> depois do primeiro comando e só com um alvo ativo. Fica bem abaixo da constante de tempo da câmara (~34 min) e não dispara por uma falha
> curta de Wi-Fi. O controlador (E7) repete o setpoint a cada ≤ 30 s. Ver `docs/simulador.md`, §3.

## 2. Sensores

| ID | Sensor | Grandeza | Faixa | Exatidão (típica) | Resolução | Interface | Local | Função no sistema |
|---|---|---|---|---|---|---|---|---|
| S1 | SHT31-D | T e UR do ar | −40–125 °C; 0–100 % UR | ±0,3 °C; ±2 % UR | 0,01 °C | I²C 0x44 | câmara, alto (~550 mm) | **medida principal** do controle |
| S2 | BME280 | T e UR do ar | −40–85 °C; 0–100 % UR | ±1 °C; ±3 % UR | 0,01 °C | I²C 0x76 | câmara, baixo (~100 mm) | **redundância diversa**: \|S1 − S2\| > 5 °C indica falha; mede a estratificação |
| S3 | SHT31-D | T e UR do CFS | idem S1 | idem S1 | idem S1 | I²C 0x45 | compartimento CFS | umidade do filamento; histerese do A9 (liga > 20 %, desliga < 17 %) |
| S4 | DS18B20 | T da saída do aquecedor | −55–125 °C | ±0,5 °C (−10–85 °C) | 0,0625 °C (12 bits, 750 ms) | 1-Wire | saída de ar do PTC | superaquecimento local antes de o ar da câmara refletir (crítico a 90 °C) |
| S5 | DS18B20 | T da eletrônica da impressora | idem S4 | idem S4 | idem S4 | 1-Wire | junto à base da Hi | protege fonte e placa (alerta a 55 °C, crítico a 60 °C) |
| S6 | MC-38 (reed), **2 unidades** | porta aberta/fechada | — | — | binário | GPIO 32 (câmara), 33 (CFS) | porta da câmara e porta do CFS | câmara: intertravamento do aquecedor e aviso de warping; CFS: aviso de umidade. Na plataforma são `porta001` e `porta002` |
| S7 | MQ-2 | gases combustíveis e fumaça | ~300–10 000 ppm | **qualitativo**: depende de T e UR e precisa de pré-aquecimento de 24–48 h | ADC 12 bits | analógica (ADC1) | teto da câmara | EMERGÊNCIA por fumaça; usado só como **limiar**, nunca como medida |
| S8 | tacômetro do ventilador | rotação | 0–~3000 rpm | ±1 pulso por janela | 2 pulsos/volta | GPIO (contador) | exaustão e circulação | confirma que o ventilador gira (< 300 rpm com PWM > 30 % = falha F11) |

**Exatidão × precisão:**
- O controle precisa de **precisão** (repetibilidade) para manter ±2 °C. O SHT31 tem ruído bem abaixo de 0,1 °C.
- A segurança precisa de **exatidão** e de **diversidade**. Por isso usa S1 e S2, de fabricantes e tecnologias diferentes.
- Um erro sistemático de 1 °C em S1 desloca o alvo, mas não compromete a segurança, porque os limites de 55, 65 e 70 °C têm folga de 5 °C ou mais.

## 3. Atuadores

| ID | Atuador | Acionamento | Saída | Função | Quem decide |
|---|---|---|---|---|---|
| A1 + A2 | PTC 200 W + SSR 25 A zero-cross | GPIO 26 | 0–100 % por ciclos (janela de 10 s) | aquecer a câmara | laço no nó, alvo vindo da plataforma; intertravamentos no nó |
| A3 | ventilador de exaustão 120 mm (4 fios) | PWM via MOSFET | 0–100 % | resfriar, renovar o ar, PLA com mínimo de 20 % | perfil (plataforma) + sobretemperatura (nó) |
| A4 | ventilador de circulação 80 mm | PWM via MOSFET | 0–100 % | homogeneizar o ar; sem ele o PTC é desligado (F11) | nó: sempre ligado com o PTC ligado |
| A5 | damper (servo MG90S) | PWM 50 Hz | fechado/aberto (0–90°) | isolar no aquecimento, ventilar no resfriamento | segue a exaustão (nó) |
| A9 | ventilador 40 mm da sílica | PWM via MOSFET | liga/desliga | secar o ar do CFS pela sílica | nó (histerese local); a plataforma pode forçar |
| A6 | 3 módulos MOSFET (IRLZ44N / D4184) | GPIO 16/17/18 | chaveiam 12 V/5 V | **interface**, não atuador: permitem ao ESP32 (3,3 V) acionar A3, A4 e A9 | — (não aparece na plataforma) |
| A7 | relé 10 A da alimentação da impressora | GPIO 27 | liga/desliga | último recurso: desliga a impressora em EMERGÊNCIA | **só o nó**; o rearme é manual, no encoder |

## 4. Proteções que não passam pelo software

| ID | Proteção | Atua em | Não depende de |
|---|---|---|---|
| P1 | KSD301 NF 70 °C em série com o PTC | ar da câmara a 70 °C | ESP32, SSR, rede |
| P2 | fusível térmico de 102 °C no corpo do PTC | PTC a 102 °C (não rearma) | KSD301 |
| P3 | fusível de 3 A no lado AC do PTC | curto-circuito | — |
| P4 | *watchdog* interno do ESP32 + *pull-down* de 10 kΩ no GPIO 26 | firmware travado; boot | rede (reinicia o ESP32 e mantém o SSR desligado até o firmware assumir) |
| C6 | botão de emergência NF com trava | ação humana | software |
| P5 | bola extintora | chama (~70–80 °C no invólucro) | energia |

Essas proteções **não aparecem na plataforma**: não têm sensor próprio. O botão de emergência é exceção: o GPIO 36
informa o estado dele. No artigo, elas entram na vista de confiança (`docs/arquitetura.md`, seção 8).

## 5. Como cada dispositivo aparece na plataforma

Cada dispositivo do IoT Agent vira **uma entidade** no Orion, no padrão da estufa simulada da Aula 8. O nó único
publica em nome de todos.

- **Tenant e chave** (decisão 0007): `fiware-service: fei`, `fiware-servicepath: /pel220`, `apikey = estufa`.
- **Carimbo do nó:** toda publicação leva `ts` (hora da leitura) → atributo `dateObserved`. Tipos, unidades e quem
  escreve cada atributo: [`modelo-de-dados.md`](modelo-de-dados.md).
- **Tópicos:**
  - medidas em `/json/estufa/<device_id>/attrs`;
  - comandos em `/estufa/<device_id>/cmd`;
  - respostas em `/json/estufa/<device_id>/cmdexe`.
- **Atributo estático comum:** `refEnclosure` → `urn:ngsi-ld:Enclosure:001`.

| device_id | Entidade | Componentes | Medidas (`object_id` → atributo) | Comandos |
|---|---|---|---|---|
| `camara001` | `urn:ngsi-ld:ChamberSensor:001` | S1 | `t` → `temperature`, `h` → `relativeHumidity` | — |
| `camara002` | `urn:ngsi-ld:ChamberSensor:002` | S2 | `t` → `temperature`, `h` → `relativeHumidity` | — |
| `cfs001` | `urn:ngsi-ld:FilamentBoxSensor:001` | S3 | `t` → `temperature`, `h` → `relativeHumidity` | — |
| `eletr001` | `urn:ngsi-ld:ElectronicsSensor:001` | S5 | `t` → `temperature` | — |
| `porta001` | `urn:ngsi-ld:DoorSensor:001` (câmara) | S6 | `s` → `doorState` (`open`/`closed`) | — |
| `porta002` | `urn:ngsi-ld:DoorSensor:002` (CFS) | S6 | `s` → `doorState` | — |
| `fumaca001` | `urn:ngsi-ld:SmokeSensor:001` | S7 | `g` → `smokeLevel` (% do ADC), `a` → `smokeAlarm` (bool) | — |
| `aquec001` | `urn:ngsi-ld:Heater:001` | A1, A2, S4 | `p` → `heaterPower` (%), `t` → `outletTemperature`, `i` → `interlock` (`none`, `estop`, `smoke`, `overtemp`, `runaway`, `sensor`, `fan`, `door`, `comms`: ver §1.4), `a` → `activeSetpoint` (alvo em uso) | `setpoint` (°C; 0 = desligado) |
| `exaust001` | `urn:ngsi-ld:Fan:001` (exaustão) | A3, S8 | `v` → `speed` (%), `r` → `rpm` | `setSpeed` (%; mínimo do perfil) |
| `circ001` | `urn:ngsi-ld:Fan:002` (circulação) | A4, S8 | `v` → `speed`, `r` → `rpm` | — (automático no nó) |
| `silica001` | `urn:ngsi-ld:Fan:003` (sílica A9) | A9 | `s` → `state` (`on`/`off`), `m` → `controlMode` (`auto`/`manual`) | `on`, `off`, `auto` |
| `damper001` | `urn:ngsi-ld:Damper:001` | A5 | `o` → `position` (0 = fechado, 100 = aberto) | — (segue a exaustão) |
| `rele001` | `urn:ngsi-ld:PowerRelay:001` | A7, C6 | `s` → `relayState` (`on`/`tripped`), `e` → `emergencyStop` (bool) | **nenhum**: a plataforma não desliga nem religa a impressora |

**O que fica fora do IoT Agent:** a entidade `urn:ngsi-ld:Enclosure:001` (a estufa) é criada direto no Orion, como a
`Greenhouse:001` da Aula 8. Os atributos dela (`material`, `targetTemperature`, `mode` da máquina de estados,
`taskDeadline`) são escritos pelo **controlador**. Tipos, unidades (`unitCode`), quem cria, atualiza e apaga cada
entidade: E4.

### 5.1 O caminho de uma medida e de um comando

**Figura E3-4.** Um ciclo completo: a medida sobe do nó ao Orion; o controlador decide o alvo e o comando desce até o
nó. O segundo comando mostra o caso em que o nó **recusa** porque a porta está aberta: a plataforma fica sabendo,
mas não consegue forçar.

```mermaid
sequenceDiagram
  autonumber
  participant N as Nó (ESP32 ou simulador)
  participant M as Mosquitto
  participant A as IoT Agent JSON
  participant O as Orion
  participant C as Controlador

  N->>M: publica /json/estufa/camara001/attrs {"t":47.8,"h":21}
  M->>A: entrega (assinatura do tópico)
  A->>O: atualiza ChamberSensor:001 (temperature, relativeHumidity)
  O-->>C: notificação (assinatura)
  C->>C: perfil ABS: alvo 50 °C
  C->>O: comando setpoint = 50 em Heater:001
  O->>A: encaminha o comando (registro do dispositivo)
  A->>M: publica /estufa/aquec001/cmd {"setpoint":50}
  M->>N: entrega
  N->>N: valida (40 ≤ 50 ≤ 52) e guarda o alvo
  N->>M: /json/estufa/aquec001/cmdexe {"setpoint":"OK - alvo 50"}
  M->>A: entrega
  A->>O: setpoint_status = OK · setpoint_info = OK - alvo 50
  Note over N: porta aberta → interlock = door, PTC = 0 %
  C->>O: comando setpoint = 50 (de novo)
  O->>A: encaminha
  A->>M: /estufa/aquec001/cmd
  M->>N: entrega
  N->>M: cmdexe {"setpoint":"RECUSADO - interlock door"}
  M->>A: entrega
  A->>O: setpoint_status = OK (chegou) · setpoint_info = RECUSADO - interlock door
```

**Exemplos de mensagem** (formato do IoT Agent JSON da Aula 7; chave `estufa`, decisão 0007):

| Sentido | Tópico | Carga (JSON) | O que significa |
|---|---|---|---|
| nó → plataforma | `/json/estufa/camara001/attrs` | `{"t": 47.8, "h": 21.0, "ts": "2026-12-10T14:30:05.000Z"}` | câmara a 47,8 °C e 21 % UR (S1) |
| nó → plataforma | `/json/estufa/aquec001/attrs` | `{"p": 62, "t": 71.4, "i": "none", "a": 50, "ts": "…"}` | PTC a 62 %, saída a 71,4 °C, sem intertravamento, alvo em uso 50 °C |
| nó → plataforma | `/json/estufa/porta001/attrs` | `{"s": "open"}` | porta da câmara aberta |
| plataforma → nó | `/estufa/aquec001/cmd` | `{"setpoint": 50}` | pede 50 °C na câmara |
| nó → plataforma | `/json/estufa/aquec001/cmdexe` | `{"setpoint": "OK - alvo 50"}` | alvo aceito; vai para `setpoint_info` |
| nó → plataforma | `/json/estufa/aquec001/cmdexe` | `{"setpoint": "RECUSADO - interlock door"}` | alvo recusado pelo intertravamento; `setpoint_status` fica `OK` (a mensagem chegou) e o motivo fica em `setpoint_info` |

**Por que estas escolhas**
- **Comandos só onde a plataforma pode mandar.** O relé da impressora e o rearme da emergência **não** têm comando
  remoto (decisão 0002). Isso fecha uma porta para ataques (E12).
- **O aquecedor recebe um alvo, não "liga/desliga".** O laço de potência roda no nó (decisão 0006). O nó informa em
  `interlock` por que está recusando aquecer.
- **Dois sensores de câmara, duas entidades.** A divergência entre eles é um dado útil no painel e no gêmeo (falha
  de sensor e estratificação).

## 6. Real × simulado

No projeto, o contêiner `estufa-simulada` faz o papel do nó e da física (decisão 0005).

| Dispositivo | No projeto | Modelo de erro no simulador | Falhas injetáveis |
|---|---|---|---|
| S1, S2, S3 | simulados (verdade do modelo + erro) | ruído gaussiano (S1/S3 σ = 0,1 °C e 1 % UR; S2 σ = 0,3 °C e 2 % UR); erro sistemático por sensor | travado, pico, deriva lenta, desconectado (sem leitura) |
| S4, S5 | simulados | ruído σ = 0,1 °C + quantização de 0,0625 °C | travado, desconectado |
| S6 | simulado (botão na página do simulador) | trepidação de alguns ms ao mudar | porta mal fechada (abre sozinha) |
| S7 | simulado (nível 0–100 %) | linha de base que varia com T e UR | pico (fumaça), sensor frio (sem pré-aquecimento) |
| S8 | simulado a partir do PWM | rpm proporcional ao PWM + ruído | ventilador travado (0 rpm) |
| A1/A2 | simulado (potência entra no modelo térmico) | atraso de aquecimento do PTC | **SSR em curto** (aquece sem comando), PTC queimado (não aquece) |
| A3, A4, A5, A9 | simulados | — | travado, defeito (gira mas não move ar) |
| A7, C6 | simulados | — | botão de emergência acionado |
| P1, P2, P3, P5 | **só no modelo** (o KSD301 abre o circuito a 70 °C) | — | — |
| C2, C3, C4, C5 | **fora do projeto** (interface local física) | — | — |
| ESP32 | **substituído** pelo contêiner, com o mesmo contrato MQTT | — | nó desconectado (para de publicar) |

**Parâmetros físicos do simulador** (fonte: `docs/01-estrutura.md`, decisão 0001, `config/limites.json`):
- UA = 5,8 W/K, C = 12 000 J/K;
- PTC 200 W;
- mesa por material (60/80/100 °C) com k ≈ 1,1 W/K;
- sala de 18, 25 ou 30 °C.

O que **não** é simulado:
- a estratificação real: o modelo é de nó único, e S2 lê o mesmo ar com outro erro;
- o efeito da temperatura no ABS (warping): fora do escopo, ver a seção 1.8 da arquitetura.

## 7. Para conferir

- [ ] Exatidões e faixas nas folhas de dados (SHT31, BME280, DS18B20, MQ-2) antes de citar no artigo.
- [ ] Nível lógico do módulo MQ-2 (5 V) e o divisor para o ADC de 3,3 V.
- [ ] Plano de pinos contra os pinos de *strapping* do ESP32 numa montagem real.
- [ ] Nomes dos atributos contra os Smart Data Models da FIWARE (E4).
- [ ] Valor de N do *watchdog* de comunicação (proposta: 60 s), a decidir na E6.
- [ ] Conferir na E5 que a resposta `RECUSADO - <motivo>` chega em `setpoint_info` (o padrão `OK - …` da Aula 8 funciona; o Orion recusa `< > " ' = ; ( )` no texto).
- [ ] Para o artigo: exportar as Figuras E3-1a a E3-4 como imagem (PNG ou PDF) na E14.
