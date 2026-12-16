# Modelo de ameaças e segurança (E12)

> Etapa E12 do roteiro. Testes em `plataforma/seguranca/`: `testar_broker.py` (a defesa, na plataforma no ar),
> `testar_falsificacao.py` (mensagens falsas × proteções locais, na bancada da E11) e `figura.py` (Figura E12-2).
> Configuração da defesa: `plataforma/mosquitto/mosquitto.conf`, `plataforma/mosquitto/acl` e o serviço `mosquitto`
> do `docker-compose.yml`. Os requisitos vêm de `docs/arquitetura.md` (RNF-03, RNF-07, RNF-08) e a segurança física de
> `docs/03-falhas-e-seguranca.md` e da decisão 0002.

## 0. Para quem vai escrever o artigo

**Resumo em prosa.** A plataforma das aulas é aberta de propósito: o MQTT aceita qualquer cliente sem senha, o Orion não
pede autenticação, o banco tinha senha fixa no arquivo do Compose e o Grafana vinha com `admin/admin`. Numa estufa
com um aquecedor de 200 W, a pergunta de segurança é concreta: **alguém que mande uma mensagem falsa consegue
superaquecer a câmara?**

O modelo de ameaças segue o método **STRIDE**. Primeiro, um diagrama de fluxo de dados marca onde os dados cruzam
uma **fronteira de confiança**: a bancada física, a rede local, o PC e o navegador (Figura E12-1). Em seguida, cada
fluxo é examinado contra as seis categorias de ameaça (Tabela E12-2).

Dois resultados:

- **A defesa implementada (D1): o broker MQTT agora exige usuário e senha, e cada usuário tem uma lista de tópicos
  (ACL).** O nó só publica medidas e só lê os próprios comandos. Só o IoT Agent publica comandos. Um observador
  só lê. As senhas nascem do `.env` a cada subida, e nem elas nem o hash delas vão para o Git. Os resultados do teste:
  - conexão anônima e senha errada: recusadas com "não autorizado";
  - as 4 tentativas de forjar mensagens, uma medida "porta fechada", comandos "setpoint 52" e uma publicação fora do
    espaço do nó: todas descartadas, enquanto a telemetria real continua chegando;
  - o caminho legítimo continua funcionando: medida no Orion com 0,4 s de idade; um comando vai e volta em 0,1 s;
  - as mesmas 4 tentativas num broker sem a defesa chegam todas ao destino, o que mostra que o teste detectaria o
    vazamento (**13 de 13 verificações**).
- **Onde *security* encontra *safety*: mesmo que o atacante passe pela defesa, a câmara não superaquece.** O nó
  decide a segurança com os **próprios sensores** e valida cada comando. Os quatro casos testados na bancada:
  - **Temperatura falsa.** A plataforma é enganada e vê 30 °C enquanto o atacante repete o maior alvo possível. A
    câmara real para em **53,1 °C**, abaixo do alerta de 55 °C, porque o nó não aceita alvo acima de 52 °C.
  - **"Porta fechada" falsa.** A porta fica aberta 10 min e a plataforma, enganada, segue mandando aquecer. O nó recusa
    119 de 120 comandos e o PTC fica ligado só **1 s**, o ciclo do nó. O termostato simples (B2) aqueceria os
    10 min inteiros (33 Wh).
  - **Firmware trocado.** O pior caso: o SSR fica sempre ligado e não sobra nenhuma proteção de software. Só o KSD301,
    um termostato bimetálico em série com o PTC, segura a câmara em **70 °C**. Numa estufa mais bem isolada, sem ele
    a câmara chegaria a **94 °C**.

O que sobra, registrado como limitação:
- o MQTT ainda não usa TLS, então numa rede Wi-Fi a senha passa em claro;
- o Orion e a página do controlador não têm autenticação. Estão protegidos só por aparecerem apenas no próprio PC
  (`BIND=127.0.0.1`);
- quem tiver a senha do IoT Agent pode manter o watchdog vivo com comandos falsos. O nó, no entanto, continua
  limitando tudo a 52 °C.

