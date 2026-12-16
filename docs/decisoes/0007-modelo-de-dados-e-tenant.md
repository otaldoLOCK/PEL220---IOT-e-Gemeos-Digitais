# 0007 — Modelo de dados: um tipo por papel, nomes dos Smart Data Models e tenant da disciplina

- **Status:** aceita (10/12/2026)
- **Requisitos:** RF-01 (publicar medidas), RF-05 (histórico), RNF-06 (reprodutibilidade)
- **Preocupações:** P5 (banca/professor), P8 (quem reproduz)

## Contexto

A E4 precisa fixar quatro coisas antes de a plataforma subir (E5):
- os **tipos** das entidades no Orion;
- os **nomes** dos atributos;
- o **tenant**, isto é, o cabeçalho `fiware-service` / `fiware-servicepath`;
- a **chave** (`apikey`) dos tópicos MQTT.

Os identificadores aparecem em vários lugares: provisionamento, tópicos, subscrições, nomes das tabelas do MySQL e
consultas do Grafana. Por isso, mudar um deles depois exige mudar todos juntos (Aula 6, seção 2.9).

## Decisão

1. **Um tipo de entidade por papel do dispositivo**, como na estufa da Aula 8: `ChamberSensor`, `DoorSensor`,
   `Heater`, `Fan`… Cada entidade traz `refEnclosure` apontando para a estufa (`urn:ngsi-ld:Enclosure:001`), como
   `refGreenhouse` na Aula 8. Ids em URN: `urn:ngsi-ld:<Tipo>:<nnn>`.
2. **Nomes de atributos dos Smart Data Models da FIWARE onde eles existem**: `temperature`, `relativeHumidity`,
   `dateObserved`, `refX` para relações. Onde não existem, inglês em camelCase com o mesmo estilo: `doorState`,
   `heaterPower`, `interlock`.
3. **Todo número leva o metadado `unitCode`**, com o código UN/CEFACT: `CEL` (°C), `P1` (%), `RPM`, `SEC`.
4. **Dois carimbos de tempo por medida**:
   - `dateObserved`: quando o nó mediu, enviado pelo próprio nó;
   - `TimeInstant`: quando o IoT Agent recebeu (`IOTA_TIMESTAMP=true`).

   A diferença entre os dois é a latência medida no experimento X1.
5. **Tenant da disciplina:** `fiware-service: fei`, `fiware-servicepath: /pel220`.
6. **Chave própria:** `apikey = estufa`. Os tópicos ficam `/json/estufa/<device_id>/attrs`.

## Alternativas

| Alternativa | Por que foi descartada | Custo de adotá-la |
|---|---|---|
| A. Um tipo genérico `Device` do Smart Data Model, com `controlledProperty` | as consultas por papel (`type=DoorSensor`) e as subscrições por tipo ficariam com filtros `q` em todo lugar; diverge do padrão que a disciplina ensina | aderência maior ao modelo padrão |
| B. Uma única entidade `Enclosure` com todos os atributos | o IoT Agent liga um dispositivo a uma entidade; 13 dispositivos escrevendo na mesma entidade perdem o `TimeInstant` próprio de cada um e confundem quem escreve o quê | menos entidades, consulta única |
| C. `relativeHumidity` de 0 a 1, como no Smart Data Model | os sensores, o painel e os limites (`config/limites.json`) trabalham em %; converter em cada ponta é fonte de erro | aderência total ao modelo |
| D. Tenant próprio (`estufa` / `/`) | exige trocar tudo da tabela 2.9 da Aula 6 de uma vez, sem ganho para o trabalho; o banco do Cygnus passa a se chamar `estufa` | isolamento total dos exercícios das aulas |
| E. Manter `apikey = pel220`, como na Aula 8 | a estufa da Aula 8 e esta estufa publicariam com a mesma chave se rodassem juntas | nenhum: trocar a chave só mexe no grupo, nos dispositivos e nos tópicos |
| **F. Tipos por papel + nomes do SDM + `fei` `/pel220` + chave `estufa` (escolhida)** | — | diverge do SDM em `relativeHumidity` (escala em %, declarada pelo `unitCode` P1) e nos tipos próprios; precisa ser dito no artigo |

## Consequências

- O que é reaproveitado das Aulas 6–8: a coleção do Postman, o padrão de subscrição do Cygnus e as consultas
  `CAST(attrValue AS DECIMAL)` no Grafana. Muda só o nome dos tipos.
- O artigo (IV) diz onde segue e onde diverge dos Smart Data Models, com uma tabela curta (`docs/modelo-de-dados.md`,
  seção 8).
- A latência X1 depende de os relógios do nó e do IoT Agent estarem sincronizados:
  - no simulador, é o mesmo relógio do computador;
  - no ESP32 real, exigiria NTP (limitação a declarar).

## Nota da E12

A chave `estufa` agora também aparece na ACL do broker (`plataforma/mosquitto/acl`): o nó só publica em
`/json/estufa/+/attrs` e só lê `/estufa/+/cmd`. Trocar a `APIKEY` exige trocar essas linhas junto
(`docs/modelo-ameacas.md` §4).
