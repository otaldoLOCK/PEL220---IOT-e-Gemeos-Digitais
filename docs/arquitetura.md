# Arquitetura — Estufa inteligente para Creality Hi + CFS

> Descrição de arquitetura no formato ISO/IEC/IEEE 42010 (exemplo da Aula 2). **Status:** rascunho completo (etapas
> E1 e E2), aguardando revisão.

## 1. Problema, pergunta de pesquisa e requisitos

### 1.1 Problema

O ABS (e o ASA) empenam (*warping*) e trincam entre camadas quando a peça esfria de forma desigual. Por isso, os
fabricantes recomendam imprimir esses materiais em **câmara fechada e aquecida**, com ar parado entre ~40 e 50 °C.

A Creality Hi sai de fábrica **aberta**: o ar da câmara fica na temperatura da sala. Isso limita a impressora a
PLA e PETG. Além disso, ela não foi projetada para câmara quente: fonte, placa e tela ficam **dentro** do volume que
seria aquecido.

### 1.2 Pergunta de pesquisa

> **É possível imprimir materiais que exigem câmara aquecida, como o ABS, numa impressora aberta de fábrica,
> acrescentando uma estufa externa com controle ativo da temperatura interna?**

A impressão do ABS, em si, não pode ser medida aqui: o projeto é simulado e não há estufa construída. Por isso a
pergunta é respondida em duas partes:

| Parte | O que responde | Como |
|---|---|---|
| **(a) Condição** | A estufa **cria e mantém** a condição térmica que a literatura associa ao ABS sem warping, sem ultrapassar os limites da eletrônica da impressora? | medida na estufa simulada e na plataforma (experimentos E11) |
| **(b) Efeito** | Essa condição reduz o warping do ABS? | revisão da literatura (artigo, seção II), com referências com DOI |

O teste com impressão real de ABS e medida do empenamento fica como **trabalho futuro**: TRL 5, com a estufa
construída.

**Pergunta operacional** (a que os experimentos respondem com número):

> Depois de fechar a porta e iniciar uma tarefa de ABS, **em quanto tempo** a câmara entra na faixa de trabalho, **quanto
> tempo** da impressão ela passa nessa faixa e **como se recupera** de uma abertura de porta — comparada a só
> fechar a estufa, sem aquecedor?

### 1.3 Condição-alvo do ABS

Valores do perfil ABS em `config/limites.json` e em `docs/04-painel-perfis-e-tarefa.md`:

| Grandeza | Valor |
|---|---|
| Alvo da câmara | 50 °C (ajustável de 40 a 52 °C) |
| **Faixa de trabalho** | **alvo ± 2 °C** e nunca abaixo de 40 °C |
| Ar | parado (exaustão desligada) |
| Resfriamento após a impressão | rampa de −1 °C/min até 35 °C |
| Mesa | 100 °C (padrão do ABS), controlada pela impressora, nunca usada para aquecer a câmara (decisão 0001) |
| Limite da eletrônica da impressora | alerta a 55 °C, crítico a 60 °C |

### 1.4 Hipóteses

Valores previstos com o modelo térmico de `docs/01-estrutura.md`: UA ≈ 5,8 W/K, C ≈ 12 000 J/K, constante de tempo
τ = C/UA ≈ 34 min. A mesa fica **no padrão de cada material** (PLA 60 °C, PETG 80 °C, ABS 100 °C) e cede ao ar
k·(T_mesa − T_câmara), com k ≈ 1,1 W/K (decisão `docs/decisoes/0001`).

- **H1 — fechar não basta.** Com a estufa fechada **sem aquecedor**, só com a mesa a 100 °C, o equilíbrio do ABS é
  T = (UA·T_sala + k·T_mesa)/(UA + k):
  - **~37 °C** com a sala a 25 °C;
  - **~31 °C** com a sala a 18 °C;
  - **~41 °C** só com a sala a 30 °C, e mesmo assim abaixo do alvo de 50 °C.

  Chegar a esse equilíbrio leva cerca de 3τ, ou seja, **~1,7 h**. Para alcançar 50 °C só com a mesa, ela precisaria
  de ~180 °C, o que está descartado pela decisão 0001.
