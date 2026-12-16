# Gêmeo digital da estufa (E10)

> Etapa E10 do roteiro. Arquivos: o serviço `gemeo` do `plataforma/docker-compose.yml` e a pasta
> `plataforma/gemeo/` (`gemeo.py`, `testar_gemeo.py`, `resultado_validacao_5x.json`). Entidade: `EnclosureTwin:001`
> (`docs/modelo-de-dados.md`, §2.3). Painel: faixa 4 do Grafana (`docs/painel.md`).

## 0. Para quem vai escrever o artigo

**Resumo em prosa.** O gêmeo digital é um serviço que roda o modelo térmico da estufa em paralelo com ela. Ele só
sabe o que chega à plataforma: a temperatura dos dois sensores da câmara, a potência que o nó entregou ao PTC, as
portas, a exaustão, o damper e o estado da tarefa. Não lê a "verdade" do simulador, para que o mesmo serviço funcione
com o ESP32 real. Com isso ele produz três coisas:

1. um **espelho**: o modelo alimentado pelas entradas medidas, nunca corrigido pela medida, que mostra se o modelo
   explica a estufa;
2. uma **previsão**: a temperatura daqui a 10 min e o tempo até a câmara chegar a alvo − 2 °C, simulando a lei de
   controle do nó;
3. uma **estimativa da sala**, que nenhum sensor mede.

O resultado vai para a entidade `EnclosureTwin:001` no Orion, entra no histórico pelo Cygnus e aparece no painel.

A validação teve dois ensaios: o aquecimento do ABS com a mesa, seguido de 20 min de impressão (a 5×), e uma porta
aberta por 30 s durante a impressão (a 1×). Mediram-se o erro do espelho, o erro da previsão e a sincronização: **14 de
14 verificações passaram**, com o espelho a 0,52 °C RMS no aquecimento e 0,36 °C RMS na porta aberta, o tempo até o
alvo previsto com 1 % de erro e o dado no Orion com idade mediana de 2,8 s (seção 4). Uma rodada a 10× ensinou por que
o relógio muito acelerado não serve para validar: a publicação do nó a cada 5 s reais vira 50 s de processo, e uma
porta aberta por 30 s cabe entre duas publicações. O gêmeo também revelou dois resultados da estufa. O primeiro: **sem
a mesa quente, o pré-aquecimento até 48 °C leva cerca de 44 min**, acima dos 30 min do RNF-01; com a mesa aquecendo
junto, leva 24 min. O segundo: um defeito no nó, que guardava uma rampa velha e atrasava a tarefa seguinte (seção 5). Pela classificação de Kritzinger et al. (2018), o sistema é um **gêmeo digital**: os dados sobem e os
comandos descem sem humano no meio. O serviço do modelo, sozinho, é uma **sombra digital**, porque ainda não comanda
nada. Na escala de Madni et al. (2019), o conjunto está no **nível 2 (gêmeo digital)**, com um traço do nível 3: a
sala é aprendida em operação.

**Glossário.**

| Termo | Significado |
|---|---|
| entidade física | a estufa: câmara, PTC, portas, ventiladores, mesa da impressora |
| entidade virtual | o modelo térmico de nó único, `C·dT/dt = P + k·(T_mesa − T) − UA_ef·(T − T_sala)` |
| espelho | o modelo rodando com as entradas medidas, sem ser corrigido; o erro dele mede o modelo |
| previsão | o modelo rodando para a frente a partir da medida de agora, com a lei de controle do nó |
| horizonte | quanto à frente a previsão olha: 600 s |
| sincronização | quão atual é o que o gêmeo sabe: a idade do dado e a diferença entre o Orion e a verdade |
| "três visões" | verdade do simulador × o que o dispositivo mede × o que o Orion mostra (Aula 8) |
| modelo, sombra, gêmeo | as classes de Kritzinger et al. (2018), pelo sentido e pela automação dos fluxos de dados |
| RMS | raiz do erro quadrático médio: um "erro típico" que pesa mais os erros grandes |

