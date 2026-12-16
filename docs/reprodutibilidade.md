# Reprodutibilidade: o repositório num clone limpo (E13)

> Etapa E13 do roteiro. Decisão: `docs/decisoes/0008-partida-sem-nomes.md`. O passo a passo para quem vai rodar está
> no `README.md` da raiz; este documento registra **como** a reprodução foi testada e **o que** deu. Requisito:
> RNF-06 (`docs/arquitetura.md`).

## 0. Para quem vai escrever o artigo

**Resumo em prosa.** Um trabalho de plataforma só vale se outra pessoa consegue rodá-lo. O critério da disciplina é
duro: copiar o arquivo de configuração e dar **um único comando**, sem nomear serviços nem clicar em nada. A
dificuldade é a ordem de partida. Se o nó da estufa publicar antes de o dispositivo estar cadastrado, a plataforma
cria uma entidade genérica errada (`Thing`). Num computador novo, além disso, não existem ainda as três assinaturas
de que histórico, controlador e gêmeo dependem.

A solução (decisão 0008) põe o cadastro dentro do próprio Compose:
- um **provisionador** roda uma vez, cadastra o que falta e sai;
- o nó, o controlador e o gêmeo só ligam depois que ele termina com sucesso;
- cada imagem tem versão exata, e as senhas vêm de um `.env` que fica fora do Git.

O teste repetiu o que outra pessoa faria. Uma cópia só com o que entra no Git (sem `.env`, sem caches) subiu em
**volumes vazios**, separados dos dados do projeto, com os dois comandos do README. Em **28 s** os 12 contêineres
estavam prontos, com 15 entidades, 3 assinaturas e nenhuma `Thing`. Todos os testes automáticos passaram nessa
instalação nova, inclusive o painel do Grafana (31/31). O experimento de bancada (X2 e X4) gerou CSVs **idênticos
byte a byte** aos do repositório.

**Glossário.**

| Termo | Significado |
|---|---|
| clone limpo | cópia do repositório com só o que está no Git: sem `.env`, sem dados, sem imagens construídas |
| volume vazio | o banco de cada serviço começa do zero, como num computador que nunca rodou o projeto |
| provisionador | contêiner que roda uma vez na partida, cadastra estufa, dispositivos e assinatura do histórico, e sai |
| idempotente | rodar de novo não muda nada: o que já existe é mantido, nada é duplicado nem apagado |
| `--wait` | o comando só devolve o terminal quando todos os serviços passam no healthcheck |
| versão exata | `mysql:8.0.46` em vez de `mysql:8.0`, que muda sozinho quando sai uma correção |
| `pull_policy: build` | a imagem é sempre construída do código da pasta; o Docker não a procura na internet |
| `Thing:<id>` | entidade genérica que o IoT Agent cria quando recebe medida de um dispositivo não cadastrado |

## 1. Como o teste foi feito

**Figura E13-1.** O teste de clone limpo, feito sem tocar no Orion definitivo do projeto.

```mermaid
flowchart TB
    a["copiar só o que<br/>entra no Git<br/>(git ls-files)"] --> b["parar a plataforma<br/>do projeto<br/>(down, sem -v)"]
    b --> c["apagar as 4 imagens<br/>do projeto"]
    c --> d["cp .env.example .env<br/>docker compose up -d --wait<br/>(projeto estufae13)"]
    d --> e{"todos<br/>saudáveis?"}
    e -- "sim" --> f["conferir entidades,<br/>assinaturas e<br/>ausência de Thing"]
    f --> g["rodar os testes<br/>e um experimento<br/>na cópia"]
    g --> h["apagar só os volumes<br/>estufae13_*"]
    h --> i["religar a plataforma<br/>do projeto"]
    e -- "não" --> j["corrigir no<br/>repositório e<br/>repetir"]
    j --> d
```

1. **A cópia.** `git ls-files --others --exclude-standard` lista exatamente o que um `git add` levaria. Foram 156
   arquivos (14 MB), copiados para uma pasta temporária. O `.env` e o `__pycache__` ficaram de fora, pelo `.gitignore`.
2. **Volumes vazios sem perder o Orion definitivo.** A plataforma do projeto foi parada com `docker compose down`
   (sem `-v`), e os volumes `estufa_*` ficaram intactos. A cópia subiu como projeto `estufae13`
   (`COMPOSE_PROJECT_NAME`). Assim o Docker criou volumes novos `estufae13_*`, vazios, sem trocar nenhuma linha do
   repositório.
