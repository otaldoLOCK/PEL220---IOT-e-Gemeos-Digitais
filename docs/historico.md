# Histórico da estufa (E8)

> Etapa E8 do roteiro. Arquivos: os serviços `mysql-db` e `cygnus` do `plataforma/docker-compose.yml`, o passo 5 do
> provisionador (`plataforma/provisionador/provisionar.py`) e a pasta `plataforma/historico/` (`consultas.sql`,
> `testar_historico.py`). Decisão: [0004](decisoes/0004-historico-cygnus-mysql.md).

## 0. Para quem vai escrever o artigo

**Resumo em prosa.** O Orion guarda só o presente: o último valor de cada atributo. Para desenhar curvas e medir os
experimentos, é preciso o passado. Na E8, uma **subscrição** pede ao Orion que avise o **Cygnus** a cada atualização
de qualquer entidade da estufa. O Cygnus grava cada aviso num banco **MySQL 8.0**, que roda num contêiner do mesmo
`docker-compose.yml`. Ele cria uma tabela por entidade e grava uma linha por atributo, **tudo como texto**; por isso,
as consultas numéricas precisam converter o valor (`CAST`). O banco tinha passado a PostgreSQL na E5 e voltou ao
MySQL no começo da E8, por decisão do autor: é o caminho exato das Aulas 7 e 8. A unidade (`unitCode`) e os dois
carimbos de tempo (o do nó e o da chegada à plataforma) também vão para o banco, o que permite medir a latência X1
direto no histórico. Um teste automático passou em 19 de 19 verificações. Ele mostrou também o limite do mecanismo:
com o Cygnus parado por 40 s, o histórico ficou com um buraco de ~50 s, porque o Orion registra a falha mas não
reenvia o que perdeu.

**Glossário.**

| Termo | Significado |
|---|---|
| contexto × histórico | o presente (Orion, MongoDB) × o passado (Cygnus, MySQL) |
| Cygnus | conector do FIWARE que recebe notificações do Orion e grava em um banco (aqui, o *sink* MySQL) |
| *sink* | o "destino" do Cygnus: MySQL, PostgreSQL, MongoDB… Cada um tem suas variáveis de configuração |
| normalizado | formato do NGSI v2 em que cada atributo vem com `type`, `value` e `metadata` (onde está o `unitCode`) |
| *throttling* | intervalo mínimo entre notificações de uma subscrição; vale para a subscrição inteira, por isso não é usado |
| `timesSent`, `lastSuccessCode`, `failsCounter` | contadores da subscrição no Orion: quantas enviou, a última resposta, quantas falharam seguidas |
| buraco | intervalo sem linhas no histórico porque o Cygnus ou o banco estavam fora; o Orion não reenvia |

## 1. O caminho de uma medida até o banco

**Figura E8-1.** De uma publicação MQTT do nó até uma linha no MySQL. A subscrição é criada uma vez pelo provisionador
(passo 5). O Orion notifica o Cygnus a cada atualização, no formato normalizado; o Cygnus transforma cada atributo em
uma linha da tabela da entidade. O controlador tem a sua própria subscrição (E7), separada desta.

```mermaid
flowchart LR
    no["Nó<br/>publica a cada 5 s"]
    iota["IoT Agent<br/>acrescenta TimeInstant"]
    ori["Orion<br/>o presente"]
    cyg["Cygnus 3.11<br/>sink MySQL"]
    db[("MySQL 8.0<br/>banco fei")]
    prov["Provisionador<br/>passo 5"]
    gra["Grafana (E9)<br/>consultas com CAST"]
    no -- "MQTT" --> iota -- "atualiza a entidade" --> ori
    prov -. "cria a subscrição<br/>uma vez" .-> ori
    ori -- "notificação normalizada<br/>(cada atualização)" --> cyg
    cyg -- "1 linha por atributo<br/>tudo em texto" --> db
    db --> gra
```

| Onde | O que vira | Exemplo |
|---|---|---|
| `fiware-service` | o banco | `fei` |
| `fiware-servicepath` + id + tipo | a tabela | `pel220_urn_ngsi-ld_ChamberSensor_001_ChamberSensor` |
| cada atributo da notificação | uma linha | `attrName = temperature`, `attrType = Number`, `attrValue = '25.81'` |
| metadados do atributo | a coluna `attrMd` (JSON em texto) | `[{"name":"unitCode","type":"Text","value":"CEL"}, …]` |
| a chegada ao Cygnus | `recvTimeTs` (ms) e `recvTime` | `2026-12-10 18:31:32.557` |

As nove colunas são todas `text`. A temperatura sai como número com
`CAST(attrValue AS DECIMAL(6,2))`; as consultas prontas (série, temperatura e UR lado a lado, modos, intertravamentos,
atraso nó → plataforma, buracos e volume) estão em [`plataforma/historico/consultas.sql`](../plataforma/historico/consultas.sql).

**A subscrição do histórico** (`provisionar.py`, passo 5):

| Campo | Valor | Por quê |
|---|---|---|
| entidades | `idPattern: .*` (as 14) | o histórico é de tudo |
| condição | vazia: qualquer atributo | o `TimeInstant` muda a cada medida, então cada medida vira uma linha, mesmo com valor igual |
| atributos | 22: medidas, estados, `activeSetpoint`, `speed`, tarefa (`mode`, alvo, material…), `dateObserved`, `TimeInstant` | os resultados de comando (`_status`, `_info`) ficam de fora |
| formato | `normalized` | leva a unidade e os carimbos |
| *throttling* | nenhum | ele vale para a subscrição inteira e derrubaria entidades (Aula 8) |

