# Modelo de dados NGSI — entidades, atributos e quem escreve o quê

> Etapa E4 (marco da Aula 7). Define como a estufa aparece no Orion: as entidades, os atributos com tipo, unidade e
> origem, quem cria, atualiza e apaga cada uma, os comandos, as consultas e as subscrições. Os JSON de exemplo e o
> teste estão em `plataforma/modelo-de-dados/`. As escolhas de nomes e de tenant estão na decisão
> [0007](decisoes/0007-modelo-de-dados-e-tenant.md).
>
> **Para quem vai escrever:** alimenta a Seção IV do artigo (modelo de dados). As Figuras E4-1 a E4-3 podem ir para
> o artigo ou para os slides 6 e 8. O §0 já está em prosa.

## 0. Resumo (texto-base para o artigo)

O estado da estufa fica no Orion Context Broker em formato NGSI v2, com 15 entidades de 11 tipos:
- uma entidade `Enclosure` representa a estufa e guarda o que foi decidido para ela: material, temperatura-alvo,
  estado da máquina de estados e prazo da tarefa;
- treze entidades representam os dispositivos do nó (sensores e atuadores), uma por dispositivo do IoT Agent, todas
  ligadas à estufa pelo relacionamento `refEnclosure`;
- uma entidade `EnclosureTwin` guarda o que o gêmeo digital calcula: previsão da temperatura e tempo até o alvo.

Cada atributo tem um único responsável pela escrita: o nó (pelo IoT Agent), o controlador ou o gêmeo. Isso evita que
dois componentes disputem o mesmo valor.

Todo número leva a unidade no metadado `unitCode` (código UN/CEFACT). Toda medida leva dois carimbos de tempo:
- `dateObserved`: quando o nó mediu;
- `TimeInstant`: quando a plataforma recebeu.

A diferença entre os dois é a latência medida no experimento X1. Os nomes seguem os Smart Data Models da FIWARE onde
eles existem (`temperature`, `relativeHumidity`, `dateObserved`). Os exemplos de cada tipo foram enviados ao Orion
4.1.0 e lidos de volta sem diferença de tipo ou valor.

## 1. Convenções

| Item | Valor | Por quê |
|---|---|---|
| Tenant | `fiware-service: fei` · `fiware-servicepath: /pel220` | o mesmo da disciplina: reaproveita coleções, subscrições e consultas (decisão 0007) |
| Chave dos tópicos | `apikey = estufa` → `/json/estufa/<device_id>/attrs` | não colide com a estufa da Aula 8 (`pel220`) |
| Ids | `urn:ngsi-ld:<Tipo>:<nnn>` | padrão NGSI-LD, conferido pelo teste da §6.7 da Aula 6 |
| Nomes | inglês, camelCase; Smart Data Models quando existem | a banca e a documentação FIWARE usam esses nomes |
| Formato | NGSI v2 **normalizado** (cada atributo com `type`, `value`, `metadata`) | o Cygnus grava o normalizado; o controlador lê `keyValues` |
| Unidades | metadado `unitCode` (UN/CEFACT): `CEL` °C · `P1` % · `RPM` rpm · `SEC` s | a unidade viaja com o dado, e o painel não precisa adivinhar |
| Texto | sem `< > " ' = ; ( )` | o Orion recusa esses caracteres (Aula 8) |

**Origem de cada atributo** (coluna "Origem" das tabelas):
- **medido**: vem do nó pelo IoT Agent, a cada 5 s;
- **estático**: fixado no provisionamento do dispositivo;
- **comando**: escrito pelo controlador e levado ao nó pelo IoT Agent;
- **calculado**: escrito pelo controlador ou pelo gêmeo a partir de outros dados;
- **configuração**: escolhido pelo usuário ao iniciar uma tarefa.

## 2. As entidades

**Figura E4-1.** Os 11 tipos (15 entidades). As setas saem da estufa para o que pertence a ela; no Orion, quem guarda a
ligação é cada entidade filha, no atributo `refEnclosure` (como `refGreenhouse` na Aula 8).
Cada caixa traz o tipo em negrito, as instâncias (`:001`, `:002`…) e os atributos principais com a unidade. O título
de cada grupo diz quem escreve nele.

