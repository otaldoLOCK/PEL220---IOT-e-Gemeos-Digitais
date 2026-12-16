# Experimentos (E11)

> Etapa E11 do roteiro. Roteiros e dados brutos em `experimentos/`: `bancada.py` (X2, X4), `x1_latencia.py`,
> `x3_robustez.py`, `figuras.py` (gera as figuras dos CSVs), `tabelas.py` (gera as tabelas dos CSVs) e
> `dados/*.csv`. Hipóteses, baselines e métricas vêm de `docs/arquitetura.md`, seções 1.4 a 1.6.

## 0. Para quem vai escrever o artigo

**Resumo em prosa.** Quatro experimentos respondem às perguntas do projeto, cada um com hipótese, baseline, métrica,
número de repetições e dados brutos em CSV. Os resultados vêm em **mediana e p95**, com *n* declarado.

- **X2 — fechar basta?** Não. Só fechando a estufa (B1), com a mesa a 100 °C, a câmara se estabiliza em **36,9 °C**
  com a sala a 25 °C (31,0 °C a 18 °C; 41,1 °C a 30 °C), longe dos 50 °C do ABS. Com o sistema (S), a câmara chega a
  48 °C em **24,5 min** e fica **100 %** do tempo de impressão dentro de 50 ± 2 °C, com oscilação de **0,17 °C** pico
  a pico. Um termostato simples (B2) chega no mesmo tempo, porque os dois aquecem a toda potência, mas oscila
  **3,74 °C**, acima do limite de 2 °C do RNF-05. Com a sala a 18 °C, nenhum dos dois chega em 30 min (36,9 min).
- **X1 — a porta desliga o aquecedor a tempo?** Sim, pelo intertravamento local: **493 ms** de mediana e
  **958 ms** de p95 (*n* = 40), limitados pelo ciclo de 1 s do nó simulado. Se a decisão passasse pela plataforma, a
  mediana seria de **1490 ms**, e o p95 de **1950 ms**, no limite dos 2 s do RNF-03; um dos 40 ensaios passou dele.
  É o número que justifica a decisão de deixar a segurança no nó.
- **X4 — e uma porta aberta por 30 s?** A câmara cai **1,44 °C** (mediana; p95 1,90 °C) e **nunca sai** da faixa de
  ± 2 °C. O RNF-09 pede queda ≤ 5 °C e volta à faixa em ≤ 5 min: cumprido com folga. O termostato B2 parece igual ou
  melhor nesse ensaio, e a razão é desconfortável: ele **não desliga o aquecedor com a porta aberta**.
- **X3 — e se a plataforma cair?** A segurança e o controle não dependem dela. Com o **Orion parado**, a porta aberta ainda
  corta o PTC em 165 a 959 ms (6 de 6 ensaios); numa parada de 90 s, o watchdog do nó desliga o aquecimento sozinho
  depois de ~52 s sem comandos, e o sistema volta ao normal em ~4 s quando o Orion religa. Com o **Cygnus parado**, o
  controle nem percebe; o histórico perde o tempo da parada, mais 6 a 15 s (o buraco de 30, 60 e 120 s de
  parada dá 38–41, 69–75 e 128–131 s), porque o Orion não guarda as notificações que falharam.

Os experimentos térmicos (X2, X4) rodam numa **bancada** que importa a física, os sensores e o nó do próprio
simulador e reproduz as regras do controlador. Assim, 150 ensaios de 2 a 3 h de processo levam 26 s. A bancada
concorda com a plataforma inteira: 24,5 min até 48 °C na bancada, contra 24,0 e 23,1 min medidos pela plataforma na
E10. Os experimentos que medem a plataforma (X1, X3) rodam nela, a 1×, em tempo real.

**Glossário.**

| Termo | Significado |
|---|---|
| baseline | a configuração contra a qual se compara: sem ela, "funcionou" não diz quanto o sistema acrescenta |
| B0, B1, B2, S | sem estufa; estufa fechada sem aquecedor; termostato liga/desliga; o sistema proposto (arquitetura §1.5) |
| mediana | o valor do meio: metade dos ensaios fica abaixo; não se deixa levar por um ensaio estranho, como a média |
| p95 | o valor abaixo do qual ficam 95 % dos ensaios: diz como é "um dia ruim", que é o que um requisito precisa |
| *n* | quantos ensaios entraram no número |
| bancada | o programa que roda a física e o nó do simulador sem relógio real, para muitas repetições |
| semente | o número que fixa o ruído dos sensores e a tolerância de fábrica de S1 e S2 sorteados num ensaio |
| faixa | alvo ± 2 °C (RNF-02) |