- **H2 — o controle ativo basta.** Com o PTC de 200 W controlado:
  - a câmara chega a 48 °C (alvo − 2) em **≤ 30 min** com a sala a 25 °C (a simulação do wireframe indica ~24 min);
  - fica **≥ 95 %** do tempo de impressão dentro de alvo ± 2 °C.
- **H3 — perturbação.** Uma abertura de porta de 30 s:
  - derruba a câmara em **≤ 5 °C**;
  - a temperatura volta à faixa em **≤ 5 min** depois de fechar.
- **H4 — segurança.**
  - Com porta aberta, o aquecedor desliga em **≤ 2 s (p95)**, decidido no dispositivo e sem depender da rede.
  - A câmara nunca passa de 55 °C durante a operação normal.

### 1.5 Baselines (contra o que comparar)

| Id | Configuração | Para quê |
|---|---|---|
| **B0** | impressora aberta, sem estufa (câmara = sala) | mostra o problema: é a situação de fábrica |
| **B1** | estufa **fechada, sem aquecedor**, mesa no padrão do material (só o calor da mesa) | **o baseline principal**: responde se "basta fechar" (H1) |
| **B2** | estufa com aquecedor e **termostato liga/desliga simples**: sem perfis, sem tarefa, sem plataforma, histerese larga | mostra o que o controle inteligente acrescenta em estabilidade, tempo e segurança |
| **S** | **o sistema proposto**: controlador com perfis e máquina de estados, pela plataforma FIWARE, com intertravamentos locais | — |

### 1.6 Métricas

Em todos os casos: **mediana e p95**, com *n* declarado.

| Id | Métrica | Unidade | Hipótese |
|---|---|---|---|
| M1 | tempo do fechamento da porta até alvo − 2 °C | min | H1, H2 |
| M2 | temperatura de equilíbrio da câmara | °C | H1 |
| M3 | % do tempo de impressão dentro de alvo ± 2 °C | % | H2 |
| M4 | erro médio absoluto e desvio máximo em relação ao alvo | °C | H2 |
| M5 | queda máxima e tempo de recuperação após porta aberta por 30 s | °C, min | H3 |
| M6 | latência porta aberta → aquecedor desligado | ms | H4 |
| M7 | temperatura máxima da câmara e da eletrônica | °C | H4 |
| M8 | oscilação pico a pico da câmara em regime | °C | B2 × S (decisão 0006) |

### 1.6.1 Experimentos previstos (detalhados em `docs/experimentos.md`, etapa E11)

| Exp. | O que compara | Hipótese | Métricas | Requisitos |
|---|---|---|---|---|
| **X1** | latência porta aberta → aquecedor desligado: intertravamento local × decisão pela plataforma | H4 | M6 | RF-04, RNF-03 |
| **X2** | aquecimento e estabilidade do ABS: **S × B1 × B2** (B0 como referência) | H1, H2 | M1–M4, M8 | RF-02, RNF-01, RNF-02, RNF-05 |
| **X3** | robustez: Orion ou Cygnus parados durante a impressão | H4 | M6, M7, perda no histórico | RNF-04, RNF-07 |
| **X4** | perturbação: porta aberta por 30 s durante a impressão | H3 | M5 | RF-04, RNF-09 |

**Variáveis do ensaio**
- Temperatura da sala: **18, 25 e 30 °C**.
- Repetições com sementes diferentes para o ruído dos sensores: **≥ 10 por condição**, ou seja, *n* ≥ 30 por configuração.
- M6 é medida em tempo real (relógio não acelerado), com *n* ≥ 30.

### 1.7 Requisitos

Cada requisito diz **como será verificado**. Os números E11-Xn apontam para os experimentos da seção 1.6.1.

**Funcionais**