```mermaid
flowchart TB
  subgraph SEN["Sensores · escritos pelo IoT Agent (medido)"]
    direction LR
    CS["<b>ChamberSensor</b> :001 alto · :002 baixo<br/>temperature °C · relativeHumidity %"]
    FB["<b>FilamentBoxSensor</b> :001<br/>temperature °C · relativeHumidity %"]
    EL["<b>ElectronicsSensor</b> :001<br/>temperature °C"]
    DS["<b>DoorSensor</b> :001 câmara · :002 CFS<br/>doorState open/closed"]
    SM["<b>SmokeSensor</b> :001<br/>smokeLevel % · smokeAlarm"]
  end
  subgraph ATU["Atuadores · medidas pelo IoT Agent, comandos pelo controlador"]
    direction LR
    HE["<b>Heater</b> :001<br/>heaterPower % · outletTemperature °C<br/>interlock · activeSetpoint °C<br/>⇦ comando setpoint"]
    FA["<b>Fan</b> :001 exaustão · :002 circulação · :003 sílica<br/>speed % · rpm · state<br/>⇦ comandos setSpeed (001), on/off/auto (003)"]
    DA["<b>Damper</b> :001<br/>position %"]
    PR["<b>PowerRelay</b> :001<br/>relayState · emergencyStop<br/>sem comando remoto"]
  end
  EN["<b>Enclosure</b> :001<br/>material · mode<br/>targetTemperature °C · bedTemperature °C<br/>chamberTemperature °C · taskDeadline<br/><i>escrita pelo controlador e pelo usuário</i>"]
  TW["<b>EnclosureTwin</b> :001<br/>mirrorTemperature · predictedTemperature °C<br/>timeToTarget s · modelError °C<br/><i>escrita pelo gêmeo</i>"]
  EN -- "1 : 5 tipos (7 entidades)" --> SEN
  EN -- "1 : 4 tipos (6 entidades)" --> ATU
  EN -- "1 : 1" --> TW
```

### 2.1 A estufa — `urn:ngsi-ld:Enclosure:001` (tipo `Enclosure`)

Criada direto no Orion pelo provisionador (não é dispositivo do IoT Agent), como a `Greenhouse:001` da Aula 8.

| Atributo | Tipo NGSI | Unidade | Origem | Quem escreve | Exemplo |
|---|---|---|---|---|---|
| `name` | Text | — | estático | provisionador | `Estufa da Creality Hi` |
| `printerModel` | Text | — | estático | provisionador | `Creality Hi + CFS` |
| `material` | Text | — | configuração | usuário, ao iniciar a tarefa | `ABS` (`PLA`, `PETG`) |
| `mode` | Text | — | calculado | controlador | `HEATING` (ver §2.4) |
| `targetTemperature` | Number | CEL | calculado | controlador (perfil + ajuste) | `50` |
| `bedTemperature` | Number | CEL | configuração | controlador, a partir do perfil (decisão 0001) | `100` |
| `chamberTemperature` | Number | CEL | calculado | controlador: média das leituras válidas de S1 e S2 (o nó, para a segurança, usa a maior) | `47.8` |
| `taskDeadline` | DateTime | — | configuração | controlador, a partir da duração da tarefa | `2026-12-10T18:30:00Z` |
| `printConfirmed` | Boolean | — | configuração | usuário confirma que a impressão começou | `false` |
| `dateModified` | DateTime | — | calculado | controlador | — |

### 2.2 Os dispositivos (criados pelo IoT Agent)

Todos têm os **atributos estáticos** do provisionamento:
- `refEnclosure` (Relationship) → `urn:ngsi-ld:Enclosure:001`;
- `deviceModel` (Text), por exemplo `SHT31-D`;
- `placement` (Text), por exemplo `camara, alto`.

Todos têm também os dois carimbos de tempo:
- `dateObserved`, enviado pelo nó (`ts`);
- `TimeInstant`, acrescentado pelo IoT Agent.