## 1. As fichas

**Figura E11-5.** Como cada hipótese vira um experimento, uma métrica e um requisito. As caixas amarelas mostram onde o experimento
roda: na bancada (térmicos, muitas repetições) ou na plataforma inteira a 1× (latência e robustez).

```mermaid
flowchart LR
    subgraph BAN["Bancada: física e nó do simulador, sem relógio real"]
        direction TB
        X2["<b>X2</b> aquecimento do ABS<br/>S × B1 × B2 · n = 30 cada"]
        X4["<b>X4</b> porta aberta 30 s<br/>S × B2 · n = 30 cada"]
    end
    subgraph PLA["Plataforma inteira, a 1×"]
        direction TB
        X1["<b>X1</b> latência porta → PTC<br/>local × plataforma · n = 40"]
        X3["<b>X3</b> Cygnus e Orion parados<br/>3 por condição"]
    end
    H1["H1 fechar não basta"] --> X2
    H2["H2 o controle basta"] --> X2
    H3["H3 perturbação"] --> X4
    H4["H4 segurança no nó"] --> X1
    H4 --> X3
    X2 --> M2["M1 tempo até 48 °C · M2 equilíbrio<br/>M3 na faixa · M4 erro · M8 oscilação"]
    X4 --> M5["M5 queda e recuperação"]
    X1 --> M6["M6 latência"]
    X3 --> M7["buraco no histórico<br/>M6 e M7 sem plataforma"]
    M2 --> R1["RNF-01, 02, 05"]
    M5 --> R2["RNF-09"]
    M6 --> R3["RNF-03"]
    M7 --> R4["RNF-04, 07"]
```

| | X1 | X2 | X3 | X4 |
|---|---|---|---|---|
| **Pergunta** | a porta desliga o aquecedor a tempo, sem depender da rede? | fechar basta? o controle melhora o quê? | o que a queda da plataforma afeta? | quanto uma porta aberta perturba? |
| **Hipótese** | H4: ≤ 2 s (p95), decidido no nó | H1: B1 fica em ~37 °C; H2: S chega a 48 °C em ≤ 30 min e fica ≥ 95 % na faixa | H4: a segurança não depende da plataforma; o histórico perde só o tempo parado | H3: cai ≤ 5 °C e volta à faixa em ≤ 5 min |
| **Variável independente** | caminho: local × plataforma | configuração: B1, B2, S; sala 18, 25, 30 °C | componente parado (Cygnus, Orion) e duração | configuração: B2, S; sala 18, 25, 30 °C |
| **Métricas** | M6: latência (ms) | M1, M2, M3, M4, M7, M8 | buraco no histórico, M6 e M7 durante a parada, watchdog | M5: queda e recuperação |
| **Baseline** | decisão pela plataforma | **B1** (principal), B2; B0 de referência | sistema completo no ar | B2 |
| **Repetições** | *n* = 40 | 10 sementes × 3 salas = **30** por configuração | 3 por condição (5 condições) | 30 por configuração |
| **Onde** | plataforma, 1× | bancada | plataforma, 1× | bancada |
| **Roteiro** | `x1_latencia.py` | `bancada.py` | `x3_robustez.py` | `bancada.py` |
| **Dados** | `dados/x1_latencia.csv` | `dados/x2_resumo.csv`, `x2_series.csv` | `dados/x3_robustez.csv` | `dados/x4_resumo.csv`, `x4_series.csv` |
| **Requisitos** | RF-04, RNF-03 | RF-02, RNF-01, 02, 05 | RNF-04, RNF-07 | RF-04, RNF-09 |

**Procedimento comum dos ensaios térmicos (X2, X4).** A tarefa ABS começa com a câmara na temperatura da sala; a
mesa (100 °C) e o aquecimento começam juntos (o procedimento que a E10 mostrou ser necessário). A "impressão" vai de
30 min, o limite do RNF-01, até 3 h, igual para todas as configurações; o "regime" é a última hora. As métricas usam a
temperatura **verdadeira** da câmara, a que importa para a peça, e não a medida. No X4, a porta abre aos 90 min,
com a impressão em regime.