**Glossário.**

| Termo | Significado |
|---|---|
| *safety* | segurança física: o sistema não machuca ninguém nem causa incêndio, mesmo com defeitos (doc 03) |
| *security* | segurança da informação: o sistema resiste a quem age de propósito contra ele |
| STRIDE | seis categorias de ameaça: **S**poofing (fingir ser outro), **T**ampering (adulterar), **R**epudiation (negar o que fez), **I**nformation disclosure (vazar), **D**enial of service (derrubar), **E**levation of privilege (ganhar poder que não tinha) |
| diagrama de fluxo de dados (DFD) | desenho de quem fala com quem e por onde; é nele que se aplica o STRIDE, fluxo a fluxo |
| fronteira de confiança | linha onde muda quem controla o lado de lá (o PC, a rede, a bancada); toda ameaça interessante a cruza |
| ACL | lista de controle de acesso: para cada usuário do broker, os tópicos em que ele pode publicar e os que pode ler |
| tópico | o "endereço" de uma mensagem MQTT, como `/json/estufa/porta001/attrs` (medida da porta) |
| `.env` | arquivo de configuração local com as senhas; fica fora do Git (`.gitignore`) |
| risco residual | o que sobra depois da defesa; fica registrado, com o próximo passo que o reduziria |
| contrafactual | o mesmo ensaio com uma proteção removida, para medir o que ela evita |

## 1. O que proteger e de quem

**Ativos**, em ordem de gravidade:

| # | Ativo | O pior que pode acontecer | Preocupação (arquitetura §3) |
|---|---|---|---|
| A1 | pessoas e ambiente | incêndio, fumaça, queimadura | P2, P4 |
| A2 | impressora e peça | eletrônica acima de 55 °C, peça perdida por *warping* | P1, P2 |
| A3 | verdade dos dados | painel e histórico mostrando o que não aconteceu; experimento inválido | P8 |
| A4 | disponibilidade | a estufa para de aquecer no meio de uma impressão | P7 |

**Atacantes considerados:**
- **R:** alguém na mesma **rede local**, como o Wi-Fi da faculdade. Só alcança o que o PC publica para a rede, e só
  quando `BIND=0.0.0.0`; o padrão é `127.0.0.1`.
- **L:** um **programa no próprio PC**, como um malware ou um script errado. Alcança tudo o que está em `127.0.0.1`.
- **F:** alguém com **acesso físico** ao ESP32, capaz de trocar o firmware.

Fora do escopo: o atacante com acesso de administrador ao Docker do PC. Ele já tem tudo, inclusive o `.env`.

## 2. Diagrama de fluxo de dados

**Figura E12-1.** Diagrama de fluxo de dados com as fronteiras de confiança. Os números nas setas são os fluxos da
Tabela E12-2. A bancada física fala com o PC pela rede local; no projeto, o nó é o contêiner simulado, que usa o
mesmo usuário MQTT que o ESP32 usaria. As linhas tracejadas são o que um atacante tenta. As caixas amarelas são as
fronteiras de confiança.

```mermaid
flowchart TB
    atk["atacante<br/>R, L ou F"]
    subgraph FIS["Bancada física"]
        direction LR
        sens["sensores<br/>S1, S2, porta, fumaça"] --> no["nó ESP32<br/>valida comandos e<br/>decide a segurança"]
        no --> ssr["SSR"] --> ksd["KSD301 70 °C<br/>em série"] --> ptc["PTC 200 W"]
    end
    subgraph PC["PC · Docker Compose"]
        direction LR
        mosq["Mosquitto :1883<br/><b>D1</b> senha + ACL"]
        iota["IoT Agent"]
        orion["Orion :1026<br/>sem autenticação"]
        ctl["controlador :5001"]
        cyg["Cygnus"]
        db[("MySQL :3306")]
        graf["Grafana :3000"]
    end
    subgraph NAV["Navegador"]
        direction LR
        pag["página da tarefa"]
        pai["painel"]
    end
    no -->|"1 medidas"| mosq
    mosq -->|"2 comandos"| no
    mosq <-->|"3"| iota
    iota <-->|"4"| orion
    orion <-->|"5"| ctl
    orion -->|"6"| cyg --> db
    db -->|"7 só leitura"| graf --> pai
    pag -->|"8"| ctl
    atk -. "trocar o firmware" .-> no
    atk -. "forjar 1 e 2" .-> mosq
    atk -. "9 API aberta" .-> orion
```

