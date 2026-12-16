# 0001 — A mesa fica no padrão do material; a câmara é aquecida por um aquecedor próprio

- **Status:** aceita (09/12/2026)
- **Requisitos relacionados:** RF-02, RNF-01, RNF-02, RNF-04 (`docs/arquitetura.md`, seção 1.7)
- **Hipótese relacionada:** H1 (baseline B1)

## Contexto

A mesa aquecida da Creality Hi é a única fonte de calor que já existe dentro da estufa. Uma ideia tentadora é
usá-la para aquecer a câmara, de dois jeitos:
- subindo a temperatura dela acima do padrão do material;
- deixando-a ligada antes e entre as impressões.

Com isso, não seria preciso nenhum aquecedor extra.

A troca de calor da mesa com o ar é proporcional a (T_mesa − T_câmara). Pela face superior de 260 × 260 mm, com
convecção e radiação (~16 W/m²K), o coeficiente fica em k ≈ 1,1 W/K. No padrão de cada material, o equilíbrio da
estufa fechada **sem aquecedor**, com UA = 5,8 W/K, é:

| Material | Mesa | Câmara com a sala a 25 °C | Câmara com a sala a 18 °C | Alvo da câmara |
|---|---|---|---|---|
| PLA | 60 °C | ~31 °C | ~25 °C | 30 °C |
| PETG | 80 °C | ~34 °C | ~28 °C | 38 °C |
| ABS | 100 °C | **~37 °C** | **~31 °C** | **50 °C** (mínimo 40) |

Equilíbrio: T = (UA·T_sala + k·T_mesa) / (UA + k). Valores a confirmar no simulador (E6) e no experimento B1 (E11).

**No ABS, a mesa no padrão não leva a câmara à faixa de trabalho.** Para chegar a 50 °C só com a mesa, ela
precisaria ficar perto de **180 °C** (k·(T_mesa − 50) = UA·(50 − 25)), muito acima do que qualquer mesa
doméstica suporta.

## Decisão

1. **A temperatura da mesa segue o padrão de cada material** (PLA 60 °C, PETG 80 °C, ABS 100 °C). Esse valor vem
   do perfil do fatiador.
2. **A estufa não controla a mesa.** Quem a controla é a impressora. Para a estufa, a mesa é uma **entrada** do
   modelo térmico (`config/limites.json` → `temp_mesa` e `mesa.k_troca_w_por_k`), nunca um atuador.
3. A câmara é aquecida por um **aquecedor PTC de 200 W dedicado**, com controle próprio e intertravamentos.
4. A estufa só aquece com uma **tarefa ativa**, e a mesa também só fica quente durante a impressão. Nenhum dos dois
   fica quente "esperando" a próxima peça.

## Por que não usar a mesa como aquecedor

- **Degradação da superfície de impressão.** Manter a mesa mais quente que o necessário, por longos períodos,
  envelhece a superfície onde a peça adere (PEI, chapa texturizada, adesivo da base magnética). As consequências:
  - a adesão da primeira camada piora;
  - aparecem bolhas e manchas;
  - a vida útil da chapa encurta;
  - nas bases magnéticas, o calor prolongado enfraquece o ímã.

  A mesa é uma peça de desgaste. Usá-la como aquecedor de ambiente transforma um consumível num ponto de falha da
  impressão.
- **Qualidade da peça.** A temperatura da mesa é um parâmetro de processo do material. Acima do padrão, a primeira
  camada amolece demais: surge o "pé de elefante", a peça adere em excesso e fica difícil de soltar.
- **Não alcança o alvo.** Mesmo no limite da mesa, a câmara do ABS não chega a 50 °C (tabela acima).
- **Fora do controle da estufa.** Mudar a temperatura da mesa exigiria intervir no firmware ou no fatiador da
  impressora, o que está fora do escopo e pode afetar a garantia.
- **Energia e tempo.** A mesa aquece o ar mal: o calor sai por uma face só e o ar fica estratificado. Com τ ≈ 34 min,
  o equilíbrio leva ~1,7 h.

## Alternativas consideradas

| Alternativa | Por que foi descartada | Custo de adotá-la |
|---|---|---|
| A. Subir a mesa acima do padrão para aquecer a câmara | não chega a 50 °C; degrada a chapa; piora a primeira camada | troca de chapa mais frequente; peças com defeito |
| B. Deixar a mesa ligada antes e entre impressões como pré-aquecimento | desgaste contínuo e consumo sem impressão; contraria a regra "só aquece com tarefa ativa" (RF-03) | energia e vida útil da chapa |
| C. Só fechar a estufa, sem aquecedor (**baseline B1**) | equilíbrio de ~37 °C para o ABS com sala a 25 °C, abaixo da faixa de 40–52 °C | nenhum custo extra, mas não atende o ABS |
| **D. Aquecedor PTC dedicado, mesa no padrão (escolhida)** | — | PTC + SSR + KSD301 + fusível (~R$ 150 na BOM); mais um elemento quente que exige intertravamentos |

## Consequências

- A pergunta de pesquisa passa a comparar o sistema com **B1 (mesa no padrão, sem aquecedor)**, e não com uma mesa
  "forçada". É a comparação justa.
- O simulador (E6) precisa da mesa como **fonte de calor separada** do aquecedor, com a temperatura de cada perfil.
- O controlador usa o calor da mesa como **antecipação** (*feedforward*): ele já sabe que a mesa cede ~55–80 W no ABS
  e dosa o PTC de acordo.
- Ganho secundário: aquecer a câmara pelo ar, e não pela mesa, reduz a diferença de temperatura entre a base e o
  topo da peça. É essa diferença que causa o warping.

## A verificar

- [ ] Temperatura máxima da mesa da Creality Hi e tipo de chapa (folha de dados ou manual).
- [ ] Referência sobre a degradação de PEI ou bases magnéticas com o calor (para o artigo, seção II).
- [ ] k ≈ 1,1 W/K: conferir a ordem de grandeza com uma referência de convecção natural em placa horizontal aquecida.
