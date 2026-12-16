# experimentos

Roteiros, dados brutos (CSV) e geradores de figuras e tabelas dos experimentos da E11. O texto, com hipóteses,
baselines, resultados e ameaças à validade, está em [`docs/experimentos.md`](../docs/experimentos.md).

| Arquivo | O que faz |
|---|---|
| `bancada.py` | X2 e X4: 150 ensaios térmicos com a física e o nó do simulador, sem relógio real (~30 s) |
| `x1_latencia.py` | X1: latência porta → aquecedor desligado, local × plataforma, na plataforma a 1× |
| `x3_robustez.py` | X3: Cygnus e Orion parados, na plataforma a 1× |
| `figuras.py` | gera `docs/figuras/E11-1.png` a `E11-4.png` dos CSVs (precisa do matplotlib) |
| `tabelas.py` | gera as tabelas do documento dos CSVs (`tabelas.md`) |
| `dados/` | os dados brutos: um CSV de resumo por experimento e as séries de temperatura |
