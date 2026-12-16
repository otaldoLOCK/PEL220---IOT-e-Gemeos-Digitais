# Simulador da estufa (E6)

> Etapa E6 do roteiro. Arquivos: `plataforma/simulador/` (`fisica.py`, `dispositivos.py`, `simulador.py`,
> `pagina.html`, `testar_simulador.py`) e o serviço `estufa-simulada` do `docker-compose.yml`.
> Decisões: 0005 (nó simulado), 0002 (segurança no dispositivo), 0006 (controle). Limites: `config/limites.json`.

## 0. Para quem vai escrever o artigo

**Resumo em prosa.** Como não há estufa montada, um programa faz o papel do ESP32 e da própria estufa. Ele fala com
a plataforma exatamente como a placa falaria: os mesmos tópicos MQTT, as mesmas mensagens, a mesma resposta aos
comandos. Por dentro ele tem três camadas. A **física** calcula a temperatura e a umidade verdadeiras a cada segundo,
com o modelo térmico de primeira ordem da estufa. Os **sensores** leem essa verdade com ruído, erro sistemático e
falhas injetáveis. O **nó** decide com o que os sensores leem: controla o aquecedor, aplica os oito intertravamentos
de segurança e publica na plataforma a cada 5 s, além de publicar na hora qualquer mudança de porta, de
intertravamento ou do relé. Uma página em `http://localhost:8080` mostra as três camadas lado a lado e tem botões
para o "mundo": abrir a porta, começar uma impressão, mudar a sala, travar um ventilador, pôr o SSR em curto. Um
teste automático passa pela plataforma inteira e confere 36 situações; todas passaram. Os testes também mostraram
que **dois limites de segurança do projeto estavam errados** para esta física, e eles foram corrigidos.

**Glossário.**

| Termo | Significado |
|---|---|
| verdade do modelo | o valor que a física calculou; nenhum sensor o vê sem erro |
| leitura | o que o sensor mede: verdade + erro sistemático + ruído, arredondada à resolução dele |
| intertravamento (*interlock*) | condição que desliga o aquecedor no próprio nó, sem perguntar à plataforma |
| trava | intertravamento que só sai com rearme manual (fumaça, emergência, SSR em curto, aquecimento ineficaz) |
| rearme | ação local de uma pessoa (o encoder, na página) que libera as travas, se a causa já passou |
| *watchdog* de comunicação | se a plataforma ficar N s sem mandar comando, o nó desliga o aquecedor |
| aceleração | quantos segundos simulados passam a cada segundo real (1× nos experimentos; 60× nos testes) |
| filtro (média móvel) | média dos últimos ~20–30 s de uma leitura, para o ruído não disparar decisões |

## 1. As três camadas

**Figura E6-1.** O simulador por dentro. A física calcula a verdade; cada sensor a lê com erro; o nó decide só com as
leituras e publica para a plataforma. O "mundo" (a página) mexe na física e nas falhas, nunca no nó; a plataforma
só fala com o nó, pelo MQTT. É a separação que o gêmeo digital (E10) vai usar: verdade × medida × o que a plataforma
sabe.

```mermaid
flowchart LR
    mundo["Mundo (página :8080)<br/>porta, impressão, sala,<br/>falhas, fumaça, botão"]
    subgraph SIM["contêiner estufa-simulada"]
        direction LR
        fis["Física<br/>fisica.py<br/>T, UR, mesa, PTC, CFS"]
        sen["Sensores<br/>dispositivos.py<br/>ruído, desvio, falhas"]
        no["Nó<br/>dispositivos.py<br/>controle e<br/>8 intertravamentos"]
    end
    pla["Plataforma<br/>Mosquitto → IoT Agent → Orion"]
    mundo --> fis
    mundo --> sen
    fis -- "verdade" --> sen
    sen -- "leituras" --> no
    no -- "SSR, ventiladores,<br/>damper, relé" --> fis
    no -- "medidas a cada 5 s<br/>e por evento" --> pla
    pla -- "comandos" --> no
```

