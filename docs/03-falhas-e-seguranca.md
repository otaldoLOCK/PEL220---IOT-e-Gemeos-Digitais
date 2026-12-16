# 03 — Tratamento de falhas e segurança

## 1. Filosofia: defesa em camadas

| Camada | Quem atua | Exemplo |
|---|---|---|
| 1. Controle normal | Firmware (PID + histerese) | Mantém 50 ± 1 °C |
| 2. Alertas | Firmware | Porta aberta: pausa o aquecedor e avisa |
| 3. Ação corretiva | Firmware | Overheat: aquecedor OFF, exaustão 100 %, damper aberto |
| 4. Emergência (software) | Firmware | Fumaça ou T > 65 °C: corta a impressora (relé A7). O estado fica **travado** até reset manual |
| 5. Proteção de hardware | KSD301 70 °C, fusível térmico 102 °C | Atua **mesmo com o ESP32 travado** ou com o SSR em curto |
| 6. Proteção passiva | Bola extintora | Chama |

> Princípio: **nenhuma falha única** (um sensor, um SSR, o firmware) pode levar a superaquecimento.

## 2. Matriz de falhas

| # | Falha | Como é detectada | Reação do sistema | Severidade |
|---|---|---|---|---|
| F1 | **Porta da câmara aberta** | MC-38 (S6) aberto | Aquecedor **pausado** na hora, para não aquecer a sala. Exaustão OFF e LED amarelo. Após 30 s: buzzer intermitente. Após 5 min com impressão ativa: notificação "risco de warping". Ao fechar, retoma o controle com rampa | ALERTA |
| F2 | Porta do CFS aberta | MC-38 (S6) | Aviso de entrada de umidade. Após 2 min: buzzer | AVISO |
| F3 | **Overheat da câmara** | S1/S2 > 55 °C (alerta), > 60 °C (crítico) | Alerta: aquecedor OFF. Crítico: aquecedor OFF, exaustão 100 %, damper aberto, buzzer contínuo e LED vermelho | ALERTA → CRÍTICO |
| F4 | **Overheat extremo** | S1/S2 > 65 °C **ou** S7 (fumaça) | **EMERGÊNCIA**: tudo do F3 + relé A7 desliga a impressora. O estado fica **travado** e só sai com reset no encoder | EMERGÊNCIA |
| F5 | Overheat local do aquecedor | S4 > 90 °C | Aquecedor OFF e circulação 100 %. Indica ventilador do PTC fraco ou obstruído | CRÍTICO |
| F6 | Eletrônica da impressora quente | S5 > 55 °C | Reduz o setpoint em 5 °C. Se ficar > 60 °C, entra em CRÍTICO | ALERTA |
| F7 | **Thermal runaway / aquecimento ineficaz** | Aquecedor > 80 % por 300 s e a câmara subiu < 30 % do previsto pelo balanço de energia, a mais de 3 °C do alvo (revisto na E6; antes: ganho < 1 °C em 120 s) | Aquecedor OFF e falha "RUNAWAY". Causas: porta mal fechada, PTC queimado, SSR aberto ou sensor solto | CRÍTICO |
| F8 | **SSR em curto** (liga sem comando) | Comando OFF, mas T sobe mais de 1,5 °C em 180 s (revisto na E6: o PTC só aquece ~1 °C/min) | EMERGÊNCIA e relé A7. O KSD301 é a barreira física | EMERGÊNCIA |
| F9 | Sensor desconectado | Leitura NaN, CRC inválido ou timeout > 5 s | Usa o sensor redundante. Se **ambos** falharem: aquecedor OFF (modo seguro) | ALERTA / CRÍTICO |
| F10 | Sensor travado ou incoerente | Valor idêntico por > 10 min com o aquecedor variando, ou \|S1 − S2\| > 5 °C | Marca o sensor como suspeito, usa o maior valor (conservador) e limita o setpoint | ALERTA |
| F11 | Ventilador parado | Tacômetro (S8) < 300 rpm com PWM > 30 % | Exaustão parada: aquecedor limitado. Circulação parada: aquecedor OFF, porque o ar não se homogeneíza | CRÍTICO |
| F12 | UR alta no CFS | S3 > 35 % (aviso) / > 50 % (alerta) | Ventilador A9 ligado. Ao iniciar uma tarefa com a UR acima do limite do perfil, aviso de "filamento pode estar úmido" | AVISO / ALERTA |
| F17 | **Sílica saturada** | A9 ligado há 30 min e a UR caiu menos de 2 pontos (com a porta do CFS fechada) | Alerta "regenerar/trocar sílica". O controle continua tentando | ALERTA |
| F13 | Watchdog/reboot do ESP32 | Contador de resets na NVS | No boot, saídas OFF (pull-down). Volta a OCIOSO e registra o evento | AVISO |
| F14 | **Estufa aquecendo sem impressão** | Estável há 15 min sem confirmação de impressão | Aquecimento desligado e RESFRIANDO. Registra "sem confirmação" | ALERTA |
| F15 | Pré-aquecimento longo demais | Mais de 45 min em AQUECENDO sem atingir o alvo | Aquecimento desligado e RESFRIANDO. Sugere verificar porta e aquecedor | ALERTA |
| F16 | Tarefa ultrapassou o tempo | Tempo da tarefa esgotado | Aviso 5 min antes (buzzer). Ao zerar, RESFRIANDO. O usuário pode estender +30 min | AVISO |