Há três fronteiras e quatro portas de entrada:
- **Fronteiras:** bancada ↔ PC (fluxos 1 e 2, pela rede local), PC ↔ navegador (7 e 8) e PC ↔ outros programas
  (9).
- **Portas de entrada:** as portas publicadas (Mosquitto, Orion, controlador, Grafana, MySQL), o firmware do nó e o
  `.env`.
- **O resto** (3 a 6) corre dentro da rede interna do Compose, que não aparece fora do PC: a porta 5050 do Cygnus,
  por exemplo, nem é publicada.

## 3. STRIDE por fluxo

**Tabela E12-1.** Os fluxos da Figura E12-1.

| Fluxo | De → para | Protocolo | Cruza fronteira? |
|---|---|---|---|
| 1 | nó → Mosquitto | MQTT, `/json/estufa/<disp>/attrs` e `/cmdexe` | **sim**: bancada → PC (rede local, se ESP32 real) |
| 2 | Mosquitto → nó | MQTT, `/estufa/<disp>/cmd` | **sim**: PC → bancada |
| 3 | Mosquitto ↔ IoT Agent | MQTT | não (rede interna) |
| 4 | IoT Agent ↔ Orion | NGSI v2 (HTTP) | não |
| 5 | Orion ↔ controlador, gêmeo | notificações e `PATCH` (HTTP) | não |
| 6 | Orion → Cygnus → MySQL | notificação (HTTP) e SQL | não |
| 7 | MySQL → Grafana → navegador | SQL (usuário só leitura) e HTTP | **sim**: PC → navegador |
| 8 | navegador → controlador | HTTP, página da tarefa | **sim**: navegador → PC |
| 9 | qualquer programa → Orion | NGSI v2 (Postman, scripts) | **sim**: outro programa → PC |
| 10 | navegador → simulador :8080 | HTTP, injeção de falhas | **sim**, mas só existe na simulação |

**Tabela E12-2.** Ameaças por fluxo.
- **"Antes"** é a plataforma da disciplina.
- **"Agora"** é o projeto depois da E12.
- **D0a**: portas só em 127.0.0.1 (E5).
- **D0b**: segredos no `.env` (E8).
- **D0c**: Grafana só lê e só vê sem login (E9).
- **D1**: a defesa desta etapa.
- **Nó**: a validação e os intertravamentos locais (decisão 0002).
- **HW**: o KSD301 e o fusível térmico.