| Entidade | `device_id` | Atributo (`object_id`) | Tipo NGSI | Unidade | Origem |
|---|---|---|---|---|---|
| `ChamberSensor:001` (S1, alto) e `:002` (S2, baixo) | `camara001`, `camara002` | `temperature` (`t`) | Number | CEL | medido |
| | | `relativeHumidity` (`h`) | Number | P1 | medido |
| `FilamentBoxSensor:001` (S3) | `cfs001` | `temperature` (`t`), `relativeHumidity` (`h`) | Number | CEL, P1 | medido |
| `ElectronicsSensor:001` (S5) | `eletr001` | `temperature` (`t`) | Number | CEL | medido |
| `DoorSensor:001` (câmara) e `:002` (CFS) | `porta001`, `porta002` | `doorState` (`s`) | Text | `open` / `closed` | medido |
| `SmokeSensor:001` (S7) | `fumaca001` | `smokeLevel` (`g`) | Number | P1 (da escala do ADC) | medido |
| | | `smokeAlarm` (`a`) | Boolean | — | medido |
| `Heater:001` (A1+A2, S4) | `aquec001` | `heaterPower` (`p`) | Number | P1 | medido |
| | | `outletTemperature` (`t`) | Number | CEL | medido |
| | | `interlock` (`i`) | Text | ver `dispositivos.md` §1.4 | medido |
| | | `activeSetpoint` (`a`): o alvo que o nó está usando | Number | CEL | medido |
| | | **comando** `setpoint` | command | CEL | comando |
| `Fan:001` (A3, exaustão) | `exaust001` | `speed` (`v`), `rpm` (`r`) | Number | P1, RPM | medido |
| | | **comando** `setSpeed` (não `speed`: o nome do comando não pode repetir um atributo medido) | command | P1 | comando |
| `Fan:002` (A4, circulação) | `circ001` | `speed` (`v`), `rpm` (`r`) | Number | P1, RPM | medido |
| `Fan:003` (A9, sílica) | `silica001` | `state` (`s`): `on` / `off`; `controlMode` (`m`): `auto` / `manual` | Text | — | medido |
| | | **comandos** `on`, `off`, `auto` | command | — | comando |
| `Damper:001` (A5) | `damper001` | `position` (`o`): 0 fechado, 100 aberto | Number | P1 | medido |
| `PowerRelay:001` (A7, C6) | `rele001` | `relayState` (`s`): `on` / `tripped` | Text | — | medido |
| | | `emergencyStop` (`e`) | Boolean | — | medido |

Os três ventiladores são do mesmo tipo `Fan` e se distinguem pelo atributo estático `fanRole`: `exhaust`,
`circulation` e `desiccant`. Assim, uma consulta `type=Fan` traz os três, e um filtro `q=fanRole==exhaust` traz um só.

### 2.3 O gêmeo — `urn:ngsi-ld:EnclosureTwin:001` (tipo `EnclosureTwin`)

**Forma final (E10).** Fica numa entidade própria para que o gêmeo nunca escreva na entidade da estufa: cada
componente tem a sua. O serviço `gemeo` a cria no primeiro cálculo (*upsert*) e a atualiza a cada 5 s
(`docs/gemeo-digital.md`).

| Atributo | Tipo NGSI | Unidade | Significado |
|---|---|---|---|
| `refEnclosure` | Relationship | — | a estufa que ele espelha |
| `mirrorTemperature` | Number | CEL | o **espelho**: o modelo com as entradas medidas, sem correção pela medida |
| `mirrorError` | Number | CEL | espelho − medida (média de S1 e S2): a validação contínua |
| `predictedTemperature` | Number | CEL | temperatura prevista da câmara no horizonte, com a lei de controle do nó |
| `predictionHorizon` | Number | SEC | o horizonte da previsão (600 s) |
| `timeToTarget` | Number | SEC | tempo previsto até o alvo − 2 °C (H2); 0 se já chegou; −1 sem alvo ou inalcançável em 3 h |
| `modelError` | Number | CEL | previsão feita um horizonte atrás − medida de agora |
| `ambientTemperature` | Number | CEL | temperatura da sala que o modelo está usando (estimada em IDLE) |
| `syncAge` | Number | SEC | idade, no gêmeo, da última medida da câmara (agora − `dateObserved`) |
| `dateObserved` | DateTime | — | quando o gêmeo fez o cálculo |

### 2.4 Valores de `mode` (a máquina de estados)

Os nomes vêm do documento 03, traduzidos para inglês porque são valores na plataforma.