| Camada | O que faz | Parâmetros (fonte) |
|---|---|---|
| Física | C·dT/dt = P_PTC + k·(T_mesa − T) − UA_ef·(T − T_sala); UA_ef cresce com exaustão (+15 W/K), damper (+3) e porta aberta (+20); saída do PTC, eletrônica, mesa (chega ao padrão do material em ~2 min), UR da câmara (Magnus), UR do CFS e sílica; termostato KSD301 abre a 70 °C | UA = 5,8 W/K, C = 12 000 J/K, PTC 200 W, k = 1,1 W/K (decisão 0005, `docs/01-estrutura.md`) |
| Sensores | S1/S3 σ = 0,1 °C e 1 %UR; S2 σ = 0,3 °C, +0,4 °C e −1,5 %UR; DS18B20 com resolução de 0,0625 °C; falhas: travado, pico, deriva (0,5/min), desconectado | `docs/dispositivos.md` §6 |
| Nó | ciclo de 1 s; T da câmara = maior leitura válida entre S1 e S2; potência = 0,25·(alvo − T) + UA·(alvo − 25)/200 (decisão 0006); SSR em janela de 10 s; circulação a 60 % quando há alvo; sílica com histerese 20/17 %UR | `config/limites.json` |

## 2. O relógio e o que vai para a plataforma

- **Aceleração:** a física e o nó dão um passo de 1 s simulado; com aceleração 60, são 60 passos por segundo real
  (uma hora por minuto). Os experimentos rodam em 1×.
- **Publicação a cada 5 s reais**, com `ts` na hora real. Assim o `dateObserved` continua comparável ao `TimeInstant`
  da plataforma (latência X1), mesmo com o relógio acelerado.
- **Publicação por evento:** porta, intertravamento, relé e sílica publicam no ciclo em que mudam. No teste, a porta
  aberta apareceu no Orion como `interlock = door` em menos de 3 s.
- **Regra de ouro (Aula 8):** antes de publicar, o simulador confere no IoT Agent que os 13 dispositivos existem. O
  Compose ainda o faz esperar o provisionador terminar.
- **Sensor desconectado** não publica o atributo dele. O Orion fica com o último valor; a idade dele (`dateObserved`
  do próprio atributo não muda) é o sinal para o painel e o gêmeo.

## 3. O que mudou no projeto por causa do simulador

**Figura E6-2.** As duas regras de "runaway" depois da revisão. A primeira pega o SSR em curto (aquece sem
comando); a segunda pega o aquecimento ineficaz (PTC queimado, porta mal vedada). As duas usam a temperatura
**filtrada** e as duas travam até o rearme manual.

```mermaid
flowchart TD
    A([a cada 1 s, T filtrada ~20 s]) --> B{"PTC desligado nos<br/>últimos 180 s?"}
    B -- sim --> C{"T subiu mais<br/>de 1,5 °C?"}
    C -- sim --> R1["runaway: SSR em curto<br/>EMERGÊNCIA e relé A7"]
    C -- não --> D
    B -- não --> D{"PTC > 80 % e câmara<br/>a mais de 3 °C do alvo?"}
    D -- "não" --> Z([recomeça a janela])
    D -- sim --> E["acumula a subida prevista<br/>a cada segundo:<br/>(h·200 W − 5,8·(T − 25)) ÷ C"]
    E --> F{"passaram 300 s?"}
    F -- não --> A
    F -- sim --> G{"subiu menos de 30 %<br/>do previsto (e o previsto<br/>passa de 0,5 °C)?"}
    G -- sim --> R2["runaway: aquecimento ineficaz<br/>PTC desligado, rearme manual"]
    G -- não --> Z
```

| O que | Antes (E3) | Agora (E6) | Por quê |
|---|---|---|---|
| SSR em curto | sobe > 2 °C em 60 s com o PTC desligado | sobe > **1,5 °C em 180 s** | com C = 12 000 J/K, o PTC de 200 W esquenta no máximo ~1 °C/min: o limite antigo **nunca** dispararia |
| Aquecimento ineficaz | PTC > 80 % por 120 s e subiu < 1 °C | PTC > 80 % por **300 s**, a mais de 3 °C do alvo, e subiu < **30 % do previsto** | perto do alvo as perdas comem quase toda a potência (a câmara sobe 0,4–0,7 °C em 120 s com o PTC bom): o limite antigo disparava num aquecimento normal |
| Decisões com leituras ruidosas | leitura crua | **média móvel** (T: 20 s; UR do CFS: 30 s) | o ruído do maior entre S1 e S2 disparou um falso "SSR em curto"; o da UR fazia o ventilador da sílica ligar e desligar a cada 1–2 s |
| *Watchdog* de comunicação | N em aberto | **60 s**, armado depois do primeiro comando e só com um alvo ativo | 12 publicações perdidas, muito abaixo da constante de tempo da câmara (~34 min); antes de qualquer comando não há o que proteger |
| Comando da exaustão | `speed` | **`setSpeed`** | o nome do comando não pode repetir o de um atributo medido no IoT Agent |