| Id | Requisito | Verificação |
|---|---|---|
| RF-01 | Medir a temperatura e a UR da câmara e da CFS, o estado das portas e a fumaça, publicando na plataforma a cada ≤ 5 s | entidades atualizadas no Orion; idade do dado no painel |
| RF-02 | Aplicar o perfil do material escolhido (PLA, PETG, ABS) com alvo ajustável depois de iniciada a tarefa | ensaio por perfil (E11-X2) |
| RF-03 | Só aquecer com uma tarefa ativa; desligar se a impressão não for confirmada em 15 min ou se o tempo da tarefa acabar | ensaio de tarefa sem confirmação |
| RF-04 | Desligar o aquecedor ao abrir a porta da câmara e retomar ao fechar | E11-X1 / X4 |
| RF-05 | No fim do ABS, resfriar em rampa de −1 °C/min até 35 °C | ensaio ABS completo |
| RF-06 | Guardar o histórico de temperatura, UR, estados e comandos | consulta SQL no MySQL (Cygnus) |
| RF-07 | Mostrar num painel se a câmara está no alvo, quanto tempo levou para estabilizar e se a sílica da CFS satura | painel do Grafana |
| RF-08 | Aceitar comandos (alvo, iniciar e encerrar tarefa) pela plataforma, nunca direto no dispositivo | comando via `PATCH` no Orion |

**Não funcionais**

| Id | Requisito | Verificação |
|---|---|---|
| RNF-01 | Câmara em alvo − 2 °C em ≤ 30 min (ABS, sala a 25 °C) | M1, E11-X2 |
| RNF-02 | ≥ 95 % do tempo de impressão dentro de alvo ± 2 °C | M3, E11-X2 |
| RNF-03 | Aquecedor desligado ≤ 2 s (p95) após porta aberta, **mesmo sem rede ou plataforma** | M6, E11-X1 |
| RNF-04 | Câmara e eletrônica da impressora ≤ 55 °C em operação normal; emergência por software a 65 °C; corte por hardware (KSD301) a 70 °C | M7; E11-X3; teste de falha de SSR em curto |
| RNF-05 | Oscilação pico a pico da câmara em regime ≤ 2 °C (o SSR modula por ciclos, sem desgaste mecânico) | M8, E11-X2 |
| RNF-06 | A plataforma sobe com `docker compose up -d --wait` a partir do README | clone limpo em volumes vazios (E13, `docs/reprodutibilidade.md`): 28 s, todos os testes passaram |
| RNF-07 | A queda da plataforma (Orion, Cygnus) não compromete a segurança | E11-X3 |
| RNF-08 | Nenhuma senha no repositório; MQTT com autenticação | teste de ameaça (E12): `testar_broker.py`, 13/13 |
| RNF-09 | Após 30 s de porta aberta, a câmara cai ≤ 5 °C e volta à faixa (alvo ± 2 °C) em ≤ 5 min depois de fechar | M5, E11-X4 |

### 1.8 Fora do escopo

- Medir o warping de peças reais de ABS. Fica para trabalho futuro, em TRL 5.
- Uniformidade espacial da temperatura. O modelo é de nó único e há um só sensor de câmara.
- Filtragem de VOC e partículas do ABS. O filtro foi retirado do projeto.

### 1.9 Para validar

- [ ] Coeficiente de troca da mesa (k ≈ 1,1 W/K → ~55–80 W no ABS): decide H1. Conferir com uma referência de convecção natural ou uma medição.
- [ ] Referências com DOI para a faixa de 40–50 °C da câmara e o efeito no warping do ABS (artigo, seção II). Lista iniciada em `docs/referencias.md`.
- [x] RNF-05 reformulado: o SSR zero-cross não tem desgaste mecânico, então limitar chaveamentos não fazia sentido. A métrica passou a ser a oscilação da câmara (decisão 0006).
- [ ] H2 e RNF-01/02: os ~24 min vêm do modelo simplificado do wireframe. O simulador da E6 deve confirmar, com ruído e falhas.