## 2. Quando o Cygnus ou o banco caem

**Figura E8-2.** O que acontece com uma notificação quando o Cygnus está fora. O Orion tenta, falha, conta a falha e
segue em frente: não há fila nem reenvio. O buraco no histórico tem o tamanho da parada, mais o tempo de o Cygnus
voltar. O controle não é afetado: o controlador tem a sua própria subscrição.

```mermaid
sequenceDiagram
    participant O as Orion
    participant C as Cygnus
    participant M as MySQL
    O->>C: notificação (medida das 18:33:00)
    C->>M: INSERT de uma linha por atributo
    Note over C: docker stop estufa-cygnus
    O-xC: notificação (18:33:05)
    Note over O: failsCounter + 1<br/>a medida não é guardada
    O-xC: notificações seguintes
    Note over C: docker start: ~7 s para subir
    O->>C: notificação (18:33:51)
    C->>M: INSERT
    Note over M: buraco de ~50 s entre 18:33:00 e 18:33:51
```

Se for o MySQL que reinicia, o Cygnus registra "Communications link failure", perde as notificações daquele
intervalo e reconecta sozinho, sem precisar reiniciar.

## 3. Decisões tomadas nesta etapa

- **De volta ao MySQL** (decisão 0004 revista outra vez). O PostgreSQL em contêiner da E5 foi trocado pelo MySQL 8.0 das
  aulas: as consultas e o painel do Grafana da Aula 8 servem de referência direta. O argumento do contêiner continua:
  `docker compose up` sobe também o banco, e a banca não instala nada.
- **A senha no `.env`.** `MYSQL_SENHA` mora no `.env`, fora do Git; o `.env.example` traz um valor de exemplo. Sem ela,
  o Compose se recusa a subir (`${MYSQL_SENHA:?…}`).
- **`mysql_native_password`.** O conector JDBC do Cygnus não fala o `caching_sha2_password`, padrão do MySQL 8. O
  contêiner sobe com o método antigo.
- **O provisionador cria a subscrição.** É idempotente como o resto: procura pela descrição e não duplica. A
  descrição não tem parênteses, porque o Orion os recusa (aprendido na E7).
- **Condição vazia.** Cada medida vira uma linha, mesmo quando o valor não muda. Assim, a ausência de linhas
  significa perda de dado, e não "nada mudou". É isso que permite medir X3 com a consulta de buracos.
- **Log do Cygnus em WARN.** Em INFO, ele registra cada INSERT; é útil para aprender, mas enche o log em minutos.

## 4. Resultado do teste (10/12/2026)

`python plataforma/historico/testar_historico.py`: **19/19 verificações**.

| Verificação | Resultado |
|---|---|
| Subscrição | uma só; ativa, normalizada, sem *throttling*; o Cygnus responde 200 |
| Tabelas | 14, uma por entidade; nove colunas, todas `text` |
| Série | uma linha de temperatura a cada 5–6 s; o `CAST` devolve o mesmo valor que o Orion (25,77 °C) |
| Unidade e carimbos | `unitCode CEL` no `attrMd`; `dateObserved` e `TimeInstant` no banco, atraso nó → IoT Agent com mediana de **33 ms** |
| Modo da estufa | iniciar uma tarefa no controlador grava `HEATING`; encerrar grava `COOLING`/`IDLE` |
| Cygnus parado 40 s | `failsCounter` sobe; nada é gravado; ao voltar, grava de novo (~47 s depois de parar); a subscrição volta a `active`; a consulta de buracos acha **46–51 s** sem dados |
| MySQL reiniciado | o histórico continua lá (112 → 112 linhas); o Cygnus reconecta sozinho |
| Provisionador de novo | "subscrição do histórico já existe (mantida)"; continua uma só |

**Volume medido:** cerca de 27 mil linhas por hora numa janela de 5 min que incluiu a parada do Cygnus; em regime,
perto de 30 mil por hora (~9 MB/h). Na partida, 3 notificações chegaram antes de o Cygnus criar a tabela e foram
perdidas (registradas em `fei_error_log`).

## 5. Como usar

```
cd plataforma
docker compose up -d --wait                       sobe tudo, inclusive mysql-db e cygnus
docker exec -it estufa-mysql mysql -uroot -p fei  console SQL (senha: MYSQL_SENHA do .env)
docker exec -i estufa-mysql mysql -uroot -p fei < historico/consultas.sql
python historico/testar_historico.py              teste de aceitação (≈ 3 min)
docker logs -f estufa-cygnus                      avisos e erros do Cygnus
```

Do computador, qualquer cliente MySQL (MySQL Workbench, DBeaver) abre `127.0.0.1:3306`, usuário `root`.

## 6. A conferir depois

- E9: a fonte de dados do Grafana com um usuário só de leitura, em vez do `root`.
- E11/X3: repetir a parada do Cygnus com durações diferentes e medir o buraco; comparar com a idade do dado.
- E12: uso contínuo exigiria retenção (apagar ou agregar linhas antigas); fica como limitação no artigo.