| # | Fluxo | STRIDE | Ameaça concreta | Antes | Agora | Risco que sobra |
|---|---|---|---|---|---|---|
| T1 | 1 | S, T | publicar "porta fechada" ou "temperatura 30 °C" no tópico do nó | qualquer cliente anônimo | **D1** recusa sem senha e a ACL só deixa o `no-estufa` escrever ali (teste A1); **nó** decide com os próprios sensores (F2, F3) | com a senha do nó vazada, o painel e o controlador são enganados, mas não a segurança |
| T2 | 2 | T, E | publicar um comando "setpoint 90" ou "ligar" direto ao nó | qualquer cliente anônimo | **D1**: só o `iot-agent` escreve comandos (A2, A3); **nó** recusa alvo fora de 25–52 °C e qualquer alvo com intertravamento ativo (F1) | com a senha do agente: até 52 °C, e o watchdog é mantido vivo (F2) |
| T3 | 1, 2 | I | escutar o tráfego MQTT na rede local | aberto | **D0a** (só o PC, por padrão) | **sem TLS**: com o ESP32 real, temperatura e senha passam em claro pela rede |
| T4 | 1, 2 | D | inundar o broker, derrubar o Wi-Fi | — | **nó**: watchdog de 60 s e intertravamentos locais (X3) | perde-se o conforto (a temperatura cai), não a segurança |
| T5 | 9 | S, T, E | `PATCH` no Orion: mudar o contexto, mandar comandos, apagar entidades | aberto à rede | **D0a**; os comandos ainda passam pela validação do **nó** | qualquer programa do PC comanda até 52 °C e pode apagar entidades; o certo seria Keyrock + Wilma (PEP) |
| T6 | 9, 4 | I | ler o contexto (temperaturas, tarefa) | aberto à rede | **D0a** | aceito: não há dado pessoal (arquitetura §8) |
| T7 | 6 | T, R | inserir ou apagar linhas do histórico | senha fixa no Compose | **D0b**: senha no `.env`, porta só no PC | sem trilha de auditoria: uma alteração no banco não deixa rastro |
| T8 | 6 | S | notificação falsa ao Cygnus | rede interna | porta 5050 **não publicada** | só de dentro do Compose |
| T9 | 7 | I, E | entrar no Grafana como admin e mudar o painel | `admin/admin` | **D0b**, **D0c**: senha no `.env`; sem login só se vê (HTTP 403 ao editar, E9) | com `BIND=0.0.0.0`, a rede inteira vê o painel |
| T10 | 8 | S, E | iniciar ou estender uma tarefa pela página | (não existia) | **D0a**; tarefa sem confirmação para em 45 min (P4) | sem login; na rede aberta, qualquer um inicia o aquecimento (até o perfil, ≤ 52 °C) |
| T11 | 10 | T | injetar falhas no simulador | (não existia) | **D0a** | só existe na simulação; um ESP32 real não tem essa página |
| T12 | 2, 5, 9 | R | negar ter mandado um comando | — | o Orion guarda só o **último** resultado de cada comando (`*_status`, `*_info`); o histórico guarda o efeito (alvo em uso, potência), não o comando | não há registro de **quem** mandou nem de cada comando |
| T13 | `.env` | I | senha no repositório | senha no `docker-compose.yml` | **D0b** e **D1**: `.env` fora do Git, arquivo de senhas do broker gerado na memória (`tmpfs`) a cada subida | as senhas aparecem para quem roda `docker inspect` (já é administrador do PC) |
| T14 | firmware | T, E | trocar o firmware do ESP32 (SSR sempre ligado, sem intertravamentos) | — | **HW**: KSD301 em série com o PTC (F4) | a câmara pode chegar a 70 °C: acima do limite da eletrônica (55 °C), abaixo de fogo |

**Leitura.** A defesa em camadas do projeto já existia para *safety* (doc 03). A E12 mostra que ela também cobre
boa parte de *security*, por um motivo de projeto: **nenhuma mensagem que chega pela plataforma é usada para
decidir a segurança**. O nó só aceita da plataforma um alvo e uma velocidade de exaustão, e os valida antes de usar.
A porta, a temperatura e a fumaça que disparam os intertravamentos são lidas pelo próprio nó. Uma mensagem forjada
pode enganar o **painel** e o **controlador** (ativos A3 e A4), mas não o **aquecedor** (A1 e A2).

## 4. A defesa D1: Mosquitto com usuário, senha e ACL

**Por que esta.** De todas as entradas, o MQTT é a única que cruza a rede local quando o ESP32 real estiver ligado
(fluxos 1 e 2). E é a única que alcança o nó diretamente, sem passar pelo IoT Agent nem pelo Orion. É também o que o
RNF-08 pede ("MQTT com autenticação") e o que a Aula 8 deixa aberto.

**Como.**

**Tabela E12-3.** Os papéis no broker. O que não está liberado é negado.