## 1. O canvas do gêmeo

**Figura E10-1.** O canvas do gêmeo: a entidade física, a entidade virtual, os dados que as ligam, os serviços que o
gêmeo oferece e quem os usa. As setas cheias são automáticas. Os dados sobem pela plataforma; os comandos descem pelo
controlador. O gêmeo lê a plataforma e escreve só na sua entidade.

```mermaid
flowchart LR
    fis["<b>Entidade física</b><br/>estufa + Creality Hi<br/>nó ESP32 (simulado):<br/>sensores, lei de controle,<br/>intertravamentos"]
    ori["<b>Orion</b><br/>o presente"]
    hist["<b>Cygnus + MySQL</b><br/>o passado"]
    gem["<b>Entidade virtual: o gêmeo</b><br/>modelo térmico de nó único<br/>espelho · previsão · sala"]
    ctl["<b>Controlador</b><br/>máquina de estados"]
    usu["<b>Usuário</b><br/>painel e página da tarefa"]
    fis -- "medidas a cada 5 s" --> ori
    ori -- "notificações" --> gem
    gem -- "EnclosureTwin:001" --> ori
    ori -- "notificações" --> ctl
    ctl -- "setpoint, exaustão" --> ori
    ori -- "comandos" --> fis
    ori --> hist --> usu
    usu -- "material, iniciar,<br/>confirmar" --> ctl
```

| Bloco do canvas | Nesta estufa |
|---|---|
| Entidade física | a estufa, a impressora e o nó; aqui o nó é simulado (decisão 0005), com o mesmo contrato MQTT do ESP32 |
| Entidade virtual | o modelo de nó único da decisão 0005, com os parâmetros do projeto |
| Dados físico → virtual | temperatura de S1 e S2, potência do PTC, alvo ativo, portas, exaustão, damper, modo e alvo da tarefa, mesa do perfil; a cada 5 s ou a cada evento |
| Dados virtual → físico | nenhum direto do modelo; os comandos vêm do controlador, pelo Orion |
| Serviços | espelho (validação contínua), previsão a 10 min, tempo até alvo − 2 °C, sala estimada, idade do dado |
| Sincronização | subscrição do Orion; a idade do dado é publicada (`syncAge`) e medida na seção 4 |
| Usuários | quem imprime (painel e página da tarefa); quem avalia o projeto (histórico e validação) |

## 2. O que o gêmeo sabe e o que ele supõe

**Figura E10-2.** As três saídas do gêmeo e de onde vem cada entrada. O espelho usa a potência **medida**; a previsão
usa a **lei do nó** (proporcional + antecipação). A verdade do simulador fica de fora: só o teste a lê, para medir.

```mermaid
flowchart LR
    ent["<b>Entradas</b>: só o que está no Orion<br/>T de S1 e S2 · potência do PTC<br/>alvo ativo · porta, exaustão, damper<br/>modo, alvo e mesa da tarefa<br/><i>suposição: mesa quente com a impressão confirmada</i>"]
    esp["<b>1. Espelho</b><br/>potência medida, porta, exaustão, damper, mesa<br/>sem correção pela medida<br/>reinicia a cada nova tarefa"]
    prev["<b>2. Previsão</b><br/>parte da T medida agora<br/>simula a lei do nó com o alvo ativo<br/>600 s à frente e até alvo − 2 °C"]
    sala["<b>3. Sala estimada</b><br/>T da câmara em IDLE,<br/>tudo desligado, parada há 10 min"]
    tw["<b>EnclosureTwin:001</b><br/>mirrorTemperature · mirrorError<br/>predictedTemperature · timeToTarget<br/>modelError · ambientTemperature · syncAge"]
    ent --> esp & prev & sala
    esp & prev & sala --> tw
```

