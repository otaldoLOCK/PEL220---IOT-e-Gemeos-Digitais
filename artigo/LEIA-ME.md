# artigo

Artigo no modelo INOVA FEI (etapa E14).

| Arquivo | O que é |
|---|---|
| `main.tex` | o artigo; o preâmbulo é o do modelo INOVA FEI, com o cabeçalho da PEL 220 no lugar do logotipo e as citações na ordem de aparição |
| `referencias.bib` | as 13 obras citadas (11 com DOI, 2 normas); lista comentada em `docs/referencias.md` |
| `figuras/` | as figuras do artigo, copiadas de `docs/figuras/` (a arquitetura foi redesenhada na horizontal para caber nas duas colunas) |
| `artigo.pdf` | o PDF entregue (7 páginas com as referências) |

**Compilar no Overleaf:** Novo projeto › Carregar projeto (.zip desta pasta); compilador pdfLaTeX; a bibliografia
sai com o Biber, que o Overleaf escolhe sozinho. Na primeira passada, `??` no lugar dos números é normal: compile de
novo.

O `artigo.pdf` foi gerado fora do Overleaf, com a mesma lista de referências formatada à mão no estilo IEEE (o
ambiente não tinha o Biber). O PDF que sair do Overleaf terá o mesmo texto; só a tipografia das referências pode
mudar um pouco. Se quiserem, substituam o `artigo.pdf` pelo do Overleaf.

Todos os números do artigo vêm de `experimentos/tabelas.md`, `docs/gemeo-digital.md` e `docs/modelo-ameacas.md`.
