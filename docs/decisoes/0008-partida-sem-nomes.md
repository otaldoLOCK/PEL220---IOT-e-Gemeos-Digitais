# 0008 — Partida com um comando só: provisionador no Compose e dependências por estado

- **Status:** aceita (13/12/2026)
- **Requisitos:** RNF-06 (reprodutibilidade), RF-01 (publicar medidas), RF-05 (histórico)
- **Preocupações:** P5 (banca/professor), P8 (quem reproduz)

## Contexto

O material da disciplina proíbe subir tudo com `docker compose up` sem nomear os serviços. O motivo é a ordem: se o
nó publicar antes de o dispositivo estar cadastrado no IoT Agent, o agente cria por conta própria uma entidade
genérica `Thing:<id>` com os nomes curtos do MQTT (`t`, `h`) (Aula 6). O modelo de dados (decisão 0007) se perde,
e o histórico e o painel passam a ler a entidade errada. Na aula, a ordem certa depende de quem opera:
1. subir Orion e IoT Agent;
2. provisionar pelo Postman;
3. só então ligar o dispositivo.

A entrega final pede o contrário (Aula 5, S48 e S57): `cp .env.example .env` e `docker compose up -d --wait`, **e
nada mais**, num clone limpo. Num clone limpo nada existe ainda: nem os dispositivos, nem as três subscrições de que a
plataforma depende (histórico, controlador e gêmeo).

## Decisão

1. **Um serviço `provisionador` dentro do Compose**, que roda uma vez e sai:
   - espera o Orion e o IoT Agent passarem no healthcheck (`depends_on: condition: service_healthy`);
   - cria a estufa, o grupo de serviço, os 13 dispositivos (`dispositivos.json`) e a subscrição do histórico;
   - é **idempotente**: o que já existe é mantido, nada é apagado. Por isso a mesma partida serve ao clone limpo e ao
     Orion definitivo, que já tem tudo.
2. **Quem publica ou assina espera o provisionador terminar com sucesso**
   (`depends_on: provisionador: condition: service_completed_successfully`). Isso vale para o simulador (o nó), o
   controlador e o gêmeo. Se o provisionamento falhar, o nó não sobe, e assim não nasce `Thing:<id>`.
3. **Cada consumidor cria a própria subscrição na partida, se ela ainda não existir.** O controlador (E7) e o gêmeo
   (E10) fazem isso; a do histórico (E8) é criada pelo provisionador, e o Cygnus não sabe criar a sua.
4. **`--wait` mais healthchecks** em todo serviço que fica no ar. O comando só devolve o terminal quando tudo
   responde, ou falha com o nome do serviço que não ficou pronto.
5. **Nada que mude sozinho entre duas máquinas:**
   - toda imagem tem versão exata (`mysql:8.0.46`, não `mysql:8.0`), e as quatro imagens do projeto partem de
     `python:3.12.14-slim`;
   - as quatro imagens do projeto têm `pull_policy: build`: são sempre construídas do código da pasta e nunca
     procuradas no Docker Hub;
   - as senhas vêm do `.env`, que fica fora do Git (decisão 0004 e E12). O `.env.example` funciona como está. Se uma
     senha faltar, o Compose para com a mensagem `defina ... no .env` (`${VAR:?}`).

## Alternativas

| Alternativa | Por que foi descartada | Custo de adotá-la |
|---|---|---|
| A. Ordem manual, como na aula: subir por nome, provisionar no Postman, ligar o nó | depende de quem opera; um passo esquecido cria `Thing:<id>` sem aviso; não cumpre "só o comando" | nenhum contêiner a mais |
| B. O nó espera sozinho: consulta o IoT Agent em laço até o próprio dispositivo existir | acopla o firmware à API de administração da plataforma, coisa que o ESP32 real não deveria conhecer; não resolve as subscrições | um laço a mais no simulador |
| C. Grupo com `autoprovision: false`: o IoT Agent recusa dispositivo desconhecido em vez de criar `Thing` | evita o lixo, mas não cadastra nada: a medida seria perdida até alguém provisionar; vale como **segunda camada**, não como solução | mudar o grupo já criado no Orion definitivo (o provisionador hoje não altera o que existe) |
| D. Script de partida dentro da imagem do Orion ou do IoT Agent | mistura a configuração da estufa com imagens oficiais da FIWARE e perde a versão exata da imagem | manter imagem própria do Orion |
| **E. Provisionador idempotente no Compose + dependências por estado + versões exatas (escolhida)** | — | um contêiner a mais, que sai em ~2 s; a lista de dispositivos mora em `dispositivos.json` |

## Consequências

- **Verificado num clone limpo, em volumes vazios** (13/12/2026, `docs/reprodutibilidade.md`): subiu em 28 s, com 15
  entidades, 3 subscrições e nenhuma `Thing:`. Todos os testes passaram.
- Rodar o provisionador de novo não duplica nada; o teste do histórico (E8) confere isso.
- O provisionador **não remove** um dispositivo tirado do `dispositivos.json`. Remover continua sendo à mão (Postman).
- Com `pull_policy: build`, cada `up` reconstrói as quatro imagens do projeto. O cache do Docker deixa isso em
  segundos, e uma mudança no código entra sem `--build`.
- Uma versão exata não se corrige sozinha: atualizar uma imagem passa a ser uma decisão, com teste.