**Consequência para a E7:** o controlador precisa **repetir o setpoint em menos de 60 s**, mesmo sem mudança, senão o
nó entra em `comms` e desliga o aquecedor. Qualquer comando conta como sinal de vida, inclusive um recusado.

## 4. Resultado do teste (10/12/2026)

`python plataforma/simulador/testar_simulador.py`, relógio a 60×, sala a 25 °C: **36/36 verificações**, em duas
rodadas seguidas (a segunda partindo da câmara quente).

| Cenário | Resultado |
|---|---|
| Os 13 dispositivos | 13 entidades no Orion, todas atualizadas nos últimos 15 s, temperaturas plausíveis, nenhuma `Thing` |
| ABS, setpoint 50 °C pela plataforma | 25 → 49 °C em 32 min simulados; regime em **50,7–50,8 °C** (erro de +0,75 °C, ver abaixo); S1 no Orion a < 1 °C da verdade |
| Porta aberta | `interlock = door` e PTC 0 % no Orion em < 3 s; setpoint recusado com o motivo; 50,7 → 35,2 °C em 8 min; ao fechar, o alvo volta em rampa de 1 °C/min |
| SSR em curto | `runaway`, EMERGÊNCIA, relé `tripped` no Orion; rearme só depois de consertar |
| PTC queimado | `runaway` (subiu < 30 % do previsto em 300 s) |
| Circulação travada | `interlock = fan` (0 rpm com 60 % de PWM); volta sozinho quando o ventilador gira |
| S1 e S2 desconectados | `interlock = sensor`; um sensor de volta basta |
| Fumaça | `smoke`, EMERGÊNCIA, `smokeAlarm = true`; rearme recusado enquanto há fumaça |
| Botão de emergência | `estop`; o setpoint remoto é recusado; destravar + rearmar volta ao normal |
| *Watchdog* (5 s no teste) | `comms` depois de 5 s sem comando; o comando seguinte é aceito e o intertravamento sai |
| Exaustão e sílica | `setSpeed 40` → `speed` 40 no Orion; sílica `on` → `state on`, `controlMode manual` |

**Dois achados para o artigo:**
- **Erro de regime de +0,75 °C imprimindo ABS.** O nó não mede a mesa nem a sala. A antecipação da decisão 0006
  supõe a sala a 25 °C e ignora o calor da mesa (55 W a 50 °C), e o ganho P de 0,25 deixa esse resto como erro:
  55 W / (0,25 × 200 W/°C) ≈ 1,1 °C, reduzido pelas perdas. Fica dentro da histerese de 1 °C. O controlador (E7)
  ou o gêmeo (E10) podem corrigir mandando um alvo ajustado.
- **Limite físico:** com a sala a 18 °C e **sem** impressão, a estufa não passa de ~47 °C: 200 W = (5,8 + 1,1)·(T − 18),
  com a mesa fria puxando calor. O nó detecta como aquecimento ineficaz, o que está certo. Imprimindo ABS (mesa a
  100 °C), a mesma sala chega a 50 °C em ~25 min, com o PTC em ~60 %.

## 5. Como usar

```
cd plataforma
docker compose up -d --build --wait          sobe tudo, inclusive o simulador
http://localhost:8080                        página: verdade × medida × plataforma, botões do mundo
docker logs -f estufa-simulada               eventos: comandos, mudanças, ações do mundo
python simulador/testar_simulador.py         o teste de aceitação (≈ 2 min; volta ao normal no fim)
```

Variáveis no `.env`: `ACELERACAO` (1 nos experimentos), `WATCHDOG_S` (60), `T_SALA` (18, 25 ou 30).

## 6. A conferir depois

- E7: o controlador repete o setpoint a cada ≤ 30 s (metade do *watchdog*), escolhe o alvo pelo perfil e pode
  compensar o erro de regime.
- E10: a página já expõe a verdade (`GET /estado`); o gêmeo deve usá-la só na **validação**, nunca como entrada.
- E11: os ensaios usam `SEMENTE` fixa para repetir o ruído, e a aceleração 1×.
- Não simulado: estratificação (nó único), umidade da câmara além da da sala, efeito no ABS (*warping*).