---

## 2. Entidade de interesse

O sistema de **monitoramento, controle e gêmeo digital** de uma estufa externa para a Creality Hi com o módulo CFS.
Ele vai do sensor ao painel e inclui:
- os intertravamentos locais e de hardware;
- a plataforma FIWARE;
- o histórico;
- o controlador dos perfis de material;
- o gêmeo.

**Fora do escopo**
- O controle da própria impressora: mesa, bico, movimentos e fatiador (decisão 0001).
- A filtragem de VOC.
- A rede elétrica da casa.

## 3. Interessados e preocupações

| ID | Interessado | Preocupação |
|---|---|---|
| P1 | Usuário da impressora (maker) | Imprimir ABS sem warping numa impressora aberta e saber **quando a câmara está pronta** para começar |
| P2 | Usuário | A estufa **não pode causar incêndio** nem danificar a impressora (eletrônica a 55 °C, mesa, plásticos) |
| P3 | Usuário | Quanto custa: ~R$ 1.885 de material (BOM), energia do PTC de 200 W, tempo de pré-aquecimento |
| P4 | Quem divide o ambiente (família, colegas) | A estufa aquecendo **sem ninguém imprimindo**; fumaça; odor do ABS |
| P5 | Mantenedor (o próprio usuário) | Trocar um sensor ou a sílica da CFS sem reprogramar o firmware nem a plataforma |
| P6 | Integrador e desenvolvedor | Acrescentar um material (ASA, PETG-CF) ou outra impressora sem mexer no que funciona |
| P7 | Todos | O que acontece quando a rede local, o Wi-Fi ou a plataforma caem **com o aquecedor ligado**? |
| P8 | Pesquisador e avaliador | Os dados são reprodutíveis e comparáveis com os baselines (seção 1.5)? |
| P9 | Usuário | O filamento na CFS está seco o bastante para imprimir? |

## 4. Pontos de vista adotados

| Ponto de vista (ISO/IEC 30141) | Preocupações que responde | Modelos usados |
|---|---|---|
| Uso | P1, P3, P4, P9 | casos de uso com frequência e prazo (seção 5) |
| Funcional | P1, P5, P6, P8 | componentes por domínio e fluxos de dados (seção 6) |
| Construção (implantação) | P5, P7 | nós, contêineres, redes e portas (seção 7) |
| Confiança | P2, P4, P7 | camadas de proteção, STRIDE (`docs/modelo-ameacas.md`), disponibilidade (seção 8) |

## 5. Vista de uso

| Caso de uso | Ator | Frequência | Prazo aceitável |
|---|---|---|---|
| Escolher o material e iniciar a tarefa (alvo e duração) | usuário | por impressão | segundos |
| Acompanhar o aquecimento e saber que a câmara está pronta | usuário | por impressão | minutos (RNF-01: ≤ 30 min) |
| Confirmar que a impressão começou | usuário | por impressão | até 15 min depois de estabilizar (RF-03) |
| Ajustar o alvo durante a tarefa | usuário | eventual | segundos |
| Ser avisado de porta aberta, sobretemperatura ou fumaça | usuário | quando acontece | **segundos**: a proteção é local e imediata (RNF-03) |
| Ver se a sílica da CFS saturou | usuário | diária | horas |
| Analisar ensaios e comparar com os baselines | pesquisador | por experimento | horas |

## 6. Vista funcional

Componentes classificados pelos domínios da ISO/IEC 30141:2024.

**Figura E2-1.** Vista funcional. Cada caixa é um componente, agrupado pelo domínio da norma ISO/IEC 30141: da
estufa física (embaixo) até o usuário (em cima). Setas cheias levam dados ou comandos; as tracejadas são ações que
não passam pelo software (proteção de hardware) ou que só acontecem na inicialização (provisionamento).

