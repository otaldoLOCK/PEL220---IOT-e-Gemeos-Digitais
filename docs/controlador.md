# Controlador da estufa (E7)

> Etapa E7 do roteiro. Arquivos: `plataforma/controlador/` (`controlador.py`, `pagina.html`, `testar_controlador.py`)
> e o serviço `controlador` do `docker-compose.yml`. Decisões: 0002 (segurança no dispositivo), 0006 (controle).
> Regras da tarefa: `docs/04-painel-perfis-e-tarefa.md`; valores em `config/limites.json`.

## 0. Para quem vai escrever o artigo

**Resumo em prosa.** O controlador é a aplicação que fecha o laço pela plataforma. Ele nunca fala com o nó
diretamente. Na partida, pede ao Orion uma **subscrição**: a cada nova medida da câmara, das portas, do aquecedor ou
do relé, o Orion avisa o controlador. Com isso, ele roda a **máquina de estados da tarefa**: o usuário escolhe o
material e a duração, a estufa aquece, estabiliza, espera a confirmação de que a impressão começou, conta o tempo e
resfria no fim, em rampa para o ABS. As decisões viram **comandos ao Orion** (o alvo do aquecedor e a velocidade da
exaustão), que o IoT Agent leva ao nó. O controlador também grava o estado da tarefa na entidade da estufa
(`Enclosure:001`); por isso, se ele reiniciar, retoma a tarefa de onde parou. A divisão de papéis é a da decisão
0002: **o conforto fica no controlador, a segurança fica no nó**. Parado o controlador no meio de uma impressão, o nó
desligou o aquecedor sozinho em 60 s. Um teste automático percorre quatro cenários completos pela plataforma e passou
em 31 de 31 verificações.

**Glossário.**

| Termo | Significado |
|---|---|
| subscrição | pedido registrado no Orion: "quando estes atributos mudarem, me avise neste endereço" |
| notificação | o aviso que o Orion manda (`POST /notify`), com os valores novos em `keyValues` |
| tarefa | uma impressão do começo ao fim: material, alvo, duração informada pelo fatiador |
| confirmação | o usuário avisa que a impressão começou de fato; só então o tempo da tarefa começa a contar |
| sinal de vida | o controlador repete o alvo a cada 20 s, para o nó saber que a plataforma está viva |
| correção de regime | ajuste lento do alvo enviado ao nó, para compensar o calor da mesa que o nó não conhece |
| alívio | exaustão acima do mínimo quando a câmara passa do alvo, com histerese |

## 1. Quem faz o quê

**Figura E7-1.** O laço fechado pela plataforma. As medidas sobem do nó ao Orion; o Orion notifica o controlador; o
controlador manda comandos de volta ao Orion, que os encaminha ao nó. O usuário fala só com o controlador (página na
porta 5001). O controlador escreve a `Enclosure:001`, que o painel (E9) e o gêmeo (E10) vão ler. A segurança não
passa por este laço: os intertravamentos ficam no nó.

```mermaid
flowchart LR
    usu["Usuário<br/>página :5001"]
    subgraph PLAT["Plataforma"]
        direction TB
        ori["Orion"]
        iota["IoT Agent"]
        mos["Mosquitto"]
    end
    ctl["Controlador<br/>máquina de estados<br/>da tarefa"]
    no["Nó (simulador)<br/>controle de potência e<br/>8 intertravamentos"]
    usu -- "iniciar, confirmar,<br/>+30 min, encerrar" --> ctl
    no -- "medidas" --> mos --> iota --> ori
    ori -- "notificação<br/>(subscrição)" --> ctl
    ctl -- "setpoint, setSpeed<br/>(PATCH)" --> ori
    ori -- "comando" --> iota --> mos --> no
    ctl -- "mode, alvo, prazo,<br/>confirmação" --> ori
```

| Decide | Quem | Exemplos |
|---|---|---|
| Conforto | controlador | o alvo pelo perfil, o ajuste do usuário, quando começar a contar, a rampa de resfriamento, a exaustão mínima do PLA |
| Segurança | nó e hardware | porta aberta, sobretemperatura, fumaça, SSR em curto, ventilador parado, falta de comunicação, KSD301 |
| O que o usuário escolhe | usuário (página do controlador) | material, duração, alvo dentro da faixa, confirmar, estender, encerrar |

## 2. A máquina de estados da tarefa

**Figura E7-2.** Os estados que o controlador grava em `mode` e o que leva de um ao outro. Os tempos correm no
relógio do processo (o mesmo do simulador). As falhas vêm do nó, pelo atributo `interlock` do aquecedor e pelo
`relayState` do relé: o controlador só as reflete no modo e decide o destino da tarefa.

```mermaid
stateDiagram-v2
    direction LR
    [*] --> IDLE
    IDLE --> HEATING: iniciar (material, duração)
    HEATING --> STABLE: |T − alvo| < 1 °C por 60 s
    HEATING --> PRINTING: estabilizou já confirmada
    STABLE --> PRINTING: confirmar
    HEATING --> COOLING: 45 min sem estabilizar
    STABLE --> COOLING: 15 min sem confirmar
    PRINTING --> COOLING: tempo esgotado ou encerrar
    HEATING --> DOOR_OPEN: porta aberta
    STABLE --> DOOR_OPEN: porta aberta
    PRINTING --> DOOR_OPEN: porta aberta
    DOOR_OPEN --> HEATING: fechou (antes de imprimir)
    DOOR_OPEN --> PRINTING: fechou (imprimindo)
    COOLING --> IDLE: T ≤ fim do perfil ou 90 min
    PRINTING --> EMERGENCY: relé aberto pelo nó
    EMERGENCY --> IDLE: rearme no nó
```