**Uma ressalva honesta.** O simulador usa o mesmo modelo de nó único, com os mesmos parâmetros. Por isso, validar o
gêmeo contra o simulador **não valida a física**: valida a implementação, a sincronização e as suposições sobre o que
a plataforma não mostra (a mesa e a sala). O espelho erra porque as entradas chegam amostradas, a potência relatada
é a média pedida e não o liga-desliga do SSR, e a mesa e a sala são supostas. Validar a física exige o protótipo real
(E14, fora do prazo). Fica como limitação no artigo.

## 3. Classificação e maturidade

**Kritzinger et al. (2018)** separam três classes pelo fluxo de dados entre o físico e o digital:

| Classe | Físico → digital | Digital → físico | Esta estufa |
|---|---|---|---|
| Modelo digital | manual | manual | o wireframe e o modelo das etapas E1–E3 |
| Sombra digital | **automático** | manual | o serviço `gemeo` sozinho: lê automaticamente, mas não comanda |
| Gêmeo digital | **automático** | **automático** | **o sistema**: o nó publica sozinho; o controlador comanda pelo Orion, sem humano no meio (E7) |

O critério do roteiro é "o controlador comanda a estufa pela plataforma sem humano no meio". Ele vale desde a E7,
testado com o laço fechado (31/31) e com o controlador parado. Dizendo com honestidade: **o que fecha o laço é a
máquina de estados do controlador, não o modelo**. A previsão do modelo informa o usuário, mas ainda não muda nenhum
comando. O passo que faria o próprio modelo fechar o laço é o controlador usar o `timeToTarget`, por exemplo para
encerrar cedo um pré-aquecimento que o gêmeo prevê que não chega ao alvo, em vez de esperar 45 min. Fica como
evolução.

