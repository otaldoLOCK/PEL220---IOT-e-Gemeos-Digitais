# plataforma

A plataforma FIWARE da estufa em Docker. Explicação completa, figuras e resultados: `docs/plataforma.md`.

```
cp .env.example .env          (PowerShell: Copy-Item .env.example .env)
docker compose up -d --wait         sobe a plataforma, provisiona a estufa e liga o simulador
docker logs estufa-provisionador
```

| Pasta ou arquivo | O que é |
|---|---|
| `docker-compose.yml` | os serviços (E5 a E10, broker fechado na E12); imagens com versão exata (E13, decisão 0008) |
| `.env.example` | tenant, chave e portas; copie para `.env` (que fica fora do Git) |
| `mosquitto/` | configuração do broker MQTT; `acl` = quem publica e lê o quê (E12). Sem anônimo: usuários e senhas no `.env` |
| `seguranca/` | E12 (`docs/modelo-ameacas.md`): `python seguranca/testar_broker.py` (defesa no ar, ~1 min) e `python seguranca/testar_falsificacao.py` (mensagens falsas na bancada, ~1 s) |
| `provisionador/` | cria estufa, grupo e 13 dispositivos na partida; nunca apaga. `dispositivos.json` é a lista única |
| `simulador/` | E6: o nó e a física (`docs/simulador.md`); página em http://localhost:8080; teste: `python simulador/testar_simulador.py` |
| `gemeo/` | E10: o gêmeo digital (`docs/gemeo-digital.md`); estado em http://localhost:5002/status; validação: `python gemeo/testar_gemeo.py` (~25 min) |
| `grafana/` | E9: painel provisionado (`docs/painel.md`); http://localhost:3000; gerar: `python grafana/gerar_painel.py`; teste: `python grafana/testar_painel.py` |
| `historico/` | E8: consultas SQL (`consultas.sql`) e teste (`python historico/testar_historico.py`); `docs/historico.md` |
| `controlador/` | E7: a tarefa (`docs/controlador.md`); página em http://localhost:5001; teste: `python controlador/testar_controlador.py` |
| `postman/` | coleção da E5 (passos 5.1–5.6), gerada por `provisionar.py --postman` |
| `modelo-de-dados/` | as 11 entidades de exemplo e o teste do modelo (E4); roda no caminho `/teste_modelo` |

Os dados ficam nos volumes `estufa_mongo-db`, `estufa_mosquitto-data`, `estufa_mysql-db` e `estufa_grafana-data`.
Só `docker compose down -v` os apaga. As quatro imagens do projeto são reconstruídas a cada `up` (`pull_policy: build`),
então mudança no código entra sem `--build`. Teste num clone limpo: `docs/reprodutibilidade.md` (E13).