3. **Imagens do zero.** As quatro imagens do projeto (`estufa/*`) foram apagadas antes, para que a cópia as
   construísse. As imagens oficiais (Orion, Mongo, MySQL…) já estavam no computador. Numa máquina nova elas são
   baixadas uma vez, cerca de 5,5 GB em disco.
4. **O comando do README, e nada mais:** `cp .env.example .env` e `docker compose up -d --wait`. O `.env.example`
   funciona como está, com as senhas de exemplo.
5. Ao fim, `docker compose -p estufae13 down -v` apagou só a cópia, e a plataforma do projeto voltou com o mesmo
   comando de sempre.

O que este teste **não** cobre: outra máquina, outro sistema operacional e o download das imagens oficiais. O teste
foi no mesmo Windows 11 com Docker Desktop. A pessoa que for apresentar deve repetir o README num segundo computador
antes da entrega (§4).

## 2. Resultado (13/12/2026)

**Tabela E13-1.** O clone limpo, em volumes vazios.

| Verificação | Resultado |
|---|---|
| `docker compose up -d --wait` | código 0 em **28 s**; 10 serviços saudáveis e 2 de partida (`provisionador`, `mysql-usuarios`) encerrados com 0 |
| provisionador | 13 dispositivos novos, 0 existentes; assinatura do histórico criada (201) |
| entidades no Orion (`fei` `/pel220`) | 15 (estufa, gêmeo, 13 dispositivos); **nenhuma `Thing:`** |
| assinaturas | 3, todas `active`: histórico (E8), controlador (E7), gêmeo (E10) |
| subir de novo sem apagar nada | 0 novos, 13 mantidos; nenhuma assinatura duplicada |

**Tabela E13-2.** Os testes automáticos rodados de dentro da cópia, contra a instalação nova.

| Teste | Etapa | Resultado | Tempo |
|---|---|---|---|
| `simulador/testar_simulador.py` | E6 | 36/36 | ~2 min |
| `controlador/testar_controlador.py` | E7 | 31/31 | ~4 min |
| `historico/testar_historico.py` | E8 | 19/19 | ~3 min |
| `grafana/testar_painel.py` | E9 | **31/31** | < 1 min |
| `gemeo/testar_gemeo.py` | E10 | 14/14 | ~25 min |
| `seguranca/testar_broker.py` | E12 | 13/13 | ~1 min |
| `seguranca/testar_falsificacao.py` | E12 | 8/8 | ~1 s |
| `experimentos/bancada.py` (X2 e X4) | E11 | 6 CSVs **idênticos** aos do repositório | 18 s |
| `experimentos/x1_latencia.py --n 5` (X1, na plataforma) | E11 | roda; mediana local 469 ms, plataforma 1472 ms (no repositório, n = 40: 493 e 1490 ms) | 33 s |

O painel deu 31/31 aqui, contra 28/31 na plataforma do projeto ao fim da E12. A diferença confirma a explicação da
E12: três painéis olham a "última tarefa", e lá a última tarefa nunca tinha chegado a imprimir. Na cópia, o teste do
controlador rodou antes e deixou uma tarefa completa.

## 3. O que mudou na E13

O mecanismo de partida (provisionador e dependências) já existia desde a E5. A E13 o testou do zero e fechou três
pontas:

| Mudança | Por quê |
|---|---|
| `mysql:8.0` → `mysql:8.0.46`, `mongo:6.0` → `mongo:6.0.28`, `python:3.12-slim` → `python:3.12.14-slim` | eram as três imagens sem versão exata; as novas tags são as mesmas imagens que rodaram nos testes (mesmo digest no MySQL e no Mongo) |
| `pull_policy: build` nas quatro imagens do projeto | no clone limpo, o Compose tentava antes baixar `estufa/*` do Docker Hub e mostrava `pull access denied`. Funcionava, mas assustava quem roda pela primeira vez |
| `README.md` reescrito | requisitos, `.env`, o comando, o que abrir, como rodar cada teste e experimento, como parar |
| decisão 0008 | registra a solução e as alternativas |

## 4. A conferir antes da entrega

- [ ] Repetir o README num **segundo computador** (o do parceiro), anotando o tempo do primeiro `up` com download.
- [ ] Copiar para "Projeto final - IAAAR", fazer o commit e criar a tag:
  `git tag -a entrega-final -m "Entrega final PEL 220"` e `git push origin entrega-final`.
- [ ] Conferir que o `.env` **não** aparece em `git status` antes do primeiro commit.