| `mode` | Estado (doc 03) | `mode` | Estado (doc 03) |
|---|---|---|---|
| `STARTING` | INICIALIZANDO | `COOLING` | RESFRIANDO |
| `IDLE` | OCIOSO | `ALERT` | ALERTA |
| `HEATING` | AQUECENDO | `CRITICAL` | CRÍTICO |
| `STABLE` | ESTÁVEL | `EMERGENCY` | EMERGÊNCIA (travado) |
| `PRINTING` | IMPRIMINDO (subestado de ESTÁVEL) | `SAFE_MODE` | MODO_SEGURO |
| `DOOR_OPEN` | PORTA_ABERTA | | |

## 3. Os carimbos de tempo

**Figura E4-2.** Os três relógios de uma medida. A latência do experimento X1 é `TimeInstant − dateObserved`
(do nó até a plataforma). O atraso até o controlador agir é medido à parte, no log do controlador.

```mermaid
sequenceDiagram
  participant N as Nó
  participant A as IoT Agent
  participant O as Orion
  participant C as Controlador
  N->>N: mede S1 → dateObserved = 14:30:05.000
  N->>A: MQTT {"t":47.8,"h":21,"ts":"…05.000Z"}
  A->>A: TimeInstant = 14:30:05.120 (chegada)
  A->>O: atualiza ChamberSensor:001
  O-->>C: notificação → o controlador registra a hora de chegada
  Note over N,A: latência X1 = TimeInstant − dateObserved = 120 ms
```

| Carimbo | Quem põe | Onde fica | Para quê |
|---|---|---|---|
| `dateObserved` | o nó, na hora da leitura | atributo DateTime | tempo do processo (o artigo pede que seja distinto do de chegada) |
| `TimeInstant` | o IoT Agent (`IOTA_TIMESTAMP=true`) | atributo e metadado de cada atributo | tempo de chegada; eixo de tempo no Grafana |
| `recvTime` | o Cygnus, ao gravar | coluna no MySQL | auditoria do histórico |

**Limitação:** a latência só vale se os relógios do nó e do IoT Agent forem os mesmos. No simulador eles são o mesmo
relógio do computador; no ESP32 real exigiria NTP.

## 4. Ciclo de vida: quem cria, atualiza e apaga

**Figura E4-3.** A ordem em que as entidades nascem e morrem. O ponto crítico é **provisionar antes de publicar**: uma
medida que chega antes do provisionamento cria uma entidade `Thing:<device_id>` com o tipo errado.

```mermaid
flowchart TD
  UP(["docker compose up -d --wait"]) --> PV["Provisionador (contêiner, roda uma vez)"]
  PV --> P1["1 · POST Orion: Enclosure:001<br/>(material, mode = IDLE)"]
  P1 --> P2["2 · POST IoT Agent: grupo de serviço<br/>(apikey estufa, fei, /pel220)"]
  P2 --> P3["3 · POST IoT Agent: 13 dispositivos<br/>(atributos, estáticos, comandos)"]
  P3 --> P4["4 · POST Orion: subscrições<br/>(controlador e Cygnus)"]
  P4 --> NO["Nó começa a publicar"]
  NO --> CR["1ª medida de cada dispositivo:<br/>o IoT Agent cria a entidade no Orion"]
  CR --> LOOP["Operação: o nó atualiza as medidas a cada 5 s;<br/>o controlador atualiza a Enclosure e manda comandos;<br/>o gêmeo atualiza a EnclosureTwin"]
  LOOP --> FIM(["Limpeza (fim do ensaio)"])
  FIM --> D1["DELETE subscrições"]
  D1 --> D2["DELETE dispositivos no IoT Agent"]
  D2 --> D3["DELETE entidades no Orion<br/>(apagar o dispositivo não apaga a entidade)"]
  D3 --> D4["DELETE Thing:* que tenham surgido"]
```

| Entidade | Cria | Atualiza | Apaga |
|---|---|---|---|
| `Enclosure:001` | provisionador (POST no Orion) | controlador: `mode`, `targetTemperature`, `chamberTemperature`, `taskDeadline`; usuário: `material`, `printConfirmed`, pela página do controlador, que grava na entidade (decidido na E7) | limpeza |
| 13 dispositivos | IoT Agent, na 1ª medida, depois do provisionamento | IoT Agent (medidas a cada 5 s; `<comando>_status` e `_info`) | limpeza: o dispositivo no IoT Agent **e** a entidade no Orion |
| `EnclosureTwin:001` | gêmeo, no primeiro cálculo (upsert) | gêmeo | limpeza |

