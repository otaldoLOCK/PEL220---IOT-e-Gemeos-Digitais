# 02 — Lista de materiais (BOM) e motivação de cada componente

> Os preços são **estimativas em R$ (dez/2026)**, apenas para ordem de grandeza.
> A coluna **ID** corresponde à numeração do wireframe ([`../wireframe/index.html`](../wireframe/index.html)).
> **Sim** indica se o componente tem equivalente direto no simulador Wokwi (ESP32). Ver a seção 7.

## 1. Controle e interface

| ID | Componente | Qtd | Especificação | Motivação | Sim | R$ (est.) |
|---|---|---|---|---|---|---|
| C1 | **ESP32 DevKitC (WROOM-32)** | 1 | 240 MHz, Wi-Fi, 3,3 V | Tem Wi-Fi para o painel remoto e MQTT, PWM em vários pinos para ventiladores e servo, I²C e 1-Wire. É barato e simulável no Wokwi | ✅ | 45 |
| C2 | Display OLED 1,3" SH1106 (I²C) | 1 | 128×64 | Mostra o estado local sem precisar do celular: temperatura, UR, porta e alarme | ✅ (SSD1306) | 30 |
| C3 | Encoder rotativo KY-040 | 1 | com botão | Ajusta o setpoint, escolhe o perfil de material e reconhece alarmes | ✅ | 10 |
| C4 | Buzzer ativo 5 V | 1 | — | Alarme sonoro para porta aberta, superaquecimento e falha de sensor | ✅ | 5 |
| C5 | Fita LED WS2812B | 0,5 m | 30 LEDs | Ilumina a câmara para a câmera ou visualização **e** serve de indicador de estado por cor (verde, amarelo, vermelho) | ✅ | 30 |
| C6 | **Botão de emergência** (cogumelo, NF) | 1 | 22 mm, trava | Corte manual imediato do aquecedor e da impressora, independente do software | ✅ (pushbutton) | 25 |
| C7 | Caixa de controle (ABS/impressa) | 1 | ~150×100×60 mm | Fica **fora** da câmara quente: o ESP32 e as fontes não devem trabalhar a 50 °C | — | 20 |

## 2. Sensores

