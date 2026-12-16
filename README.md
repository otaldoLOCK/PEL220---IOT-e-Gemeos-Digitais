# Estufa inteligente para Creality Hi + CFS

Gabinete com controle de **temperatura** e **umidade** para a impressora 3D Creality Hi com o módulo CFS.
Também trata **falhas**: porta aberta, superaquecimento, falha de sensor ou de atuador e fumaça.
O nó (ESP32) e a física da câmara são **simulados** em contêiner. A plataforma (FIWARE: Orion, IoT Agent, Mosquitto,
Cygnus, MySQL, Grafana), o controlador da tarefa e o gêmeo digital rodam de verdade. TRL 4: integrado e validado em
laboratório, com o hardware simulado.

## Rodar

**Requisitos**
- Docker Desktop (ou Docker Engine) com o Compose v2 ou mais novo. Testado no Windows 11 com Docker 29.7 e Compose 5.4.
- ~6 GB livres para as imagens. A primeira subida baixa tudo; as seguintes levam ~30 s.
- Python 3.10+ só para os testes e experimentos (só a biblioteca padrão; as figuras pedem `matplotlib`).
- As portas da tabela abaixo livres no computador. Para mudar uma, edite o `.env`.

**Subir** (na pasta `plataforma/`):

```
cp .env.example .env              (PowerShell: Copy-Item .env.example .env)
docker compose up -d --wait
```

É só isso. O `.env.example` funciona como está. Para uso além de testes, troque as senhas no `.env`, que nunca vai
para o Git. O comando devolve o terminal quando tudo está pronto: a estufa e os 13 dispositivos são cadastrados
sozinhos na partida (decisão 0008), e o nó simulado começa a publicar.

**O que abrir**

| Endereço | O que é |
|---|---|
| http://localhost:3000 | **painel** (Grafana): as três perguntas, sem login; editar: `admin` / `GRAFANA_SENHA` |
| http://localhost:5001 | página da **tarefa** (controlador): escolher material e duração, iniciar e cancelar |
| http://localhost:8080 | a **estufa simulada**: estado do nó, abrir a porta, falhas, aceleração do relógio |
| http://localhost:5002/status | o **gêmeo digital**: espelho, previsão a 10 min, tempo até o alvo e erro do modelo |
| http://localhost:1026 | Orion (API NGSI v2); cabeçalhos `fiware-service: fei` e `fiware-servicepath: /pel220` |
| http://localhost:4041 | IoT Agent (API de provisionamento) |
| localhost:1883 | MQTT. Sem anônimo: no MQTTX use `observador` (só lê) com a senha `MQTT_SENHA_OBSERVADOR` do `.env` |
| localhost:3306 | MySQL do histórico (banco `fei`); usuário `root` / `MYSQL_SENHA` |

**Parar**

```
docker compose stop        para; os dados ficam
docker compose down        remove os contêineres; os dados ficam nos volumes estufa_*
docker compose down -v     APAGA os dados (Orion, histórico, painel): só para começar do zero
```

## Testes e experimentos

Com a plataforma no ar, a partir da pasta `plataforma/`. Cada teste diz no fim quantas verificações passaram e
devolve a plataforma ao normal. Na partida limpa, todos passaram (`docs/reprodutibilidade.md`).

Rode **na ordem da tabela**. O teste do painel confere os números da *última tarefa* e o erro da previsão do
gêmeo: ele precisa vir logo depois do teste do controlador (que deixa uma tarefa impressa até o fim) e com a
plataforma no ar há pelo menos 10 min (o gêmeo só compara a previsão com a medida 10 min depois). Fora disso, 3 a 5
painéis aparecem vazios, e o teste os aponta.

| Comando | O que confere | Tempo |
|---|---|---|
| `python simulador/testar_simulador.py` | E6: o nó, a física e os intertravamentos | ~2 min |
| `python historico/testar_historico.py` | E8: o histórico no MySQL, inclusive queda e retomada | ~3 min |
| `python controlador/testar_controlador.py` | E7: a tarefa do começo ao fim, pela plataforma | ~4 min |
| `python grafana/testar_painel.py` | E9: o painel provisionado e cada consulta | < 1 min |
| `python gemeo/testar_gemeo.py` | E10: validação do gêmeo em dados não usados no ajuste | ~25 min |
| `python seguranca/testar_broker.py` | E12: o broker recusa anônimo e mensagens forjadas | ~1 min |
| `python seguranca/testar_falsificacao.py` | E12: mensagens falsas × intertravamento e KSD301 (sem plataforma) | ~1 s |

Os experimentos da E11 (`docs/experimentos.md`), a partir da raiz do repositório:

| Comando | Experimento | Tempo |
|---|---|---|
| `python experimentos/bancada.py` | X2 (controle × baselines) e X4 (porta aberta); não precisa da plataforma | ~20 s |
| `python experimentos/x1_latencia.py` | X1: porta aberta → aquecedor desligado, local × plataforma (`--n 40`) | ~12 min |
| `python experimentos/x3_robustez.py` | X3: Cygnus e Orion parados (para e religa os contêineres) | ~25 min |
| `python experimentos/figuras.py` e `tabelas.py` | refazem as figuras E11-1 a E11-4 e as tabelas a partir dos CSVs | segundos |

A bancada é determinística: refeita num clone limpo, ela gerou os mesmos CSVs, byte a byte.

## Documentos

Para conferir a entrega: [CHECKLIST-AULA9.md](CHECKLIST-AULA9.md) (cada exigência da Aula 9 e onde está) e
[docs/resumo-das-escolhas.md](docs/resumo-das-escolhas.md) (todas as escolhas, valores, tempos, escalas, métricas e testes num lugar só).