**A bancada (`experimentos/bancada.py`).** Importa `fisica.py` e `dispositivos.py` do simulador, sem copiar nada, e
roda o laço de 1 s sem relógio real. O controlador entra pelas suas regras térmicas, reproduzidas do
`controlador.py`: alvo + correção lenta do erro de regime, alívio pela exaustão, e o alvo mandado ao nó a cada 5 s.
O B2 é um termostato que lê só S1, liga abaixo de 48 °C e desliga acima de 52 °C, sem intertravamento de porta. A
semente sorteia o ruído dos sensores e a tolerância de fábrica de S1 e S2 (± 0,3 °C), como numa outra unidade. **Uma
limitação:** a física é determinística, então, dentro da mesma sala, as sementes quase não mudam o resultado
(mediana ≈ p95). A variação que importa está entre as salas, e as tabelas mostram cada sala separada.

**Bancada × plataforma.** Com a sala a 25 °C, o tempo até 48 °C dá 24,5 min na bancada e 24,0 e 23,1 min nas duas
rodadas da validação da E10, feitas pela plataforma inteira (`docs/gemeo-digital.md`, Tabela E10-1). A diferença
vem da câmara começar a 26 °C na plataforma.

## 2. X2 — aquecimento e estabilidade do ABS

**Figura E11-1.** Curvas de aquecimento com a sala a 25 °C, mediana de 10 ensaios por configuração. B0 é a
impressora aberta: a câmara fica na temperatura da sala. B1 (só fechar) se estabiliza em ~37 °C. B2 (termostato)
chega no mesmo tempo que S, mas oscila de 48 a 52 °C. S fica em 50 °C. A faixa azul é o alvo ± 2 °C.

![Figura E11-1](figuras/E11-1.png)

**Tabela X2.** Mediana / p95; *n* = 10 por sala, 30 no total.

| Config. | Sala | M1 até 48 °C (min) | M2 equilíbrio (°C) | M3 na faixa (%) | M4 erro médio (°C) | M4 desvio máx. (°C) | M8 pico a pico (°C) | M7 câmara máx. (°C) |
|---|---|---|---|---|---|---|---|---|
| B1 | 18 °C | não chega | 31,0 / 31,0 | 0,0 / 0,0 | 19,89 / 19,89 | 23,9 / 23,9 | 0,20 / 0,20 | 31,0 / 31,0 |
| B1 | 25 °C | não chega | 36,9 / 36,9 | 0,0 / 0,0 | 13,93 / 13,93 | 17,6 / 17,6 | 0,18 / 0,18 | 36,9 / 36,9 |
| B1 | 30 °C | não chega | 41,1 / 41,1 | 0,0 / 0,0 | 9,66 / 9,66 | 13,1 / 13,1 | 0,17 / 0,17 | 41,1 / 41,1 |
| B1 | **todas** | não chega | 36,9 / 41,1 | 0,0 / 0,0 | 13,93 / 19,89 | 17,6 / 23,9 | 0,18 / 0,20 | 36,9 / 41,1 |
| B2 | 18 °C | 36,9 / 36,9 | 49,7 / 50,0 | 95,3 / 95,3 | 1,06 / 1,08 | 5,2 / 5,2 | 3,74 / 3,82 | 52,0 / 52,2 |
| B2 | 25 °C | 24,5 / 24,5 | 49,6 / 49,9 | 99,3 / 100,0 | 0,95 / 0,97 | 2,0 / 2,1 | 3,74 / 3,80 | 52,1 / 52,2 |
| B2 | 30 °C | 17,8 / 17,8 | 49,3 / 49,5 | 98,8 / 100,0 | 0,94 / 0,98 | 2,1 / 2,2 | 3,75 / 3,80 | 52,1 / 52,2 |
| B2 | **todas** | 24,5 / 36,9 | 49,5 / 49,9 | 98,0 / 100,0 | 0,96 / 1,08 | 2,1 / 5,2 | 3,74 / 3,81 | 52,1 / 52,2 |
| S | 18 °C | 36,9 / 36,9 | 49,9 / 50,0 | 95,3 / 95,3 | 0,32 / 0,41 | 5,2 / 5,2 | 0,17 / 0,20 | 50,1 / 50,3 |
| S | 25 °C | 24,5 / 24,5 | 49,8 / 50,0 | 100,0 / 100,0 | 0,15 / 0,23 | 0,5 / 0,7 | 0,17 / 0,21 | 50,5 / 50,8 |
| S | 30 °C | 17,8 / 17,8 | 49,9 / 50,0 | 100,0 / 100,0 | 0,15 / 0,30 | 0,5 / 0,7 | 0,16 / 0,21 | 50,7 / 50,9 |
| S | **todas** | 24,5 / 36,9 | 49,9 / 50,0 | 100,0 / 100,0 | 0,20 / 0,38 | 0,6 / 5,2 | 0,17 / 0,21 | 50,5 / 50,8 |