## 3. Máquina de estados

**Figura C-1.** A máquina de estados da estufa. O caminho normal é OCIOSO → AQUECENDO → ESTÁVEL (→ IMPRIMINDO) →
RESFRIANDO → OCIOSO. Os estados de falha (à direita) podem ser alcançados de qualquer estado; a EMERGÊNCIA fica
travada até o rearme manual. Na plataforma, o estado aparece no atributo `mode` da estufa (`docs/modelo-de-dados.md`,
§2.4).

```mermaid
stateDiagram-v2
  direction LR
  [*] --> INICIALIZANDO: boot
  INICIALIZANDO --> OCIOSO: autoteste OK
  OCIOSO --> AQUECENDO: perfil + duração, Iniciar
  AQUECENDO --> ESTAVEL: |T − alvo| < 1 °C por 60 s
  state ESTAVEL {
    [*] --> AGUARDANDO
    AGUARDANDO --> IMPRIMINDO: impressão confirmada
  }
  AQUECENDO --> PORTA_ABERTA: porta aberta
  ESTAVEL --> PORTA_ABERTA: porta aberta
  PORTA_ABERTA --> AQUECENDO: porta fechada (rampa)
  AQUECENDO --> RESFRIANDO: pré-aquecimento > 45 min
  ESTAVEL --> RESFRIANDO: tempo esgotado, sem confirmação ou Encerrar
  RESFRIANDO --> OCIOSO: T ≤ fim do perfil
  state "Falhas (de qualquer estado)" as FALHAS {
    ALERTA --> CRITICO
    CRITICO --> EMERGENCIA
    MODO_SEGURO
  }
  FALHAS --> OCIOSO: falha resolvida ou rearme manual (EMERGÊNCIA)
```

O mesmo diagrama em texto (versão original):

```
 boot ──► INICIALIZANDO ──(autoteste OK)──► OCIOSO
                                              │  perfil + duração → ▶ Iniciar
                                              ▼
                                          AQUECENDO ──(|T−alvo| < 1 °C por 60 s)──► ESTÁVEL
                                              │                                      │  (sub-estado IMPRIMINDO
                                              │                                      │   após a confirmação)
          AQUECENDO / ESTÁVEL ──(porta aberta)──► PORTA_ABERTA ──(porta fechada)──► AQUECENDO
                                              │                                      │
                                              └──────────────────┬───────────────────┘
        tempo esgotado · sem confirmação (15 min) · pré-aquecimento > 45 min · "Encerrar"
                                                                 ▼
                                                            RESFRIANDO ──(T ≤ temp_fim do perfil)──► OCIOSO
```

```
 Qualquer estado ──► ALERTA ──► CRÍTICO ──► EMERGÊNCIA (TRAVADO: só sai com reset manual)
 Qualquer estado ──► MODO_SEGURO (sensores falharam: aquecedor OFF, ventilação ON)
```

Os detalhes dos perfis e do temporizador estão em [`04-painel-perfis-e-tarefa.md`](04-painel-perfis-e-tarefa.md).

## 4. Regras de projeto do firmware

1. **Falhar para o lado seguro.** Qualquer exceção, timeout ou leitura inválida desliga o aquecedor, nunca o liga.
2. **Usar o pior caso.** Com dois sensores, o controle usa o **maior** valor de temperatura.
3. **Travar a emergência.** A EMERGÊNCIA não se desfaz sozinha quando a temperatura cai. Exige reset humano.
4. **Registrar eventos.** Cada transição gera um registro com timestamp, estado, temperaturas e causa.
5. **Usar valores configuráveis.** Todos os limites ficam em [`../config/limites.json`](../config/limites.json).
