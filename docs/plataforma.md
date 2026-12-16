# Plataforma em Docker (E5)

> Etapa E5 do roteiro. Arquivos: `plataforma/docker-compose.yml`, `plataforma/.env.example`,
> `plataforma/mosquitto/mosquitto.conf`, `plataforma/provisionador/` e `plataforma/postman/`.
> Decisões: 0003 (FIWARE), 0004 (histórico, revista nesta etapa), 0007 (tenant e chave).

## 0. Para quem vai escrever o artigo

**Resumo em prosa.** A plataforma é um conjunto de cinco contêineres descritos num único arquivo, o
`docker-compose.yml`. O **MongoDB** guarda os dados; o **Orion** guarda o estado atual de cada entidade da estufa; o
**Mosquitto** é o carteiro das mensagens MQTT; e o **IoT Agent** traduz o que o nó publica no MQTT para o formato do
Orion, e os comandos do Orion de volta para o MQTT. O quinto contêiner, o **provisionador**, roda uma vez na partida:
cadastra a estufa no Orion e os 13 dispositivos no IoT Agent, e sai. Um único comando (`docker compose up -d
--wait`) sobe tudo na ordem certa e só devolve o terminal quando cada serviço está respondendo. Os dados ficam em
volumes do Docker: parar e subir de novo **não apaga nada** ("Orion definitivo"). A etapa foi validada com uma medida
publicada à mão, que chegou ao Orion com unidade e os dois carimbos de tempo, e com um comando de setpoint que fez o
caminho completo de ida e volta, inclusive o caso de recusa.

**Glossário.**

| Termo | Significado |
|---|---|
| contêiner | um programa empacotado com tudo de que precisa; roda igual em qualquer computador com Docker |
| Docker Compose | descreve vários contêineres num arquivo e os sobe juntos (`docker compose up`) |
| imagem | o "molde" de um contêiner, com versão fixa (ex.: `quay.io/fiware/orion:4.1.0`) |
| volume | pasta guardada pelo Docker fora do contêiner; sobrevive quando o contêiner é recriado |
| healthcheck | teste que o Docker repete para saber se o serviço já está respondendo |
| porta publicada | `127.0.0.1:1026:1026` = a porta 1026 do contêiner aparece na 1026 do PC, só para o próprio PC |
| provisionar | cadastrar antes, no IoT Agent, quem é cada dispositivo e como traduzir suas mensagens |
| grupo de serviço | cadastro da chave (`apikey`) no IoT Agent; todos os dispositivos da estufa usam `estufa` |
| tenant | o par de cabeçalhos `fiware-service: fei` e `fiware-servicepath: /pel220`, que separa os dados deste projeto |

## 1. Os contêineres

**Figura E5-1.** Os cinco contêineres da plataforma, as portas que aparecem no computador e os volumes onde os dados
ficam guardados (o volume está escrito dentro da caixa do serviço que o usa). Setas cheias são o caminho dos dados; as
tracejadas são o provisionador, que roda só na partida. As
portas ficam presas em `127.0.0.1`: só este computador as enxerga, até o ESP32 real precisar (variável `BIND`).

```mermaid
flowchart LR
    subgraph PC["Computador (127.0.0.1)"]
        direction TB
        no["Nó da estufa<br/>(simulado na E6;<br/>ESP32 depois)"]
        mqttx["MQTTX"]
        post["Postman"]
    end
    subgraph DK["Docker: projeto estufa"]
        direction LR
        mos["mosquitto :1883<br/>volume mosquitto-data"]
        iota["iot-agent :4041"]
        ori["orion :1026"]
        mon[("mongo-db :27017<br/>volume mongo-db")]
        prov["provisionador<br/>(roda e sai)"]
    end
    no -- "MQTT" --> mos
    mqttx -- "MQTT" --> mos
    mos <-- "MQTT" --> iota
    iota <-- "NGSI v2" --> ori
    post -- "HTTP" --> ori
    ori --> mon
    iota --> mon
    prov -.-> iota
    prov -.-> ori
```

| Serviço | Imagem (versão fixa) | Porta no PC | O que guarda |
|---|---|---|---|
| `mongo-db` | `mongo:6.0` | 27017 | as entidades do Orion e o cadastro do IoT Agent (volume `estufa_mongo-db`) |
| `orion` | `quay.io/fiware/orion:4.1.0` | 1026 | nada próprio: usa o MongoDB |
| `mosquitto` | `eclipse-mosquitto:2.0.18` | 1883 | mensagens retidas (volume `estufa_mosquitto-data`) |
| `iot-agent` | `quay.io/fiware/iotagent-json:3.7.0-distroless` | 4041 | usa o MongoDB (banco `iotagentjson`) |
| `provisionador` | construído de `plataforma/provisionador/` (Python 3.12, só biblioteca padrão) | — | nada: lê `dispositivos.json` |

O MySQL do histórico (decisão 0004) e o Cygnus entram na E8; o Grafana na E9.

## 2. A ordem de partida

**Figura E5-2.** O que acontece em `docker compose up -d --wait`. Cada serviço só começa depois que aquele de que ele
depende passa no healthcheck. O provisionador cadastra o que falta e sai com código 0; o comando só devolve o terminal
quando tudo está pronto (cerca de 35 s, com as imagens já baixadas).

```mermaid
flowchart LR
    a["mongo-db<br/>e mosquitto<br/>sobem"] --> b{"respondem<br/>ao healthcheck?"}
    b -- "sim" --> c["orion sobe"]
    c --> d{"GET /version<br/>responde?"}
    d -- "sim" --> e["iot-agent sobe"]
    e --> f["provisionador"]
    f --> g{"já existe?"}
    g -- "não" --> h["cria estufa,<br/>grupo e<br/>13 dispositivos"]
    g -- "sim" --> i["mantém<br/>(não apaga)"]
    h --> j["sai com 0:<br/>o nó pode publicar"]
    i --> j
```

