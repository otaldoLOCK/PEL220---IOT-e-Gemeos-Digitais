# 0006 — Controle proporcional com antecipação do calor da mesa, modulando o SSR por ciclos

- **Status:** aceita (09/12/2026)
- **Requisitos:** RNF-01, RNF-02, RNF-05
- **Preocupações:** P1, P3
- **Experimento:** X2

## Contexto

O PTC de 200 W é acionado por um **SSR zero-cross**, que não tem desgaste mecânico e pode modular a potência por
ciclos da rede (BOM, A2). A câmara é um sistema lento (τ ≈ 34 min) e a mesa injeta um calor conhecido por material
(decisão 0001).

O ABS precisa de alvo ± 2 °C durante ≥ 95 % da impressão (RNF-02) e de oscilação ≤ 2 °C pico a pico (RNF-05).

## Decisão

Potência do PTC = **P·(alvo − T) + antecipação**:
- a antecipação (*feedforward*) é a potência de regime: UA·(alvo − T_sala), dividida pela potência
  do PTC. *Nota (13/12/2026):* o código do nó não desconta o calor da mesa, porque o nó não mede a mesa; o
  excedente aparece como erro de regime, corrigido devagar pelo controlador (até ±3 °C, E7);
- a saída vai de 0 a 100 %, aplicada ao SSR por **ciclos numa janela de alguns segundos**;
- é o mesmo esquema do protótipo do wireframe, com ganho P = 0,25 por °C.

O ajuste fino do ganho e da janela é feito na E6/E7.

## Alternativas

| Alternativa | Por que foi descartada | Custo de adotá-la |
|---|---|---|
| A. Liga/desliga com histerese (**baseline B2**) | com τ longo e o atraso do PTC, oscila acima de ±2 °C e ultrapassa o alvo (*overshoot*); boa para relé mecânico, mas aqui o SSR permite modular | a mais simples; é exatamente o termostato comum, por isso serve de baseline |
| B. PID completo | o integral resolve o erro de regime, mas exige ajuste e anti-*windup* (porta aberta satura o integrador); a antecipação já cancela quase todo o erro de regime | melhor erro de regime se a sala ou a mesa variarem; ajuste mais demorado |
| C. MPC / controle preditivo (Aula 10) | ganho pequeno num sistema de 1ª ordem, com custo alto de implementação no prazo | — |
| **D. P + antecipação (escolhida)** | — | erro de regime residual se UA ou k estiverem errados; a antecipação depende de saber T_sala (sensor S externo ou valor configurado) |

## Consequências

- O X2 compara S (esta decisão) com B2 (histerese) e B1 (sem aquecedor) nas métricas M1, M3, M4 e M8.
- Se o erro de regime aparecer na validação do gêmeo, um termo integral com anti-*windup* é a evolução natural.
  Fica registrado como trabalho futuro.
- **Onde roda:** o laço de potência fica no **nó** (rápido, local). O controlador da plataforma só envia o alvo e o
  perfil. Isso é coerente com a decisão 0002 e mantém a estabilidade mesmo com a latência da plataforma.