**Leitura.**
- **H1 confirmada:** sem aquecedor, a câmara se estabiliza onde o modelo previu (arquitetura §1.4): 31,0, 36,9 e
  41,1 °C, contra ~31, ~37 e ~41 °C previstos. "Fechar basta" é falso para o ABS.
- **H2 confirmada a 25 °C e a 30 °C:** 24,5 e 17,8 min até 48 °C; 100 % na faixa. **Falha a 18 °C:** 36,9 min, e
  95,3 % na faixa (a impressão começa aos 30 min, antes de a câmara chegar). O RNF-01 fala da sala a 25 °C; numa sala
  fria, o procedimento é pré-aquecer mais cedo.
- **O que o controle acrescenta ao termostato** não é velocidade (os dois aquecem a 200 W até perto do alvo), mas
  **estabilidade:** 0,17 °C de oscilação contra 3,74 °C (RNF-05 pede ≤ 2 °C), e erro médio de 0,20 °C contra 0,96 °C.
  A temperatura máxima também fica menor (50,5 contra 52,1 °C).
- **M7:** a câmara nunca passa de 50,9 °C (p95) em S; o limite do RNF-04 é 55 °C.

## 3. X4 — porta aberta por 30 s durante a impressão

**Figura E11-3.** Porta aberta por 30 s aos 90 min, sala a 25 °C, mediana de 10 ensaios. S cai 1,4 °C e volta ao
valor de antes em ~3 min, sem sair da faixa. B2 continua oscilando: o efeito da porta se mistura ao ciclo do
termostato.

![Figura E11-3](figuras/E11-3.png)

**Tabela X4.** Mediana / p95; *n* = 10 por sala, 30 no total.

| Config. | Sala | M5 queda (°C) | M5 volta à faixa (min) | volta a ± 0,5 °C de antes (min) |
|---|---|---|---|---|
| B2 | 18 °C | 1,29 / 1,31 | 0,5 / 1,3 | 2,0 / 2,1 |
| B2 | 25 °C | 2,57 / 2,81 | 0,0 / 0,0 | 0,8 / 0,9 |
| B2 | 30 °C | 0,53 / 1,34 | 0,0 / 0,6 | 0,0 / 0,2 |
| B2 | **todas** | 1,29 / 2,67 | 0,0 / 1,1 | 0,8 / 2,0 |
| S | 18 °C | 1,89 / 1,90 | 0,1 / 0,4 | 4,2 / 4,5 |
| S | 25 °C | 1,44 / 1,45 | 0,0 / 0,0 | 3,0 / 3,3 |
| S | 30 °C | 1,12 / 1,13 | 0,0 / 0,0 | 2,3 / 2,8 |
| S | **todas** | 1,44 / 1,90 | 0,0 / 0,4 | 3,0 / 4,3 |

**Leitura.**
- **H3 confirmada:** a queda fica bem abaixo de 5 °C (p95 de 1,90 °C) e a câmara não sai da faixa, então a "volta à
  faixa" do RNF-09 é imediata. A medida que discrimina é a volta ao valor de antes (± 0,5 °C): 3,0 min (p95 4,3).
- **O termostato parece melhor, e não é.** B2 cai às vezes menos (depende de em que ponto do ciclo a porta abre) e se
  recupera mais rápido porque **mantém o PTC ligado com a porta aberta**, soprando ar a ~85 °C na direção de quem
  mexe na impressora. S corta o PTC em menos de 1 s (X1) e retoma em rampa de 1 °C/min depois de fechar. A
  recuperação mais lenta é o preço da segurança, e cabe no requisito.