| ID | Componente | Qtd | Local | Motivação | Sim | R$ (est.) |
|---|---|---|---|---|---|---|
| S1 | **SHT31-D** (I²C 0x44) | 1 | Câmara, alto (~550 mm) | Sensor principal de T/UR (±0,3 °C / ±2 % UR). Fica no ponto mais quente, onde o ar estratifica | ⚠️ (DHT22 como substituto) | 35 |
| S2 | **BME280** (I²C 0x76) | 1 | Câmara, baixo (~100 mm) | **Redundância diversa**: é outro fabricante e outra tecnologia. Se S1 e S2 divergirem mais de 5 °C, há falha de sensor. Também mede a estratificação (topo × base) | ⚠️ (DHT22) | 25 |
| S3 | **SHT31-D** (I²C 0x45) | 1 | Compartimento CFS | Monitora a UR dos filamentos. Usa o endereço alternativo, sem precisar de multiplexador I²C | ⚠️ (DHT22) | 35 |
| S4 | DS18B20 (1-Wire, à prova d'água) | 1 | Saída de ar do aquecedor | Detecta superaquecimento **local** do aquecedor antes de o ar da câmara refletir isso | ✅ | 12 |
| S5 | DS18B20 (1-Wire) | 1 | Junto à base/eletrônica da Hi | Protege a **eletrônica da impressora** (fonte, placa e drivers), que fica dentro da câmara | ✅ | 12 |
| S6 | **Sensor magnético de porta MC-38** | 2 | Porta da câmara e porta do CFS | Detecta porta aberta, que causa perda de calor, entrada de umidade e falso "runaway" | ✅ (slide switch) | 2 × 10 |
| S7 | Sensor de fumaça/gás **MQ-2** | 1 | Teto da câmara | Detecção precoce de incêndio ou fumaça de filamento queimado. É a falha mais grave possível | ⚠️ (potenciômetro) | 15 |
| S8 | Tacômetro dos ventiladores (fio 3 do 4-pin) | — | Exaustão e circulação | Confirma que o ventilador **realmente gira**. Um ventilador travado com o aquecedor ligado leva a superaquecimento | ⚠️ (pulsos simulados) | — |

## 3. Atuadores

| ID | Componente | Qtd | Especificação | Motivação | Sim | R$ (est.) |
|---|---|---|---|---|---|---|
| A1 | **Aquecedor PTC com ventilador** | 1 | 200 W, 127/220 V | O PTC é **autolimitante**: a resistência sobe com a temperatura, o que dá segurança intrínseca. O ventilador acoplado distribui o calor. Ver o cálculo em `01-estrutura.md §5` | ✅ (LED = carga) | 70 |
| A2 | **SSR 25 A zero-cross** (DC→AC) | 1 | Fotek SSR-25DA ou similar, com dissipador | Aciona o PTC sem desgaste mecânico. O controle é por ciclos (burst), compatível com PID lento | ✅ (relay) | 45 |
| A3 | Ventilador de exaustão 120 mm PWM 4-pin | 1 | 12 V, com tacômetro | Resfria rapidamente em sobretemperatura e renova o ar (VOCs do ABS). O PWM dá controle proporcional | ✅ (LED PWM) | 50 |
| A4 | Ventilador de circulação 80 mm | 1 | 12 V | Homogeneiza a temperatura interna. Sem ele, topo e base podem diferir mais de 10 °C | ✅ | 25 |
| A5 | **Damper motorizado** (servo MG90S + aleta impressa) | 1 | 5 V | Fecha a entrada de ar durante o aquecimento e abre no resfriamento. Separa "isolar" de "ventilar" | ✅ (servo) | 25 |
| A6 | Módulo MOSFET (IRLZ44N / D4184) | 3 | lógica 3,3 V | Aciona os ventiladores (exaustão, circulação e A9) pelo PWM do ESP32 | ✅ | 3 × 10 |
| A9 | **Ventilador 40 mm do cartucho de sílica** | 1 | 5 V, ~0,5 W | Força o ar do compartimento do CFS através da sílica: o controle de umidade passa de passivo para **ativo**, com liga/desliga por histerese (liga > 20 %, desliga < 17 %). Seca de 5 a 10 vezes mais rápido que a sílica parada e não aquece os filamentos | ✅ (LED) | 25 |
| A7 | **Relé 10 A** para alimentação da impressora | 1 | módulo 1 canal, opto | Último recurso: desliga a impressora em EMERGÊNCIA (fumaça ou T > 65 °C) | ✅ (relay) | 15 |

## 4. Proteções de hardware (independentes do software)

| ID | Componente | Qtd | Motivação | R$ (est.) |
|---|---|---|---|---|
| P1 | **Termostato bimetálico KSD301 NF 70 °C** | 1 | Fica em **série com o aquecedor**. Se o ESP32 travar com o SSR ligado (SSRs costumam falhar em curto), o bimetálico abre o circuito. **É a principal proteção contra overheat** | 8 |
| P2 | Fusível térmico 102 °C (não rearmável) | 1 | Segunda barreira, colado no corpo do PTC. Atua se o KSD301 também falhar | 5 |
| P3 | Porta-fusível + fusível 3 A (lado AC do PTC) | 1 | Protege contra curto | 10 |
| P4 | Watchdog de hardware do ESP32 (interno) + pull-down na entrada do SSR | — | Se o firmware travar, o ESP32 reinicia. Durante o boot, o pull-down mantém o SSR **desligado** | 0 |
| P5 | Bola extintora automática (pó ABC, 0,5–1,3 kg) | 1 | Rompe sozinha a ~70–80 °C em caso de chama. Proteção passiva final | 90 |

## 5. Alimentação e cabeamento

| Componente | Qtd | Motivação | R$ (est.) |
|---|---|---|---|
| Fonte 12 V 5 A | 1 | Alimenta os ventiladores (~1,5 A) e o buck | 45 |
| Conversor buck 12→5 V 3 A (LM2596/MP1584) | 1 | Alimenta o ESP32, o servo, os LEDs e o buzzer | 10 |
| Entrada IEC com chave e fusível | 1 | Entrada única de rede com proteção | 20 |
| Bornes, cabo 18 AWG (AC) / 22 AWG (DC), terminais, termorretrátil | — | — | 60 |
| Prensa-cabos PG7 | 4 | Passagem dos cabos pela parede sem vazamento de ar | 15 |

## 6. Estrutura

| Componente | Qtd | Especificação | R$ (est.) |
|---|---|---|---|
| Perfil alumínio 2020 V-slot | 4 × 1050 mm + 6 × 600 mm + 6 × 650 mm | Verticais; travessas de largura e de profundidade (base, prateleira e topo) | 260 |
| Cantoneiras 2020 + porcas T M5 + parafusos M5×10 | ~40 / 150 / 150 | — | 120 |
| Chapa ACM 3 mm | ~3 m² | Laterais, fundo e teto | 180 |
| Manta térmica aluminizada 10 mm | ~3 m² | Isolamento | 60 |
| Policarbonato 4 mm | 600×620 + 600×350 mm | Portas da câmara e do CFS | 160 |
| MDF 15 mm (base) + MDF 6 mm + XPS 10 mm (prateleira) | 1 + 1 | — | 80 |
| Dobradiças 2020 + fecho magnético + puxador | 4 + 2 + 2 | — | 60 |
| Fita de vedação EPDM | 5 m | — | 25 |
| Pés antivibração de borracha | 4 | — | 25 |
| Passa-tubos PTFE com escova (impresso) | 1 | 4 tubos do CFS → câmara | — |
| Cartucho de sílica gel vazado (D1, com indicador, 500 g) | 1 | Por ele o A9 força a passagem do ar. Mantém a UR do CFS ≤ 20 % | 40 |

## 7. Resumo de custo estimado

| Grupo | R$ (est.) |
|---|---|
| Controle e interface | ~165 |
| Sensores | ~155 |
| Atuadores | ~285 |
| Proteções | ~115 |
| Alimentação/cabos | ~150 |
| Estrutura | ~1.010 |
| **Total** | **≈ R$ 1.885** |

## 8. Mapeamento para simulação (Wokwi + modelo térmico)

A simulação deve reproduzir **lógica** e **física**:

- **Lógica (firmware ESP32 no Wokwi):** o Wokwi não tem SHT31/BME280/MQ-2 nativos. Eles serão substituídos por
  DHT22 ou potenciômetros (ver a coluna *Sim*). As portas viram *slide switches*, o SSR e o relé viram *relays/LEDs*,
  e o damper vira *servo*.
- **Física (modelo térmico):** um modelo de 1ª ordem
  `C·dT/dt = P_aquecedor + P_mesa − UA·(T − T_amb) − ṁ·cp·(T − T_amb)·abertura_porta`
  gera as leituras dos sensores. Com ele é possível **injetar falhas**: porta aberta, ventilador travado,
  SSR em curto, sensor travado ou desconectado.
