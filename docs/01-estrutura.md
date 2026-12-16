# 01 — Estrutura física da estufa

## 1. Equipamento a ser abrigado

| Item | Dimensões externas (L × P × A) | Observação |
|---|---|---|
| Creality Hi (impressora) | 409 × 392 × 477 mm | Volume de impressão 260 × 260 × 300 mm; peso 8,75 kg |
| CFS (Creality Filament System) | 379 × 314 × 276 mm | 4 bobinas; peso 4,56 kg |

> ⚠️ A Creality Hi é uma impressora **"bed slinger"** (a mesa se move no eixo Y).
> A mesa ultrapassa a base em cada extremo do curso. O envelope de varredura
> estimado é de **~540 mm de profundidade**, e é ele (e não os 392 mm da base)
> que define a profundidade interna. **Medir o curso real antes de cortar os perfis.**

## 2. Conceito: dois compartimentos

```
        ┌──────────────────────────────┐  ─┐
        │  COMPARTIMENTO SECO (CFS)    │   │ 350 mm  → foco: UMIDADE baixa, T ≤ 40 °C
        │  CFS + dessecante + sensor   │   │
        ├══════ prateleira isolada ════┤  ─┤ 30 mm   (perfil 20 + isolamento 10)
        │                              │   │
        │  CÂMARA DE IMPRESSÃO         │   │ 620 mm  → foco: TEMPERATURA controlada
        │  Creality Hi + aquecedor +   │   │
        │  ventilação + sensores       │   │
        └──────────────────────────────┘  ─┘
             caixa de controle → montada POR FORA na lateral direita
```

**Por que separar?** Os objetivos dos dois ambientes são opostos:

- A **câmara de impressão** precisa ficar **quente** (até 50 °C para ABS/ASA) para evitar warping e trincas.
- O **CFS** guarda filamentos que absorvem umidade, como PLA, PETG e Nylon. O PLA amolece perto de 55–60 °C,
  então as bobinas **não podem** ficar no ar quente. O CFS precisa de **ar seco** (UR < 20–30 %) e de temperatura moderada.

A prateleira isolada impede que o calor da câmara chegue ao CFS. Por ela passam apenas os tubos de PTFE,
por um passa-tubos com escova de vedação.

## 3. Dimensões adotadas

| Medida | Interna | Externa (perfil 2020) | Justificativa |
|---|---|---|---|
| Largura | 600 mm | **640 mm** | 409 mm da impressora + ~95 mm de cada lado para o aquecedor, os ventiladores e os cabos |
| Profundidade | 650 mm | **690 mm** | Varredura da mesa (~540 mm) + folga de ~55 mm em cada extremo para a mesa e os cabos |
| Altura da câmara | 620 mm | — | 477 mm da impressora + ~140 mm para o raio de curvatura do PTFE e o cabeçote em Z máx. |
| Altura do compartimento CFS | 350 mm | — | 276 mm do CFS + ~74 mm para abrir a tampa e para o sensor |
| **Altura total** | — | **1050 mm** | 20 (topo) + 350 + 30 (prateleira) + 620 + 30 (base) |

## 4. Materiais da estrutura e motivação

| Parte | Material | Por quê |
|---|---|---|
| Esqueleto | Perfil de alumínio 2020 (V-slot) | Modular, fácil de ajustar e rígido; não deforma a 60 °C |
| Laterais, fundo e teto | ACM (alumínio composto) 3 mm + manta térmica aluminizada 10 mm | Isolamento barato; reduz a perda de calor (≈ 1,5 W/m²K contra ≈ 5 W/m²K do acrílico) |
| Portas frontais | Policarbonato 4 mm (ou acrílico 4 mm) | Visualização da impressão. O PC suporta temperatura mais alta e quebra menos que o acrílico |
| Prateleira | MDF 6 mm + XPS 10 mm (ou ACM + manta) | Isolamento térmico entre os compartimentos; suporta os 4,6 kg do CFS |
| Base | MDF 15 mm + pés antivibração | A Hi vibra muito por ser bed slinger. A base pesada e os pés de borracha evitam ressonância nos painéis |
| Vedação | Fita EPDM adesiva nas portas | Sem vedação, a porta "fechada" vaza calor e umidade |

## 5. Balanço térmico estimado (dimensionamento do aquecedor)

```
Área da câmara ≈ 2·(0,60·0,65) + 2·(0,65·0,62) + 2·(0,60·0,62) ≈ 2,33 m²
  - porta frontal (PC 4 mm):   0,37 m² × U≈5,0 W/m²K = 1,9 W/K
  - restante (ACM + manta):    1,96 m² × U≈1,5 W/m²K = 2,9 W/K
  - frestas/infiltração:       ≈ 1,0 W/K
  Total ≈ 5,8 W/K

ΔT máximo (25 °C ambiente → 50 °C) = 25 K  →  Q ≈ 145 W em regime
```

A mesa aquecida da impressora já contribui com parte do calor (~60–100 W médios a 100 °C).
Por isso, um **aquecedor PTC de 200 W** com ventilador dá margem para o aquecimento inicial em ~15–25 min
sem operar no limite.

## 6. Limites de temperatura (por que 50 °C no máximo)

A Creality Hi **não foi projetada para câmara aquecida**. A fonte, a placa-mãe, a tela e as peças plásticas ficam dentro da câmara.
Por isso:

- **Alvo máximo de operação:** 50 °C no perfil ABS/ASA, ajustável até 52 °C (o nó recusa acima disso)
- **Alerta:** 55 °C · **Crítico:** 60 °C · **Emergência (software):** 65 °C
- **Corte por hardware:** termostato bimetálico KSD301 de **70 °C**, em série com o aquecedor. Funciona mesmo se o ESP32 travar.

Os valores ficam em [`../config/limites.json`](../config/limites.json).