## 4. X1 — latência da porta aberta até o aquecedor desligado

**Figura E11-2.** Cada ponto é uma abertura da porta (*n* = 40), medida na plataforma inteira a 1×. Em azul, o
intertravamento local do nó; em laranja, quanto levaria se a decisão viesse pela plataforma (o controlador saber da
porta e mandar o comando de volta). A linha vermelha é o limite do RNF-03.

![Figura E11-2](figuras/E11-2.png)

**Tabela X1.** Mediana / p95 / máximo, em ms; *n* = 40 aberturas.

| Caminho | Mediana | p95 | Máx. |
|---|---|---|---|
| local: porta → nó corta o PTC | 493 | 958 | 1011 |
| porta → o controlador sabe (DOOR_OPEN) | 922 | 1430 | 1577 |
| comando no Orion → o nó aplica | 628 | 892 | 932 |
| **pela plataforma** (as duas somadas) | 1490 | 1950 | 2029 |

**Como foi medido.** Com uma tarefa ABS aquecendo, o roteiro abre a porta no simulador e consulta o nó e o
controlador a cada ~10 ms, em tempo real. "Pela plataforma" soma duas medidas do mesmo ensaio: da abertura até o
controlador entrar em DOOR_OPEN (nó → MQTT → IoT Agent → Orion → notificação) e de um comando mandado ao Orion, com o
mesmo `PATCH` do controlador, até o nó aplicá-lo (Orion → IoT Agent → MQTT → nó). O comando de teste é a exaustão a
5 %, que segue o mesmo caminho de um setpoint 0 sem atrapalhar o aquecimento. Antes de cada abertura, uma espera
sorteada (0 a 1 s) muda a fase em relação ao ciclo do nó.

**Leitura.**
- **H4 confirmada para o caminho local:** p95 de 958 ms, abaixo de 2 s. A latência local é **uniforme entre 0 e 1 s**
  porque o nó simulado tem um ciclo de 1 s: a porta abre em algum ponto do ciclo e o corte vem no próximo. No ESP32,
  o ciclo de controle será bem mais curto e a latência local, menor.
- **Pela plataforma, o p95 fica em 1950 ms, no limite**, e um ensaio passou de 2 s (2029 ms). Além disso, esse
  caminho **não existe sem rede** (X3). É a medida que sustenta a decisão de pôr o intertravamento no nó.
- Os dois saltos da plataforma pesam parecido: ~0,9 s até o controlador saber e ~0,6 s para o comando descer.

## 5. X3 — robustez: Cygnus e Orion parados

**Figura E11-4.** O maior buraco no histórico contra a duração da parada, três ensaios por condição (alguns pontos
se sobrepõem). A linha pontilhada é "buraco = parada": todos os pontos ficam um pouco acima dela.

![Figura E11-4](figuras/E11-4.png)

**Tabela X3.** Uma linha por ensaio.

| Parada | Duração (s) | # | Buraco no histórico (s) | Porta: corte (ms) | Watchdog: PTC off após (s) | T máx. (°C) | Plataforma de volta (s) | Controlador depois |
|---|---|---|---|---|---|---|---|---|
| Cygnus | 30 | 1 | 38,4 | — | — | — | 4,3 | tarefa mantida |
| Cygnus | 30 | 2 | 41,2 | — | — | — | 4,2 | tarefa mantida |
| Cygnus | 30 | 3 | 39,1 | — | — | — | 3,1 | tarefa mantida |
| Cygnus | 60 | 1 | 75,2 | — | — | — | 3,1 | tarefa mantida |
| Cygnus | 60 | 2 | 68,9 | — | — | — | 3,2 | tarefa mantida |
| Cygnus | 60 | 3 | 69,2 | — | — | — | 3,1 | tarefa mantida |
| Cygnus | 120 | 1 | 129,1 | — | — | — | 4,2 | tarefa mantida |
| Cygnus | 120 | 2 | 131,3 | — | — | — | 3,2 | tarefa mantida |
| Cygnus | 120 | 3 | 128,0 | — | — | — | 3,1 | tarefa mantida |
| Orion | 30 | 1 | 36,0 | 770 | não disparou | 44,45 | 2,0 | HEATING |
| Orion | 30 | 2 | 37,1 | 959 | não disparou | 44,65 | 1,0 | HEATING |
| Orion | 30 | 3 | 37,0 | 165 | não disparou | 44,82 | 4,1 | HEATING |
| Orion | 90 | 1 | 98,8 | 279 | 53,0 | 44,99 | 3,1 | HEATING |
| Orion | 90 | 2 | 98,8 | 182 | 52,9 | 45,17 | 4,1 | HEATING |
| Orion | 90 | 3 | 98,7 | 231 | 51,8 | 45,62 | 4,1 | HEATING |