| Documento | Conteúdo |
|---|---|
| [docs/01-estrutura.md](docs/01-estrutura.md) | Dimensões, compartimentos, materiais e balanço térmico |
| [docs/02-lista-de-materiais.md](docs/02-lista-de-materiais.md) | BOM completa com a motivação de cada componente e o custo estimado |
| [docs/03-falhas-e-seguranca.md](docs/03-falhas-e-seguranca.md) | Matriz de falhas, defesa em camadas e máquina de estados |
| [docs/04-painel-perfis-e-tarefa.md](docs/04-painel-perfis-e-tarefa.md) | Perfis de material (PLA/PETG/ABS) e temporizador da tarefa (sem aquecer com a mesa vazia) |
| [docs/figuras/](docs/figuras/) | Todas as figuras em SVG e PNG, geradas dos diagramas dos `.md` |
| [ferramentas/figuras/](ferramentas/figuras/) | Gera as figuras: `python ferramentas/figuras/servidor.py` e abrir `http://127.0.0.1:8765/ferramentas/figuras/renderizar.html` |
| [docs/arquitetura.md](docs/arquitetura.md) | Arquitetura (ISO/IEC/IEEE 42010): pergunta, hipóteses, baselines, requisitos, vistas funcional/implantação/confiança |
| [docs/decisoes/](docs/decisoes/) | Registros de decisão 0001–0008, cada um com alternativas e custo |
| [docs/dispositivos.md](docs/dispositivos.md) | Sensores, atuadores, pinos, exatidão, mapeamento NGSI e real × simulado |
| [docs/modelo-de-dados.md](docs/modelo-de-dados.md) | Modelo de dados NGSI (E4): entidades, atributos com unidade e origem, quem escreve, comandos, consultas e subscrições |
| [docs/plataforma.md](docs/plataforma.md) | E5: a plataforma em Docker (contêineres, ordem de partida, provisionador, resultado da medida e do comando) |
| [docs/simulador.md](docs/simulador.md) | E6: o simulador da estufa (três camadas, intertravamentos testados, limites revistos) |
| [docs/reprodutibilidade.md](docs/reprodutibilidade.md) | E13: o teste num clone limpo, em volumes vazios, e o resultado de cada teste |
| [docs/modelo-ameacas.md](docs/modelo-ameacas.md) | E12: STRIDE por fluxo, a defesa (MQTT com senha e ACL) e os testes, inclusive mensagens falsas × proteções locais |
| [docs/experimentos.md](docs/experimentos.md) | E11: X1 a X4, com baselines, mediana/p95 e dados brutos em `experimentos/` |
| [docs/gemeo-digital.md](docs/gemeo-digital.md) | E10: o gêmeo digital (canvas, espelho e previsão, validação, Kritzinger, maturidade) |
| [docs/painel.md](docs/painel.md) | E9: o painel no Grafana (três perguntas do RF-07, provisionamento, consultas) |
| [docs/historico.md](docs/historico.md) | E8: o histórico no MySQL (Cygnus, subscrição, consultas com CAST, buracos) |
| [docs/controlador.md](docs/controlador.md) | E7: o controlador da tarefa (subscrição, máquina de estados, comandos pelo Orion, retomada) |
| [plataforma/modelo-de-dados/](plataforma/modelo-de-dados/) | Um JSON por tipo de entidade e o teste no Orion (`python plataforma/modelo-de-dados/testar_modelo.py`) |
| [docs/referencias.md](docs/referencias.md) | As 13 referências do artigo, com DOI e onde cada uma entra |
| [ferramentas/montar_copia_reprodutivel.py](ferramentas/montar_copia_reprodutivel.py) | Monta a cópia só com o necessário para reproduzir (`python ferramentas/montar_copia_reprodutivel.py` → `../Projeto-reprodutibilidade`) |
| [config/limites.json](config/limites.json) | Limites, perfis de material e regras da tarefa (fonte única para firmware e simulação) |
| [wireframe/index.html](wireframe/index.html) | Wireframe visual: vistas com pop-ups dos componentes, painel de controle interativo e estados (abrir no navegador) |

## Resumo do projeto

- **Externo:** 640 × 690 × 1050 mm (L × P × A), em perfil de alumínio 2020
- **Câmara de impressão** (600 × 650 × 620 interno): aquecedor PTC de 200 W, exaustão, circulação, damper, 2 sensores redundantes
- **Compartimento seco** (600 × 650 × 350 interno): CFS, sílica gel e sensor de UR, isolado termicamente da câmara
- **Controle:** ESP32 em caixa externa, com OLED, encoder, buzzer e botão de emergência
- **Painel:** perfis PLA (30 °C), PETG (38 °C) e ABS (50 °C), com o alvo ajustável durante a tarefa. Temporizador com confirmação de impressão e desligamento automático. Controle ativo da UR do CFS (ventilador A9 + sílica), com histórico de temperatura e umidade
- **Segurança:** firmware (alertas, crítico, emergência travada) + termostato KSD301 de 70 °C + fusível térmico no hardware

## Entrega

- A versão entregue é a tag `entrega-final` do repositório.
- Artigo: [artigo/artigo.pdf](artigo/artigo.pdf), com as fontes em [artigo/](artigo/).
- Slides: [apresentacao/](apresentacao/) (`.pptx` e PDF).
- Vídeo de demonstração (E15): [apresentacao/demonstracao.mp4](apresentacao/demonstracao.mp4), 79 s, gravado a 2× (roteiro em [apresentacao/roteiro-video.md](apresentacao/roteiro-video.md)).