O diagrama mostra a emergência a partir de `PRINTING`, o caso típico; no código ela vale **de qualquer estado**:
se o nó abre o relé (`relayState = tripped`), o controlador vai para `EMERGENCY` e manda setpoint 0.

Além desses, `CRITICAL` (intertravamentos `overtemp`, `runaway`, `fan`) e `SAFE_MODE` (`sensor`) aparecem enquanto o
nó mantém o aquecedor desligado; quando o intertravamento sai, a tarefa continua de onde estava.

| Regra | Valor | Onde |
|---|---|---|
| Estável | \|T − alvo\| < 1 °C por 60 s, com T = média de S1 e S2 | `controlador.py` |
| Pré-aquecimento máximo | 45 min (não zera ao abrir a porta) | `tarefa.preaquecimento_max_s` |
| Confirmação | até 15 min depois de estável; pode ser dada ainda aquecendo | `tarefa.confirmacao_impressao_max_s` |
| Contagem | duração + 15 min de tolerância; aviso a 5 min do fim; +30 min por pedido | `tarefa.*` |
| Resfriamento | PLA/PETG: aquecedor desligado e exaustão 100 % até 30 °C; ABS: rampa de −1 °C/min até 35 °C | `perfis_material.*.resfriamento` |
| Exaustão | mínimo do perfil (PLA 20 %); alívio de 0,3 × (T − alvo) acima de alvo + 1 °C, até voltar a alvo + 0,3 °C; no máximo um comando a cada 10 s | `controlador.py` |
| Sinal de vida | setpoint repetido a cada 20 s reais (o nó desliga após 60 s sem comando) | `REPETIR_S` |

## 3. Decisões tomadas nesta etapa

- **A interface do usuário é a página do controlador.** O modelo de dados deixou em aberto quem escreve `material` e
  `printConfirmed`. Agora o usuário escolhe e confirma na página (porta 5001), e o controlador grava na `Enclosure`.
- **Correção do erro de regime.** O nó erra +0,75 °C imprimindo ABS, porque não conhece o calor da mesa (E6). Com a
  câmara estável, o controlador ajusta devagar o alvo que envia, limitado a ±3 °C. No teste, a câmara ficou em
  49,7–50,1 °C de verdade, contra 50,7–50,8 °C sem a correção.
- **Média de S1 e S2 para o conforto; maior valor para a segurança.** O nó usa o maior valor, que é o lado seguro.
  O controlador usa a média, a melhor estimativa para o alvo.
- **Retomada pela `Enclosure`.** Na partida, se a estufa estava em uma tarefa, o controlador a retoma com o mesmo
  material, alvo e prazo. O Orion definitivo (E5) é o que torna isso possível.
- **Textos sem parênteses.** O Orion recusa `( ) < > " ' = ;` em valores e descrições. Isso derrubou a primeira
  subscrição ("controlador da estufa (E7)") e uma resposta de comando do simulador ("OK - silica on (manual)").
- **A plataforma volta sozinha.** Depois de um desligamento brusco do Docker, o Orion não subia: achava o arquivo de
  PID da execução anterior. O `/tmp` dele agora fica em memória (`tmpfs`), e todos os serviços têm
  `restart: unless-stopped`.

## 4. Resultado do teste (10/12/2026)

`python plataforma/controlador/testar_controlador.py`, simulador e controlador a 60×: **31/31 verificações**, em três
rodadas. O teste do simulador (E6) continua em 36/36 com o controlador no ar.

| Cenário | Resultado |
|---|---|
| ABS, 60 min | `Enclosure` em HEATING (ABS, alvo 50, mesa 100); o nó recebe 50 °C; STABLE; confirmação → PRINTING com prazo de 75 min; câmara a 49,7–50,1 °C com a correção; o nó recebe comando a cada < 25 s; porta → DOOR_OPEN → PRINTING; +30 min; encerrar → rampa de **0,96 °C/min** até 35 °C → IDLE |
| PLA, 1 min | começa com a câmara a 35 °C (vinda do ABS): ventila acima do mínimo; perto do alvo, exaustão no mínimo de 20 %; confirmada aquecendo, vai direto a PRINTING; 16 min depois, COOLING por tempo esgotado, exaustão 100 %; ≤ 30 °C → IDLE |
| PETG sem confirmar | STABLE; 15 min depois, COOLING "sem confirmar a impressão": a estufa não fica aquecendo sem impressão |
| Controlador parado imprimindo | o nó entra em `comms` em **60 s** e o PTC vai a 0 W; ao religar, o controlador retoma a tarefa da `Enclosure` (ABS, PRINTING) e o nó volta a aquecer |

## 5. Como usar

```
cd plataforma
docker compose up -d --build --wait            sobe tudo
http://localhost:5001                          página da tarefa (controlador)
http://localhost:8080                          página do simulador (o mundo)
docker logs -f estufa-controlador              transições, comandos, avisos
python controlador/testar_controlador.py       teste de aceitação (≈ 4 min)
```

## 6. A conferir depois

- E8: a subscrição do Cygnus é outra, separada desta (cada aplicação tem a sua).
- E9: o painel lê `mode`, `targetTemperature` e `chamberTemperature` da `Enclosure`.
- E10: o gêmeo pode prever o tempo até o alvo e avisar antes do limite de 45 min de pré-aquecimento.
- E11 (latência X1): o tempo entre a notificação da porta e o modo DOOR_OPEN é medível nos logs do controlador.
