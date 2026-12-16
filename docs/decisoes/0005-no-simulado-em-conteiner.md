# 0005 — Nó simulado em contêiner, com o mesmo contrato MQTT do ESP32

- **Status:** aceita (09/12/2026)
- **Requisitos:** RNF-06, e todos os experimentos (X1–X4)
- **Preocupações:** P8, P5

## Contexto

Não há estufa construída nem placa montada: a BOM custa ~R$ 1.885 e o prazo é de 5 dias. Os experimentos exigem
repetições (*n* ≥ 30), três temperaturas de sala, baselines (B0, B1, B2) e falhas injetadas (porta aberta, sensor
travado, SSR em curto). E o repositório precisa subir com `docker compose up` em qualquer máquina.

## Decisão

Um contêiner `estufa-simulada`, no molde do `estufa_simulada` da Aula 8, com:
- **física**: modelo térmico de 1ª ordem (UA = 5,8 W/K, C = 12 000 J/K, PTC 200 W, mesa por material com
  k ≈ 1,1 W/K) e o modelo de umidade da CFS;
- **nó**: leituras com ruído e falhas, intertravamentos da decisão 0002, comandos;
- o **mesmo contrato MQTT** do ESP32 (`/json/<apikey>/<id>/attrs`, `/<apikey>/<id>/cmd`, `cmdexe`);
- relógio acelerado configurável e semente aleatória, para repetir ensaios.

## Alternativas

| Alternativa | Por que foi descartada | Custo de adotá-la |
|---|---|---|
| A. Wokwi (ESP32 simulado no navegador, Aula 3) | não sobe com `docker compose`; exige ponte para um broker público; não simula a física da câmara (só potenciômetros); não dá para repetir 30 ensaios automaticamente | firmware mais próximo do real |
| B. ESP32 real com sensores na bancada | sem a estufa, os sensores medem a sala: os experimentos não teriam a física da câmara | TRL maior nas funções de leitura; compra e montagem |
| **C. Contêiner simulado (escolhida)** | — | o resultado vale para o **modelo**, não para a estufa real: TRL 4; a validade depende dos parâmetros (UA, C, k), que precisam de referência; o firmware real ainda teria de ser escrito |

## Consequências

- O artigo declara, na seção IV, o que é real e o que é simulado (tabela real × simulado em `docs/dispositivos.md`).
- O gêmeo (E10) compara a **verdade do modelo** com o que a plataforma sabe. A validação usa ensaios não usados no
  ajuste.
- Trabalho futuro: o ESP32 real entra no lugar do contêiner sem mudar a plataforma (decisão 0003), o que leva a TRL 5.