**Por que um provisionador automático.** Se o nó publicar antes de o dispositivo estar cadastrado, o IoT Agent cria
uma entidade genérica `Thing:<id>` com os nomes curtos (`t`, `h`), e o modelo de dados se perde (Aula 6). Com o
provisionador dentro do Compose, a ordem certa deixa de depender de quem opera. Ele **nunca apaga** nem sobrescreve:
pode rodar quantas vezes for preciso.

## 3. Como subir, parar e conferir

```
cd plataforma
cp .env.example .env              (PowerShell: Copy-Item .env.example .env)
docker compose up -d --wait       sobe tudo e espera ficar pronto
docker logs estufa-provisionador  mostra o que foi criado ou mantido
docker compose stop               para (os dados ficam)
docker compose down               remove os contêineres (os dados ficam nos volumes)
docker compose down -v            APAGA os volumes: só para começar do zero
```

A coleção `plataforma/postman/estufa-e5.postman_collection.json` (10 requisições) repete os passos 5.1 a 5.6 no
Postman, com testes automáticos. Ela é gerada por `python plataforma/provisionador/provisionar.py --postman
plataforma/postman/estufa-e5.postman_collection.json` e importada pelo menu *Import* do Postman.

**Testes e Orion definitivo.** O teste do modelo de dados (E4, `testar_modelo.py`) cria e apaga entidades com os
mesmos ids da estufa. Por isso ele passou a rodar no caminho `/teste_modelo`, separado do `/pel220` da plataforma. O
Orion não aceita hífen no caminho de serviço: só letras, números e `_`.

## 4. Resultado (09/12/2026)

| Passo | O que foi feito | Resultado |
|---|---|---|
| 5.1–5.3 | `docker compose up -d --wait` | 5 contêineres prontos em 34 s; provisionador: estufa, grupo e 13 dispositivos criados |
| 5.5 medida | publicado `{"t": 47.8, "h": 21, "ts": "…"}` em `/json/estufa/camara001/attrs` | `ChamberSensor:001` com `temperature` 47.8 (Number, `unitCode` CEL), `relativeHumidity` 21 (P1), `dateObserved` = `ts` do nó, `TimeInstant` da chegada, `refEnclosure`, `deviceModel`, `placement`; nenhuma `Thing` |
| 5.6 comando | `PATCH` `setpoint` = 50 no `Heater:001` | Orion respondeu **204**; no tópico `/estufa/aquec001/cmd` saiu `{"setpoint":50}`; `setpoint_status` = PENDING até o `cmdexe` |
| 5.6 confirmação | publicado `{"setpoint":"OK - alvo 50"}` em `cmdexe` | `setpoint_status` OK, `setpoint_info` "OK - alvo 50", `activeSetpoint` 50 |
| 5.6 recusa | setpoint = 60 e resposta `"RECUSADO - interlock door"` | `setpoint_status` continua **OK** (a mensagem chegou); a recusa aparece só em `setpoint_info`, como previsto na E3 |
| persistência | `docker compose down` e `up` de novo | medida e comando continuam no Orion; o provisionador só respondeu "mantido" |

**O que se aprendeu nesta etapa (útil para o artigo):**
- **O `204` não confirma nada.** Ele só diz que o Orion aceitou o pedido; quem confirma é o `cmdexe` do nó.
- **Uma entidade só aparece no Orion na primeira medida.** O IoT Agent 3.7 não cria a entidade quando o dispositivo é
  provisionado. Depois do provisionamento existem só a estufa e as entidades que já publicaram ou receberam comando.
  Uma consulta "todos os sensores" antes da primeira medida volta incompleta; o simulador (E6) publica logo na partida.
- **No Git Bash do Windows, um tópico que começa com `/` vira caminho de arquivo** (`/json/...` passa a
  `C:/Program Files/Git/json/...`) antes de chegar ao `mosquitto_pub`. A medida simplesmente não chega, sem erro. Use
  `MSYS_NO_PATHCONV=1`, o PowerShell ou o MQTTX.
- O IoT Agent registra a cada 5 s uma tentativa de conexão AMQP (`ECONNREFUSED 127.0.0.1:5672`). É inofensivo: o
  transporte usado é o MQTT.

## 5. A conferir depois

- Na E6: o simulador publica na partida, para todas as entidades existirem desde o começo.
- **E13:** a partida foi testada num clone limpo, em volumes vazios (`docs/reprodutibilidade.md`, decisão 0008):
  28 s, 15 entidades, nenhuma `Thing:`. Desde então as imagens têm versão exata e as quatro do projeto, `pull_policy:
  build`; mudança no código entra sem `--build`.
- Na E8: o Cygnus e o MySQL entram neste arquivo (decisão 0004); a subscrição passa a ser criada pelo
  provisionador.
- ~~Na E12: usuário, senha e ACL no Mosquitto~~ **feito na E12** (`docs/modelo-ameacas.md` §4). Desde então, para
  repetir o passo 5.5 no MQTTX, conecte com usuário e senha do `.env`: `no-estufa` (`MQTT_SENHA_NO`) para publicar a
  medida e o `cmdexe`, `observador` (`MQTT_SENHA_OBSERVADOR`) para só ler. Sem senha, o broker responde "não
  autorizado". O `BIND=0.0.0.0` continua só para quando o ESP32 real entrar, e aí com TLS (risco T3).