| Usuário | Quem | Publica em | Lê de |
|---|---|---|---|
| `no-estufa` | nó (ESP32 real ou `estufa-simulada`) | `/json/estufa/+/attrs`, `/json/estufa/+/cmdexe` | `/estufa/+/cmd` |
| `iot-agent` | IoT Agent | `/+/+/cmd`, `/+/+/configuration/values` | medidas e respostas de qualquer chave (`/+/+/attrs`, `/json/+/+/attrs`, `/cmdexe`, ...) |
| `observador` | MQTTX na aula, healthcheck, testes | nada | `/json/estufa/#`, `/estufa/#`, `$SYS/#` |

- `allow_anonymous false`: sem usuário e senha válidos, o broker responde "não autorizado" e fecha a conexão.
- **As senhas não vão para o Git, nem em hash.** O `.env` tem `MQTT_SENHA_NO`, `MQTT_SENHA_IOTA` e
  `MQTT_SENHA_OBSERVADOR`. Ao subir, o contêiner gera o arquivo de senhas com `mosquitto_passwd`, que grava o hash
  PBKDF2-SHA512, numa pasta em memória (`tmpfs`) que some ao parar o contêiner. A ACL é copiada para a mesma pasta
  com o dono e a permissão que o Mosquitto exige.
- O IoT Agent recebe usuário e senha por `IOTA_MQTT_USERNAME` e `IOTA_MQTT_PASSWORD`; o simulador, por
  `MQTT_USUARIO` e `MQTT_SENHA`, exatamente como um ESP32 seria configurado.

**Alternativas consideradas.**

| Alternativa | O que daria | Por que não agora |
|---|---|---|
| TLS no MQTT (porta 8883) | cifra o tráfego (T3) | exige certificados no PC e no ESP32; o ganho só existe com o ESP32 real na rede. É o próximo passo |
| Keyrock + Wilma (PEP proxy do FIWARE) no Orion | autenticação e autorização por token na API (T5) | três contêineres a mais e um token em cada serviço; com `BIND=127.0.0.1` o Orion já não é alcançável pela rede |
| rede separada (VLAN) para o ESP32 | isola o fluxo 1 do resto da rede | depende da infraestrutura da rede, não do projeto |
| só `BIND=127.0.0.1` (o que havia) | nada de fora alcança o broker | não serve para o ESP32 real, que está fora do PC |

**O que custou.**
- Três senhas a mais no `.env`.
- O MQTTX da aula agora precisa do usuário `observador` para ler. Para publicar uma medida à mão, como no passo 5.5
  do Postman, precisa do `no-estufa`.
- A ACL repete a chave `estufa`: trocar a `APIKEY` agora exige trocar também o arquivo `mosquitto/acl` (decisão
  0007).

### 4.1 O teste (`plataforma/seguranca/testar_broker.py`)

Os clientes MQTT rodam dentro do contêiner do Mosquitto e usam as senhas que ele já recebeu. Nenhuma senha passa
pelo script. As tentativas de forjar usam um dispositivo que não existe (`teste-e12`): se a defesa falhasse, nada de
verdade mudaria no `/pel220`. O único comando de verdade é "exaustão 0 %", que é o que o controlador já manda fora
de uma tarefa.

**Tabela E12-4.** Resultado (13/13; `plataforma/seguranca/resultado_broker.json`).

| # | Verificação | Esperado | Medido |
|---|---|---|---|
| B1 | conexão anônima | recusada | "Connection Refused: not authorised" |
| B2 | `no-estufa` com senha errada | recusada | "Connection Refused: not authorised" |
| B3–B5 | `observador`, `no-estufa`, `iot-agent` com a senha certa | aceitos | aceitos (só o observador lê `$SYS`) |
| A1 | observador publica "porta fechada" em `/json/estufa/teste-e12/attrs` | descartada | 0 entregues; 13 mensagens reais vistas no mesmo período |
| A2 | observador publica `{"setpoint":52}` num tópico de comando | descartada | 0 entregues |
| A3 | o **nó** publica `{"setpoint":52}` num tópico de comando | descartada | 0 entregues |
| A4 | o nó publica fora do seu espaço (`/json/outra-chave/...`) | descartada | 0 entregues; 13 reais vistas |
| A5 | controle: a escuta do observador funciona | recebe a telemetria real | 26 mensagens em ~7 s |
| L1 | medida do nó chega ao Orion | idade < 10 s | 0,4 s |
| L2 | comando Orion → IoT Agent → nó → resposta | `OK` | "OK - exaustao 0" em 0,1 s |
| C1 | **sem a defesa**: A1–A4 num broker anônimo descartável, com a configuração das aulas | o teste detecta o vazamento | **4 de 4** forjadas entregues |