```mermaid
flowchart BT
    subgraph PED["Entidade física (PED)"]
        camara["ar da câmara, porta"]
        impressora["impressora: mesa no padrão do material,<br>eletrônica"]
        cfs["CFS: filamento e sílica"]
    end
    subgraph SCD["Sensoriamento e controle (SCD)"]
        hw["proteção de hardware<br>KSD301 70 °C, fusível 102 °C"]
        no["nó ESP32 (no projeto: estufa simulada)<br>leitura + intertravamentos locais"]
        agente["IoT Agent JSON"]
    end
    subgraph OMD["Operação e gestão (OMD)"]
        prov["provisionamento e subscrições<br>(serviço de inicialização)"]
    end
    subgraph ASD["Aplicação e serviço (ASD)"]
        orion["Orion: contexto atual"]
        ctrl["controlador: perfis, tarefa,<br>máquina de estados"]
        gemeo["gêmeo: modelo térmico<br>previsto × medido"]
        hist["Cygnus + MySQL: histórico"]
        painel["Grafana: painéis"]
    end
    subgraph RAID["Acesso e intercâmbio (RAID)"]
        api["API NGSI-v2"]
    end
    subgraph UD["Usuário (UD)"]
        user["usuário e pesquisador"]
    end
    camara <-->|"T, UR, porta / PTC, ventiladores, damper"| no
    impressora -->|calor da mesa| camara
    cfs <-->|"UR / ventilador A9"| no
    hw -.->|"corta o PTC sem software"| camara
    no <-->|MQTT| agente
    agente <-->|NGSI-v2| orion
    orion <-->|"notificação / comando"| ctrl
    orion <-->|"notificação / previsão"| gemeo
    orion -->|subscrição| hist
    hist --> painel --> user
    user -->|"material, alvo, tarefa"| api --- orion
    prov -.-> agente
    prov -.-> orion
```

**Quem prevalece:** dois caminhos chegam ao mesmo aquecedor, e a ordem de prioridade é fixa.
1. **Hardware** (KSD301, fusível térmico): abre o circuito do PTC sem depender de software.
2. **Intertravamentos do nó**: porta aberta, temperatura acima de 65 °C, fumaça, runaway. Um comando "ligar" vindo
   da plataforma é **ignorado** enquanto uma dessas condições estiver ativa. O nó responde no `cmdexe` com o motivo.
3. **Controlador**: alvo, perfil e tarefa. Só atua dentro do que os níveis 1 e 2 permitem.

Isso responde a P2 e P7. Está detalhado na decisão 0002.

## 7. Vista de implantação

No projeto, o nó é **simulado** em um contêiner que cumpre o mesmo contrato MQTT do ESP32 (decisão 0005). Uma
placa real entraria no lugar dele sem mudar a plataforma.

**Figura E2-2.** Vista de implantação. Os contêineres que sobem com `docker compose up`, com as portas. A estufa real
(em cima) aparece tracejada: no trabalho, o contêiner `estufa-simulada` ocupa o lugar dela, falando o mesmo MQTT.

```mermaid
flowchart TB
    subgraph estufa["Estufa (alvo real)"]
        esp["ESP32 + sensores e atuadores<br>KSD301 e fusível no circuito do PTC"]
    end
    subgraph pc["Computador do usuário · Docker Compose"]
        sim["estufa-simulada :8080<br>física + nó"]
        mosq["mosquitto :1883"]
        iota["iot-agent :4041"]
        orion["orion :1026"]
        mongo[("mongo-db")]
        cyg["cygnus :5050"]
        pg[("mysql-db :3306")]
        graf["grafana :3000"]
        ctrl["controlador :5001"]
        gem["gemeo :5002"]
        init["provisionador (executa e sai)"]
    end
    subgraph nav["Navegador"]
        b["painel e página da estufa"]
    end
    esp -. "Wi-Fi, MQTT (alvo real)" .-> mosq
    sim -- MQTT --> mosq --> iota --> orion
    orion --- mongo
    orion --> cyg --> pg --> graf
    orion <--> ctrl
    orion <--> gem
    init -.-> iota
    init -.-> orion
    graf -- HTTP --> b
    sim -- HTTP --> b
```

