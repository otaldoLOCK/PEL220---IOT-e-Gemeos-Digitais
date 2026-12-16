# 04 — Painel de controle: perfis de material e temporizador da tarefa

O painel tem duas funções:

1. **Perfis de material ("plugins")**: PLA, PETG e ABS, cada um com a sua predefinição de temperatura e de comportamento.
2. **Tarefa com tempo definido**: a estufa só aquece enquanto há impressão. Ela **nunca fica aquecendo com a mesa vazia**.

O protótipo interativo está em [`../wireframe/index.html`](../wireframe/index.html), seção 2.
Os valores estão em [`../config/limites.json`](../config/limites.json): `perfis_material` e `tarefa`.

## 1. Perfis de material

| Perfil | Alvo padrão | Ajuste permitido | Mesa (padrão) | Exaustão durante a impressão | Fim da tarefa | Motivo |
|---|---|---|---|---|---|---|
| **PLA** | 30 °C | 25–35 °C | 60 °C | **mínimo de 20 % sempre** | ventilação direta até 30 °C | Acima de ~40 °C o PLA amolece no dissipador do hotend (*heat creep*) e entope. A câmara só tira o frio e as correntes de ar |
| **PETG** | 38 °C | 32–42 °C | 80 °C | só se passar do alvo | ventilação direta até 30 °C | Calor moderado melhora a adesão entre camadas. Mais quente que isso, o PETG fica com fios |
| **ABS** | 50 °C | 40–52 °C | 100 °C | desligada (sem corrente de ar) | **rampa de −1 °C/min** até 35 °C | Ar quente e parado evita warping e trincas. O resfriamento lento evita que a peça trinque ao esfriar |

- Cada perfil funciona como um *plugin*: um bloco de configuração independente. Para criar um novo material (ASA, TPU, Nylon...), basta adicionar uma entrada em `perfis_material`, sem mexer na lógica.
- **A mesa fica no padrão de cada material** e quem a controla é a impressora (perfil do fatiador). A estufa nunca a esquenta além disso para aquecer a câmara: manter a mesa mais quente que o necessário, por longos períodos, degrada a superfície de impressão. Ver `docs/decisoes/0001-mesa-no-padrao-do-material.md`.
- O **perfil fica travado** durante a tarefa: trocar de material no meio da impressão não faz sentido.
- O **alvo pode ser alterado depois do início**, com os botões − e + ou o encoder, mas sempre dentro da faixa do perfil.
  O teto absoluto de 52 °C fica abaixo do alerta de 55 °C, para não disparar falha. Cada alteração vai para o registro de eventos.

## 2. Ciclo da tarefa (temporizador)

```
[Escolhe o perfil] → [Informa a duração do fatiador] → ▶ Iniciar
        │
        ▼
  AQUECENDO ── pré-aquecimento: máx. 45 min ─────────────► (estourou) → RESFRIANDO  ⚠
        │  |T − alvo| < 1 °C por 60 s
        ▼
  ESTÁVEL ── aguarda "✔ Impressão iniciada": máx. 15 min ─► (sem resposta) → RESFRIANDO ⚠
        │  confirmado (também pode ser feito ainda em AQUECENDO)
        ▼
  IMPRIMINDO ── contagem = duração + 15 min de tolerância
        │  faltando 5 min: aviso + buzzer (o usuário pode dar "+30 min")
        ▼  tempo esgotado / "Encerrar agora"
  RESFRIANDO ── PLA/PETG: aquecedor OFF, exaustão 100 % até 30 °C
        │        ABS: rampa −1 °C/min até 35 °C
        ▼
  OCIOSO (aquecedor sempre OFF)
```

### Por que cada regra existe