O C1 é o "antes × depois": o mesmo teste, contra um Mosquitto 2.0.18 anônimo à parte (sem rede, apagado no fim),
mostra que cada tentativa chegaria ao destino. Sem ele, "0 entregues" poderia ser só um teste que não escuta nada.
O A5 cobre o mesmo risco pelo outro lado.

## 5. Onde *security* encontra *safety*: mensagens falsas e firmware trocado

A defesa D1 dificulta forjar mensagens, mas uma senha pode vazar. A pergunta do roteiro é o que acontece **depois**
que o atacante passa. O teste `plataforma/seguranca/testar_falsificacao.py` roda na bancada da E11, com a mesma
física, os mesmos sensores, o mesmo nó do simulador e as regras do controlador. Cenário: ABS, alvo 50 °C, mesa a
100 °C, sala a 25 °C.

**Tabela E12-5.** Resultado (8/8; `plataforma/seguranca/resultado_falsificacao.json`).

| # | Ataque (supondo a defesa já vencida) | O que segura | Medido |
|---|---|---|---|
| F1 | comandos direto ao nó: setpoint 90, 60, 53, "abc", exaustão 150 %, setpoint 52 | validação do nó | **5 de 6 recusados**; o maior alvo aceito é 52 °C |
| F2 | "temperatura 30 °C" falsa por 3 h: o controlador empurra a correção ao máximo e o atacante repete o comando a cada 5 s | validação do nó (alvo ≤ 52 °C) | alvo aceito ≤ **52 °C**; câmara real máx **53,1 °C** (alerta: 55 °C); o watchdog **não** dispara |
| F3 | "porta fechada" falsa: a porta fica aberta 10 min e a plataforma segue mandando aquecer | intertravamento de porta do nó, com a chave da própria porta | sistema: **119 de 120** comandos recusados, PTC ligado **1 s** (0,056 Wh, um ciclo do nó). Termostato B2 sem intertravamento: **33,3 Wh**, os 10 min inteiros |
| F4 | firmware trocado: SSR sempre ligado, exaustão desligada, nenhum intertravamento de software, 6 h | KSD301 (abre a 70 °C, fecha a 55 °C) | ver a Tabela E12-6 |

**Tabela E12-6.** F4, firmware trocado: temperatura máxima da câmara com e sem o KSD301 (contrafactual).

| Estufa | Sala | Com KSD301 | Aberturas do KSD301 | Sem KSD301 |
|---|---|---|---|---|
| a do projeto (UA 5,8 W/K) | 25 °C | 65,9 °C | 0 | 65,9 °C |
| a do projeto (UA 5,8 W/K) | 30 °C | 70,0 °C | 2 | 70,1 °C |
| mais bem isolada (UA 3,0 W/K) | 25 °C | **70,0 °C** | 5 | **93,9 °C** |

![Figura E12-2](figuras/E12-2.png)

**Figura E12-2.** (a) F2: a plataforma é enganada e vê 30 °C (laranja, tracejado) por 3 h, enquanto o atacante
mantém o maior alvo possível. A câmara real (azul) para em 53,1 °C porque o nó não aceita alvo acima de 52 °C. (b)
F4: com o firmware trocado, o PTC fica sempre ligado. Na estufa mais bem isolada, só o KSD301 segura a câmara entre
55 e 70 °C (azul). Sem ele, a câmara chegaria a 94 °C (cinza, tracejado). Gerada de
`plataforma/seguranca/dados/falsificacao_series.csv` por `plataforma/seguranca/figura.py`.