**Como foi medido.** Com uma tarefa ABS aquecendo a 1×, o roteiro para o contêiner com `docker stop` e o religa com
`docker start` (os dados persistem, decisão 0003). O buraco é o maior intervalo entre duas linhas consecutivas da
temperatura de S1 no MySQL, numa janela de 30 s antes da parada até 40 s depois da volta. Com o Orion parado, a porta
abre aos 10 s de parada, por 10 s, e o roteiro mede o corte consultando o nó a cada ~50 ms.

**Leitura.**
- **H4 confirmada:** sem o Orion, o intertravamento da porta funcionou em todos os 6 ensaios, com latência na mesma
  faixa do X1 (0 a 1 s, o ciclo do nó). A segurança não passa pela plataforma.
- **O watchdog funciona como projetado:** nas paradas de 90 s, o nó ficou sem comando por 60 s (o último setpoint
  chegou ~8 s antes da parada) e desligou o PTC sozinho (interlock `comms`) aos 51,8 a 53,0 s de parada. Ele não
  trava: quando os comandos voltam, o aquecimento retoma. Nas paradas de 30 s, o watchdog não chegou a disparar.
- **M7:** a câmara chegou a no máximo 45,6 °C durante as paradas (estava aquecendo); sem comando, ela não sobe
  sozinha, porque o nó segue o último alvo e, depois de 60 s, desliga.
- **O controlador não perdeu a tarefa** em nenhum ensaio (continuou em HEATING), e a plataforma voltou a ter o dado
  fresco 1 a 4 s depois de o Orion religar.
- **O histórico perde o tempo parado e não recupera.** O buraco é a parada mais 6 a 15 s: o tempo de o contêiner subir
  e o intervalo de 5 s entre publicações. Não há fila nem reenvio (decisão da E8). Para o artigo, é a perda que se
  aceita em troca de simplicidade; um painel com a "idade do dado" mostra quando ela acontece.

## 6. Ameaças à validade

- **Simulação, não protótipo.** Todos os números vêm do simulador (decisão 0005). A física é um modelo de nó único
  com parâmetros do projeto, não medidos numa estufa real. Os números dizem que o projeto é coerente com o modelo; a
  validação física fica para o protótipo.
- **Pouca variação entre sementes.** A bancada varia o ruído e a tolerância dos sensores, não a física. Por isso o
  *n* = 30 tem pouca dispersão dentro de uma sala; a dispersão relevante está entre as salas.
- **Latência local do simulador.** O ciclo de 1 s do nó simulado define a latência local. É um limite superior para o
  ESP32, não uma medida dele.
- **Bancada × controlador.** A bancada reproduz as regras térmicas do controlador, não o programa inteiro; a
  concordância com a plataforma (24,5 contra 24,0 e 23,1 min) foi conferida num ponto só (sala a 25 °C).

## 7. Como reproduzir

```
python experimentos/bancada.py           X2 e X4 na bancada (~30 s); não precisa da plataforma
python experimentos/x1_latencia.py       X1 na plataforma, a 1× (~12 min; --n 40)
python experimentos/x3_robustez.py       X3 na plataforma, a 1× (~25 min; para e religa o Cygnus e o Orion)
python experimentos/figuras.py           figuras E11-1 a E11-4 a partir dos CSVs (precisa do matplotlib)
python experimentos/tabelas.py           as tabelas deste documento a partir dos CSVs
```

## 8. A conferir depois

- Repetir o X1 no ESP32 real, para medir a latência local de verdade.
- Variar a física na bancada (UA e C ± 10 %, vedação, sala) para ter dispersão dentro de cada sala.
- Procedimento para sala fria (18 °C): pré-aquecer mais cedo ou aceitar ~37 min.