## 5. Comandos

O controlador escreve o comando no Orion (PATCH na entidade). O IoT Agent leva o comando ao nó por
`/estufa/<device_id>/cmd`, e a resposta do nó (`cmdexe`) aparece em dois atributos criados pelo IoT Agent, como na
Aula 8:
- `<comando>_status`: `PENDING` enquanto espera; `OK` quando o nó respondeu;
- `<comando>_info`: o texto da resposta do nó.

| Entidade | Comando | Valor | Resposta do nó (`_info`) |
|---|---|---|---|
| `Heater:001` | `setpoint` | °C; 0 = desligar | `OK - alvo 50` ou `RECUSADO - interlock door` |
| `Fan:001` | `setSpeed` | 0–100 %, não abaixo do mínimo do perfil | `OK - exaustao 40` |
| `Fan:003` | `on`, `off`, `auto` | vazio | `OK - silica auto` |
| `PowerRelay:001` | **nenhum** | — | a plataforma não desliga nem religa a impressora (decisão 0002) |

**Recusa:** o nó responde, mas não obedece, quando um intertravamento está ativo. Para a plataforma, `_status` fica
`OK`, porque a mensagem chegou, e `_info` diz o motivo da recusa. O valor que vale de fato está em `activeSetpoint`.

## 6. Consultas e subscrições

**Consultas** que a aplicação usa (NGSI v2, `options=keyValues`):

| Pergunta | Consulta |
|---|---|
| Tudo o que pertence à estufa | `GET /v2/entities?q=refEnclosure==urn:ngsi-ld:Enclosure:001` |
| As duas leituras da câmara | `GET /v2/entities?type=ChamberSensor&attrs=temperature,dateObserved` |
| Alguma porta aberta? | `GET /v2/entities?type=DoorSensor&q=doorState==open` |
| O aquecedor está bloqueado? | `GET /v2/entities?type=Heater&q=interlock!=none&attrs=interlock` |
| Temperatura da câmara com unidade | `GET /v2/entities/urn:ngsi-ld:ChamberSensor:001?attrs=temperature` (normalizado: traz o `unitCode`) |
| Ventiladores parados | `GET /v2/entities?type=Fan&q=rpm<300&attrs=fanRole,speed,rpm` |

**Subscrições** (a do histórico é criada pelo provisionador, passo 4 da Figura E4-3; a do controlador e a do gêmeo, por eles mesmos na partida, decisão 0008):

| Para quem | Tipos | Dispara quando muda | Envia | Formato |
|---|---|---|---|---|
| Controlador (`controlador:5001/notify`, criada pelo controlador na partida) | ChamberSensor, DoorSensor, Heater, PowerRelay, FilamentBoxSensor, ElectronicsSensor | `temperature`, `relativeHumidity`, `doorState`, `interlock`, `heaterPower`, `activeSetpoint`, `relayState`, `emergencyStop` | os mesmos e `dateObserved` | `keyValues` |
| Cygnus (`cygnus:5050/notify`) | os 11 tipos | os atributos medidos e calculados | 29 atributos (`ATRIBUTOS_HISTORICO` em `plataforma/provisionador/provisionar.py`): as medidas (`temperature`, `relativeHumidity`, `doorState`, `heaterPower`, `outletTemperature`, `speed`, `rpm`, `state`, `position`, `smokeLevel`, `smokeAlarm`), os estados do nó (`interlock`, `activeSetpoint`, `relayState`, `emergencyStop`), a tarefa (`mode`, `targetTemperature`, `chamberTemperature`, `material`, `printConfirmed`), os 7 do gêmeo e os carimbos `dateObserved` e `TimeInstant` | normalizado, sem *throttling* (decisão 0004) |
| Gêmeo (`gemeo:5002/notify`, criada pelo gêmeo na partida) | ChamberSensor, Heater, DoorSensor, Fan, Damper, Enclosure | `temperature`, `heaterPower`, `activeSetpoint`, `doorState`, `speed`, `position`, `mode`, `targetTemperature`, `bedTemperature`, `printConfirmed` | os mesmos e `dateObserved` | `keyValues` |