| Regra | Valor | O que evita |
|---|---|---|
| Contagem só começa na **confirmação da impressão** | — | O tempo de pré-aquecimento (~23 min no ABS) não "come" o tempo da impressão |
| **Pré-aquecimento máximo** | 45 min | Aquecedor ligado indefinidamente sem atingir o alvo (porta mal fechada, aquecedor fraco) |
| **Confirmação obrigatória** | 15 min após estabilizar | **A estufa aquecendo sem impressão na mesa**: o usuário iniciou e esqueceu, ou a impressão falhou ao começar |
| **Margem de tolerância** | +15 min | Diferença entre o tempo estimado pelo fatiador e o real |
| **Aviso antes do fim** | 5 min | Dá tempo de estender (+30 min) se a impressão atrasou |
| **Desligamento automático** | ao zerar | Aquecimento depois de a peça pronta |
| **Duração máxima** | 24 h | Erro de digitação (ex.: 200 h) |

## 3. Controle de umidade (UR) com histórico

A umidade tem um controle próprio, como o da temperatura, e aparece no painel com o seu histórico.

| Ambiente | Como é controlado | Por quê |
|---|---|---|
| **CFS (filamentos)** | **Ativo:** o ventilador A9 força o ar pelo cartucho de sílica (D1). Liga acima de 20 % e desliga abaixo de 17 % (histerese de 3 pontos). Funciona **sempre**, mesmo sem tarefa | O filamento absorve umidade 24 h por dia. A histerese evita que o ventilador fique ligando e desligando |
| **Câmara** | **Só monitorada.** A UR cai sozinha ao aquecer (60 % a 25 °C → ~15 % a 50 °C, com a mesma umidade absoluta) | Na câmara, a umidade não afeta a impressão o suficiente para justificar um atuador |

**Regras ligadas à umidade:**
- Ao iniciar uma tarefa, se a UR do CFS estiver acima do limite do perfil (PLA 30 %, PETG 25 %, ABS 30 %), o painel avisa que o filamento pode estar úmido.
- **Sílica saturada (F17):** se o A9 ficar ligado por 30 min e a UR não cair pelo menos 2 pontos, a sílica perdeu a capacidade e precisa ser regenerada (forno ~110 °C) ou trocada.
- **Porta do CFS aberta:** a UR sobe rápido (constante de tempo de ~2 min). Há aviso após 2 min aberta.

**Histórico (seção 2 do wireframe):** dois gráficos lado a lado, temperatura e umidade, com amostra a cada 30 s e janela de 2 h.
O gráfico de umidade mostra a UR do CFS, a UR da câmara, a linha do alvo (20 %) e a linha de aviso (35 %).
Os botões de simulação (abrir porta do CFS, sílica saturada, regenerar) permitem ver cada situação acontecer.

**Modelo usado na simulação:**
`dUR/dt = k_entrada·(UR_amb − UR) − capacidade_sílica·(k_passivo + k_ventilador·A9)·(UR − 10)`
- `k_entrada` = 1/3 h com a porta fechada e 1/2 min com a porta aberta.
- `capacidade_sílica` cai de 100 % para 0 conforme a sílica absorve água.
- Só com a sílica parada (passiva), o equilíbrio fica em ~30 %. Com o A9 ligado, cai para ~13 %. Por isso o ventilador é necessário para chegar a 20 %.

## 4. Detecção automática da impressão (evolução futura)

Hoje a confirmação é **manual**: um botão no painel ou um clique no encoder. Opções para automatizar depois:

- **Integração em rede com a impressora:** a Creality Hi usa firmware baseado em Klipper (Creality OS). Se a API estiver acessível,
  o ESP32 pode ler o estado "printing / idle" e o tempo restante real. **A disponibilidade dessa API no Creality OS ainda precisa ser verificada.**
- **Medição de consumo:** um sensor de corrente (ex.: ACS712) na alimentação da impressora. Mesa aquecida e motores ligados
  indicam impressão em andamento; consumo em repouso por mais de X min indica que a impressão terminou.

Qualquer uma delas substitui o botão de confirmação sem mudar a máquina de estados.