**Leitura.**
- **F2 e F3** mostram o princípio da decisão 0002 funcionando contra um atacante, e não só contra um defeito. A
  plataforma, enganada, manda aquecer, e o nó, que lê a porta e a temperatura sozinho, não obedece além do que é
  seguro.
- **F3** repete o achado do X4 da E11 de outro ângulo: o termostato simples não tem como recusar. Ele aqueceria os 10
  min inteiros com a porta aberta.
- **F2** tem um custo que fica registrado: comandos falsos repetidos **mantêm o watchdog vivo**. O watchdog não
  distingue a plataforma de um impostor, então, com a plataforma fora, ele não dispara. O nó, no entanto, continua
  limitando o alvo a 52 °C.
- **F4** é o caso em que o software não ajuda em nada. O resultado é honesto: na estufa do projeto, o PTC de 200 W não
  consegue levar a câmara além de ~66 °C a 25 °C de sala. O próprio dimensionamento já limita. O KSD301 só faz
  diferença numa sala quente ou numa estufa mais bem isolada, e aí a diferença é grande (94 → 70 °C).
- Mesmo assim, 66–70 °C está **acima** do limite da eletrônica da impressora (55 °C): um firmware malicioso pode
  danificar a impressora, mas não chega perto de incêndio. Faltam o fusível térmico de 102 °C na saída do PTC e o
  próprio PTC autolimitante, que a simulação não modela.

## 6. O que sobra e o próximo passo

| Risco residual | Próximo passo | Por que ainda não |
|---|---|---|
| MQTT sem TLS: senha e medidas em claro na rede local (T3) | listener 8883 com certificado; o ESP32 confere o certificado do broker | o projeto roda com o nó simulado, no mesmo PC |
| Orion sem autenticação para programas do próprio PC (T5) | Keyrock + Wilma, ou ao menos um proxy com token na frente do `:1026` | `BIND=127.0.0.1` já fecha para a rede; custo de 3 contêineres |
| página do controlador sem login (T10) | login simples ou token no `.env` | idem; a tarefa sem confirmação para sozinha em 45 min |
| comandos falsos mantêm o watchdog vivo (F2) | o nó exigir um contador ou assinatura (HMAC) em cada comando | exigiria mudar o contrato do IoT Agent |
| sem trilha de quem mandou cada comando (T12) | log de acesso no proxy acima; subscrição do Cygnus também para `*_info` | depende do proxy; a subscrição do histórico (E8) grava só medidas e estados |
| firmware trocado (T14) | desligar a gravação OTA; *secure boot* do ESP32 | só faz sentido com a placa real |

## 7. Como reproduzir

```powershell
cd plataforma; docker compose up -d --wait; cd ..
python plataforma/seguranca/testar_broker.py        # D1 na plataforma no ar, ≈ 1 min, 13 verificações
python plataforma/seguranca/testar_falsificacao.py  # F1–F4 na bancada, ≈ 1 s, 8 verificações
python plataforma/seguranca/figura.py               # Figura E12-2 (sem -I: o matplotlib fica no site do usuário)
```

Para ler as medidas no MQTTX: host `localhost`, porta `1883`, usuário `observador`, senha `MQTT_SENHA_OBSERVADOR`
do `plataforma/.env`, tópico `/json/estufa/#`.

## 8. Fontes

- Shostack, A. *Threat Modeling: Designing for Security*. Wiley, 2014. (STRIDE e diagramas de fluxo de dados com
  fronteiras de confiança.)
- Khan, R.; McLaughlin, K.; Laverty, D.; Sezer, S. "STRIDE-based threat modeling for cyber-physical systems". IEEE
  PES ISGT-Europe, 2017. doi:10.1109/ISGTEurope.2017.8260283 *(a conferir)*.
- Eclipse Mosquitto, `mosquitto.conf(5)`: `allow_anonymous`, `password_file`, `acl_file` (versão 2.0).
- FIWARE IoT Agent JSON 3.7: variáveis `IOTA_MQTT_USERNAME` e `IOTA_MQTT_PASSWORD`.