**Maturidade.** A escala da disciplina (`maturidade.md`) não foi publicada no Moodle (roteiro, "Material de apoio que
falta"). O substituto é a escala de quatro níveis de Madni, Madni e Lucero (2019):

| Nível | Definição resumida | Evidência nesta estufa |
|---|---|---|
| 1. Pré-gêmeo | protótipo virtual, antes do sistema físico, para reduzir risco | o wireframe e o modelo térmico das etapas E1–E3 |
| **2. Gêmeo digital** | modelo ligado ao sistema físico, atualizado com os dados de operação, apoiando decisões | **atingido**: espelho e previsão alimentados pela plataforma, erro medido (seção 4), resultado no painel |
| 3. Gêmeo adaptativo | aprende com a operação e se adapta (a interface, as preferências, os parâmetros) | **parcial**: a sala é aprendida em IDLE; os parâmetros UA e C ainda são fixos |
| 4. Gêmeo inteligente | aprendizado não supervisionado, autonomia para reconhecer padrões e agir | não atingido |

**Nível declarado: 2.** Para chegar ao 3: estimar UA e C online, a partir do próprio erro do espelho (mínimos
quadrados recursivos), e deixar o controlador usar a previsão.

**Referências** (para o artigo):
- KRITZINGER, W.; KARNER, M.; TRAAR, G.; HENJES, J.; SIHN, W. Digital Twin in manufacturing: A categorical literature
  review and classification. *IFAC-PapersOnLine*, v. 51, n. 11, p. 1016–1022, 2018. DOI: 10.1016/j.ifacol.2018.08.474.
- MADNI, A. M.; MADNI, C. C.; LUCERO, S. D. Leveraging Digital Twin Technology in Model-Based Systems Engineering.
  *Systems*, v. 7, n. 1, art. 7, 2019. DOI: 10.3390/systems7010007.

## 4. Validação e sincronização

**Como foi medido.** `plataforma/gemeo/testar_gemeo.py`, rodado **duas vezes** em 13/12/2026 (11h25 e 12h03), com
14/14 verificações nas duas; os números brutos da última ficam em `plataforma/gemeo/resultado_validacao_5x.json`. O teste lê a verdade do simulador só para medir; o gêmeo não a vê.
A "medida" é a média de S1 e S2 no Orion. Uma amostra por segundo real.

- **Ensaio A (5×):** tarefa ABS iniciada com a câmara a 26 °C; a impressão é mandada e confirmada no início (a mesa
  aquece junto). Vai do aquecimento até STABLE, depois 20 min de impressão. A previsão do tempo até 48 °C é a primeira
  feita depois da confirmação.
- **Ensaio B (1×):** imprimindo em regime, o espelho é reiniciado na medida; a porta fica aberta 30 s; depois, 10 min
  de recuperação.
- **Sincronização (1×):** 2 min imprimindo, uma consulta por segundo ao Orion e ao gêmeo.

**Tabela E10-1.** Validação do gêmeo contra a estufa simulada, nas duas rodadas.

| Grandeza | Rodada 1 | Rodada 2 | *n* (por rodada) | Critério |
|---|---|---|---|---|
| Espelho × medida, ensaio A (aquecimento + impressão), RMS | **0,52 °C** (máx. 1,22) | **0,46 °C** (máx. 1,06) | 544 · 543 | < 1 °C |
| Espelho × verdade do simulador, ensaio A, RMS | 0,36 °C | 0,35 °C | 544 · 543 | (referência) |
| Espelho × medida, ensaio B (porta aberta 30 s), RMS | **0,36 °C** (máx. 0,80) | **0,19 °C** (máx. 0,54) | 649 · 647 | < 1 °C |
| Queda com a porta aberta: medida · espelho | −1,61 · −1,48 °C | −1,95 · −1,58 °C | 1 evento | diferença < 1 °C |
| Tempo até 48 °C: previsto · medido | **23,6 · 24,0 min** (1 %) | **24,0 · 23,1 min** (4 %) | 1 tarefa | erro < 20 % |
| Previsão a 10 min imprimindo, erro mediano | **0,40 °C** | **0,41 °C** | 24 | < 0,5 °C |
| Até STABLE · RNF-01 (48 °C em ≤ 30 min, com a mesa) | 26,1 · **24,0 min** | 26,4 · **23,1 min** | 1 tarefa | ≤ 30 min |

**Tabela E10-2.** Sincronização (1×, publicação a cada 5 s); rodada 1 · rodada 2.

| Grandeza | Mediana | p95 | *n* |
|---|---|---|---|
| Idade do dado da câmara no Orion (agora − `dateObserved`) | **2,79 s** · 2,89 s | 5,36 s · 5,76 s | 118 · 116 |
| Idade do mesmo dado dentro do gêmeo (`syncAge`) | 2,79 s · 2,88 s | 5,36 s · 5,75 s | 118 · 116 |
| \|T no Orion − T verdadeira\| ("três visões") | 0,045 °C · 0,066 °C | 0,164 °C · 0,179 °C | 118 · 116 |

**Leitura.**
- A idade mediana de ~2,8 s é a metade do período de publicação (5 s): o atraso da plataforma é pequeno perto do
  período. O gêmeo vê o dado no mesmo instante que o Orion: a notificação não acrescenta atraso mensurável.
- A diferença entre o Orion e a verdade (p95 0,16 °C) é o ruído e o erro sistemático dos sensores simulados
  (DS18B20, ±0,5 °C): a plataforma não acrescenta erro.
- As duas rodadas concordam: a variação entre elas (0,46–0,52 °C no ensaio A) é menor que o erro dos sensores. Com
  uma tarefa por rodada, o tempo até o alvo tem *n* = 2 no total: é indicação, não estatística.
- O espelho erra mais contra a medida (0,46–0,52 °C) do que contra a verdade (0,35–0,36 °C): parte do "erro" é o próprio erro
  dos sensores. O viés (−0,32 °C na rodada 1, +0,02 °C na 2) vem da potência relatada a cada 5 s, que é a média pedida e não o
  liga-desliga do SSR, e da mesa suposta com a constante de tempo de 120 s.
- A previsão a 10 min erra 0,40 °C (mediana) em regime. Ela erra mais quando o modo muda dentro do horizonte
  (por exemplo, uma porta aberta), porque supõe o alvo e as entradas de agora mantidos.
- **Primeira rodada, a 10× e antes das correções** (`resultado_validacao_10x.json`, guardada como registro): espelho a
  1,49 °C RMS no ensaio A e 2,21 °C no B, e porta aberta vista como −0,5 °C na medida e −3,1 °C no espelho. A
  diferença para a rodada final vem da resolução do relógio acelerado, da falta da mesa e da rampa velha do nó.

**Ressalva.** Estes números validam a implementação, a sincronização e as suposições do gêmeo; não validam a física,
porque o simulador usa o mesmo modelo (seção 2).

## 5. Decisões tomadas nesta etapa

- **Serviço próprio, não dentro do controlador.** O gêmeo só lê e só escreve na sua entidade. Se ele cair, o controle
  não muda; se o controlador cair, o gêmeo continua mostrando o que acontece. Fecha a questão aberta da arquitetura.
- **O gêmeo não lê a verdade do simulador.** Só o teste a lê, para medir. Assim, o serviço é o mesmo com o ESP32 real.
- **Espelho sem correção, previsão com correção.** O espelho mede o modelo; a previsão, que parte da medida de agora,
  é o que serve ao usuário. Misturar os dois esconderia o erro do modelo.
- **A mesa está quente quando a impressão está confirmada.** A plataforma não mede a mesa. A suposição segue o
  procedimento que o próprio gêmeo mostrou ser necessário: o usuário manda imprimir e confirma junto com o início da
  tarefa, e a mesa aquece junto com a câmara. Sem a mesa, o ABS leva ~44 min até 48 °C (medido a 1×, numa primeira rodada), fora do RNF-01
  e no limite da janela de 45 min do pré-aquecimento, que abortou a tarefa.
- **A previsão conhece a rampa do nó.** Depois de uma porta aberta, o nó retoma o aquecimento em rampa de 1 °C/min
  (E6). A primeira versão da previsão segurava o alvo ativo de agora fixo e dizia "não chega" durante a rampa. Agora a
  previsão sobe o alvo do nó nesse ritmo até o da tarefa.
- **Um defeito do nó achado pelo gêmeo.** Na primeira rodada a 1×, o gêmeo dizia "não chega ao alvo", e o alvo ativo
  do nó subia a 1 °C/min a partir de 25 °C numa tarefa nova, sem porta nenhuma. A causa: uma rampa criada com o
  aquecedor desligado ficava guardada e era aplicada à tarefa seguinte, atrasando o aquecimento inteiro. Corrigido em
  `simulador/dispositivos.py` (a rampa só começa com aquecimento pedido e é descartada com o alvo 0). A mesma regra vale
  para o firmware do ESP32.
- **Relógio da validação.** A rodada a 10× mostrou que o relógio acelerado distorce a resolução da plataforma: o nó
  publica a cada 5 s reais, e a 10× uma porta aberta por 30 s cabe entre duas publicações. O aquecimento (lento) roda a
  5×, com uma amostra a cada 25 s de processo; a porta aberta e a sincronização rodam sempre a 1×.

## 6. Como usar

```
cd plataforma
docker compose up -d --wait                       sobe tudo, inclusive o gemeo
http://localhost:5002/status                      estado do gêmeo (entradas, espelho, previsão, sala)
http://localhost:3000                             faixa 4 do painel: medida × espelho × previsão
python gemeo/testar_gemeo.py                      validação: aquecimento a 5×, porta e sincronização a 1× (~25 min)
```

## 7. A conferir depois

- E11: os ensaios X2 e X4 a 1× já trazem o espelho e a previsão no histórico; comparar com estes números.
- Procedimento: aquecer a mesa junto com a câmara (ou começar a impressão mais cedo) para cumprir o RNF-01.
- Evolução: o controlador usar o `timeToTarget`; estimar UA e C online (nível 3).
- Validar a física com o protótipo (E14).
