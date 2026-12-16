# 0002 — A segurança é decidida no nó e no hardware, nunca só na plataforma

- **Status:** aceita (09/12/2026)
- **Requisitos:** RF-04, RNF-03, RNF-04, RNF-07
- **Preocupações:** P2, P4, P7
- **Experimentos:** X1, X3

## Contexto

O aquecedor de 200 W fica dentro de uma câmara fechada com a eletrônica da impressora, que tem limite de 55 °C. Com
a porta aberta, o aquecedor perde calor para a sala e o controle entra em *runaway*. Com o SSR em curto, a
temperatura sobe sem comando.

As funções de segurança têm prazo curto: aquecedor desligado em ≤ 2 s (p95) após a porta abrir. E elas não podem
depender de nada que possa cair.

A cadeia até o controlador passa por **cinco elos**: Mosquitto, IoT Agent, Orion, Mongo e o próprio controlador. O
material das aulas mostra latência de comando na casa das centenas de ms (`latencia_comando.py`) e perda de
notificações quando o Cygnus ou o Orion param.

O critério da Aula 2 (`posicionamento.py`) manda **cada função para o nível mais centralizado que atende a prazo,
banda, autonomia, privacidade e capacidade**. A segurança falha em **autonomia**: precisa funcionar sem rede.
Portanto fica no dispositivo.

## Decisão

Três camadas, em ordem de prioridade:

1. **Hardware:** KSD301 NF 70 °C em série com o PTC, fusível térmico de 102 °C e fusível de corrente. Funcionam com
   o ESP32 travado e com o SSR em curto.
2. **Nó (ESP32 ou o nó simulado):** intertravamentos decididos com as **próprias leituras**:
   - porta aberta → PTC desligado;
   - T > 65 °C ou fumaça → EMERGÊNCIA travada e relé A7 desliga a impressora;
   - runaway e SSR em curto (F7, F8);
   - *watchdog* de comunicação: sem notícias da plataforma por N s, o PTC desliga.

   Um comando "ligar" vindo da plataforma é ignorado enquanto um intertravamento estiver ativo. O nó responde no
   `cmdexe` com o motivo.
3. **Controlador (plataforma):** conforto (alvo, perfil, tarefa, rampa). Também gera alertas, mas **nunca é a única
   barreira**.

## Alternativas

| Alternativa | Por que foi descartada | Custo de adotá-la |
|---|---|---|
| A. Toda a lógica no controlador, nó "burro" | falha em autonomia: sem rede, o PTC fica no último estado; latência de centenas de ms com cinco elos | risco de incêndio; viola RNF-03 e RNF-07 |
| B. Só hardware (KSD301), sem intertravamento de software | o KSD301 só atua a 70 °C, acima do limite da eletrônica (55 °C); não detecta porta aberta | a impressora sofre antes da proteção agir |
| **C. Três camadas (escolhida)** | — | lógica duplicada (o nó e o controlador conhecem limites); é preciso manter os limites coerentes, por isso há uma fonte única em `config/limites.json` |

## Consequências

- O experimento **X1** mede exatamente esta decisão: latência local × latência pela plataforma.
- O nó simulado (E6) precisa implementar os intertravamentos, não só publicar medidas.
- O controlador trata a resposta "recusado por intertravamento" como estado, não como erro.
- **Risco aceito:** um comando forjado de "porta fechada" vindo da plataforma não tem efeito, porque o nó usa o
  próprio sensor. Isso entra no STRIDE da E12.