**Onde cada função roda: os cinco critérios da Aula 2**

Regra: cada função vai para o nível mais centralizado que atende a todos os critérios. A coluna "o que impede de
subir" diz qual critério segura a função onde ela está.

| Função | Prazo | Banda | Autonomia (sem rede) | Privacidade | Capacidade | Nível escolhido | O que impede de subir |
|---|---|---|---|---|---|---|---|
| Corte por sobretemperatura extrema | imediato | — | obrigatória | — | nenhuma | **hardware** | não depende nem do firmware |
| Intertravamentos (porta, 65 °C, fumaça, runaway) | ≤ 2 s | mínima | obrigatória | — | baixa | **dispositivo** | autonomia e prazo |
| Laço de potência do PTC (decisão 0006) | segundos | mínima | desejável | — | baixa | **dispositivo** | autonomia; latência da plataforma instabiliza o laço |
| Perfis, tarefa, alvo, rampa | minutos | baixa | não (sem rede, o nó mantém o último alvo) | — | média | **servidor local (névoa)** | — (poderia ir à nuvem; fica local por simplicidade e por não exigir internet) |
| Gêmeo (previsto × medido) | minutos | baixa | não | — | média | **servidor local** | idem |
| Histórico e painel | minutos a horas | baixa | não | nenhum dado pessoal | alta (banco) | **servidor local** | idem; acesso remoto é questão em aberto |

**Resposta a P7: o que acontece quando algo cai**

| Cai | Efeito | Segurança |
|---|---|---|
| Wi-Fi ou rede local | o nó para de publicar; o painel mostra a **idade do dado** crescendo | mantida: os intertravamentos são locais |
| Controlador | ninguém ajusta o alvo; o nó mantém o último comando | mantida. Se a plataforma ficar muda por mais de 60 s (*watchdog* de comunicação, decidido na E6), o nó desliga o PTC |
| Orion ou IoT Agent | sem contexto nem comandos | mantida (como acima) |
| Cygnus ou MySQL | buraco no histórico; o controle continua | não afetada |
| ESP32 travado | — | watchdog interno reinicia o ESP32; o pull-down mantém o SSR desligado no boot; o KSD301 limita a 70 °C |

## 8. Vista de confiança

- **Segurança física (*safety*).** Defesa em camadas, sem falha única que leve a superaquecimento
  (`docs/03-falhas-e-seguranca.md`):
  - hardware (KSD301, fusível térmico, fusível de corrente);
  - intertravamentos do nó;
  - estados ALERTA, CRÍTICO e EMERGÊNCIA, este último travado até reset;
  - o relé A7 desliga a impressora em emergência.
- **Segurança da informação.** No material das aulas, o MQTT e o Orion são abertos. No projeto:
  - MQTT com usuário, senha e ACL por tópico (RNF-08);
  - segredos em `.env`, fora do Git;
  - Orion sem autenticação, aceito como limitação de laboratório.

  O STRIDE completo, a defesa e os testes estão em `docs/modelo-ameacas.md` (E12). A ameaça mais grave é uma mensagem forjada de "porta
  fechada" ou de "temperatura baixa". Ela é mitigada porque o nó decide a segurança com as **próprias** leituras e
  nunca com valores vindos da plataforma.
- **Confiabilidade.**
  - A cadeia sensor → painel depende de seis contêineres.
  - O controle de conforto depende de cinco: Mosquitto, IoT Agent, Orion, Mongo e controlador.
  - A segurança não depende de nenhum.
- **Privacidade.** Não há dados pessoais, câmera nem localização.

## 9. Correspondências entre as vistas

Regra: cada componente funcional roda em exatamente um nó de implantação.