## 7. Exemplos

Um JSON por tipo, no formato normalizado exato que vai ao Orion, em
[`plataforma/modelo-de-dados/`](../plataforma/modelo-de-dados/). Abaixo, o sensor da câmara:

```json
{
  "id": "urn:ngsi-ld:ChamberSensor:001",
  "type": "ChamberSensor",
  "temperature": {"type": "Number", "value": 47.8,
                  "metadata": {"unitCode": {"type": "Text", "value": "CEL"}}},
  "relativeHumidity": {"type": "Number", "value": 21.0,
                       "metadata": {"unitCode": {"type": "Text", "value": "P1"}}},
  "refEnclosure": {"type": "Relationship", "value": "urn:ngsi-ld:Enclosure:001"},
  "deviceModel": {"type": "Text", "value": "SHT31-D"},
  "placement": {"type": "Text", "value": "camara, alto"},
  "dateObserved": {"type": "DateTime", "value": "2026-12-10T14:30:05.000Z"},
  "TimeInstant": {"type": "DateTime", "value": "2026-12-10T14:30:05.120Z"}
}
```

O mesmo em `keyValues`, que é o que o controlador recebe:

```json
{"id": "urn:ngsi-ld:ChamberSensor:001", "type": "ChamberSensor", "temperature": 47.8, "relativeHumidity": 21.0,
 "refEnclosure": "urn:ngsi-ld:Enclosure:001", "deviceModel": "SHT31-D", "placement": "camara, alto",
 "dateObserved": "2026-12-10T14:30:05.000Z", "TimeInstant": "2026-12-10T14:30:05.120Z"}
```

## 8. Onde seguimos e onde divergimos dos Smart Data Models

| Ponto | Smart Data Models | Aqui | Por quê |
|---|---|---|---|
| `temperature`, `dateObserved`, `refX` | usados nos modelos de ambiente e de dispositivo | iguais | — |
| `relativeHumidity` | fração de 0 a 1 | **%**, com `unitCode` P1 | sensores, painel e limites trabalham em % (decisão 0007, alternativa C) |
| Tipo do dispositivo | `Device` genérico, com `controlledProperty` | um tipo por papel (`ChamberSensor`, `Heater`…) | consultas e subscrições por tipo, como na Aula 8 (alternativa A) |
| `Enclosure`, `Heater`, `Fan`, `Damper` | não há modelo específico | tipos próprios | não existe equivalente |

> A conferir: o nome exato de cada modelo de referência (por exemplo, `IndoorEnvironment` e `Device`) no repositório
> dos Smart Data Models, antes de citar no artigo.

## 9. Como testar

Com um Orion no ar (o da E5, ou um temporário):

```powershell
python plataforma/modelo-de-dados/testar_modelo.py
```

Para cada tipo, o script:
1. faz POST da entidade no Orion;
2. lê de volta no formato normalizado;
3. confere tipo, valor e `unitCode` de cada atributo, e o id em URN (regra da §6.7 da Aula 6).

No fim, ele consulta `q=refEnclosure==…` e apaga o que criou.

Com `--postman`, gera também a coleção
`estufa-modelo-de-dados.postman_collection.json`, com os mesmos testes, para rodar no Postman.

**Resultado (10/12/2026, Orion 4.1.0 + MongoDB 6.0):**
- **11/11 tipos aceitos e lidos de volta sem diferença**, com 80 atributos conferidos;
- a consulta por `refEnclosure` trouxe as 10 entidades que têm o relacionamento.

Um contraexemplo também foi testado: id fora de URN, número como texto (`"30"`) e booleano como texto (`"false"`).
O Orion **aceitou** a entidade (201), porque ele não valida tipos, e o script apontou os 3 erros.

## 10. Para conferir

- [ ] Se o IoT Agent JSON 3.7.0 aceita `metadata.unitCode` no provisionamento dos atributos e o repassa ao Orion (E5).
- [ ] Se o IoT Agent trata `ts` → `dateObserved` como DateTime sem converter para texto (E5).
- [x] Interface do usuário para `material` e `printConfirmed`: a página do controlador (porta 5001), que grava na `Enclosure` (E7).
- [ ] Rodar a coleção do Postman gerada (o teste foi feito pelo script Python, com as mesmas regras).
