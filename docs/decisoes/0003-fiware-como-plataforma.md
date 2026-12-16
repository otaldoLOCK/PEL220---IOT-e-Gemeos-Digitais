# 0003 — FIWARE (Orion + IoT Agent JSON) entre o nó e as aplicações

- **Status:** aceita (09/12/2026)
- **Requisitos:** RF-01, RF-06, RF-07, RF-08, RNF-06
- **Preocupações:** P5, P6, P8

## Contexto

Quatro aplicações consomem o estado da estufa: o controlador, o gêmeo, o histórico e o painel. Pelo menos duas
delas também comandam (controlador e usuário). O nó pode ser simulado ou real (decisão 0005), e a troca não deve
exigir mudança nas aplicações.

## Decisão

Usar a pilha FIWARE da disciplina (versões da Aula 8):
- **Mosquitto 2.0.18** como broker;
- **IoT Agent JSON 3.7.0** traduzindo MQTT ↔ NGSI-v2;
- **Orion 4.1.0** guardando o contexto atual.

As aplicações só falam com o Orion: leem, assinam e comandam por `PATCH`. O nó só fala MQTT com o IoT Agent.

## Alternativas

| Alternativa | Por que foi descartada | Custo de adotá-la |
|---|---|---|
| A. MQTT direto: aplicações assinam os tópicos e um *ingestor* grava no banco | cada aplicação precisa conhecer o formato de cada dispositivo (N×M); não há "estado atual" consultável nem subscrição com condição; o comando não tem confirmação padronizada (`_status`, `_info`) | menos contêineres (3 a 4 a menos), menor latência e menos memória |
| B. API e banco próprios (ex.: Flask + PostgreSQL) | reinventa contexto, subscrições e provisionamento; sem modelo de dados padrão | código próprio para manter e testar |
| **C. FIWARE (escolhida)** | — | cinco contêineres a mais (Orion, Mongo, IoT Agent, Cygnus, MySQL), cerca de 1–1,5 GB de RAM num PC de 8 GB; latência extra de comando, medida em X1; a regra "provisionar antes de publicar" |

## Consequências

- O modelo de dados segue as convenções NGSI-v2 da Aula 6: ids URN, tipos em inglês, `ref*` como Relationship,
  `unitCode` (E4).
- O nó real substitui o simulado **sem mudar nada** nas aplicações. É o mesmo contrato `/json/<apikey>/<id>/attrs`.
- A latência adicional da plataforma é aceitável porque a segurança não depende dela (decisão 0002).
- A memória do PC é um limite real: fechar outros programas durante os experimentos.