| Componente (vista funcional) | Domínio | Onde roda (vista de implantação) |
|---|---|---|
| proteção de hardware | SCD | estufa (circuito do PTC), sem software |
| leitura e intertravamentos | SCD | ESP32 (alvo real) ou contêiner `estufa-simulada` (projeto) |
| física da câmara e da CFS | PED (simulada) | contêiner `estufa-simulada` |
| IoT Agent JSON | SCD | contêiner `iot-agent` |
| Orion e API NGSI-v2 | ASD, RAID | contêineres `orion` e `mongo-db` |
| controlador (perfis, tarefa, estados) | ASD | contêiner `controlador` |
| gêmeo (previsto × medido) | ASD | contêiner `gemeo`, serviço próprio (decidido na E10) |
| histórico | ASD | contêineres `cygnus` e `mysql-db` |
| painéis | ASD, UD | contêiner `grafana`, provisionado |
| provisionamento e subscrições | OMD | contêiner `provisionador`, de execução única |

## 10. Decisões e justificativas

Cada decisão tem um arquivo em `docs/decisoes/` com o contexto, as alternativas e o custo.

| # | Decisão | Alternativas descartadas | Por quê | Preocupações |
|---|---|---|---|---|
| [0001](decisoes/0001-mesa-no-padrao-do-material.md) | Mesa no padrão do material; câmara aquecida por PTC dedicado | subir a mesa; deixar a mesa ligada; só fechar | a mesa não leva a câmara a 50 °C e se degrada | P1, P2, P3 |
| [0002](decisoes/0002-seguranca-no-dispositivo.md) | Segurança decidida no nó e no hardware, nunca só na plataforma | segurança no controlador; só hardware | prazo de 2 s e autonomia sem rede | P2, P4, P7 |
| [0003](decisoes/0003-fiware-como-plataforma.md) | FIWARE (Orion + IoT Agent) entre o nó e as aplicações | MQTT direto para um banco e uma API própria | modelo de contexto padrão, subscrições, troca do nó real × simulado sem mudar as aplicações | P5, P6, P8 |
| [0004](decisoes/0004-historico-cygnus-mysql.md) | Histórico com Cygnus + MySQL em contêiner (revista: PostgreSQL na E5, de volta ao MySQL na E8) | QuantumLeap + CrateDB; TimescaleDB | é a pilha da disciplina e já foi validada; o custo de "tudo em texto" cabe no volume do projeto | P8 |
| [0005](decisoes/0005-no-simulado-em-conteiner.md) | Nó simulado em contêiner, com o contrato MQTT do ESP32 | Wokwi; placa real | reprodutível com `docker compose up`, permite falhas e baselines repetíveis | P8, P5 |
| [0006](decisoes/0006-controle-proporcional-ssr.md) | Controle proporcional com antecipação do calor da mesa, modulando o SSR por ciclos | liga/desliga com histerese (baseline B2); PID completo | menor oscilação sem desgaste; mais simples de ajustar que o PID | P1, P3 |
| [0007](decisoes/0007-modelo-de-dados-e-tenant.md) | Modelo de dados: um tipo por papel, nomes dos Smart Data Models, `unitCode` em todo número, `dateObserved` do nó; tenant `fei` `/pel220`, chave `estufa` | tipo genérico `Device`; entidade única; tenant próprio | consultas por tipo como nas aulas; diverge do SDM em `relativeHumidity` (%) | P5, P8 |

## 11. Questões em aberto

- ~~**Interface de comando do usuário.**~~ Resolvida na E7: uma página do controlador (porta 5001), que grava material
  e confirmação na `Enclosure` (`docs/controlador.md`).
- ~~***Watchdog* de comunicação do nó.**~~ Resolvida na E6: 60 s, com o controlador repetindo o alvo a cada 20 s.
- ~~**Gêmeo.**~~ Resolvida na E10: serviço próprio (`gemeo`), que só lê a plataforma e escreve na `EnclosureTwin` (`docs/gemeo-digital.md`).
- ~~**Tenant.**~~ Resolvida na E4: `fei` `/pel220`, chave `estufa` (decisão 0007).
