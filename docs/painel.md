# Painel no Grafana (E9)

> Etapa E9 do roteiro (marco da Aula 8). Arquivos: os serviços `mysql-usuarios` e `grafana` do
> `plataforma/docker-compose.yml` e a pasta `plataforma/grafana/`:
> - `provisioning/`: a fonte de dados e o provedor de painéis;
> - `paineis/estufa.json`: o painel, gerado;
> - `gerar_painel.py`: as consultas SQL e o layout, de onde o JSON sai;
> - `testar_painel.py`: o teste de aceitação.
>
> Requisito: RF-07. Dados: o histórico da E8 (`docs/historico.md`).

## 0. Para quem vai escrever o artigo

**Resumo em prosa.** O painel é a vista do usuário sobre o passado e o presente da estufa. Ele foi desenhado para
responder às três perguntas do RF-07, uma por faixa:

1. a câmara está no alvo agora?
2. quanto tempo levou para estabilizar, e a impressão ficou dentro da faixa?
3. a sílica da CFS está saturando?

Os dados vêm do MySQL que o Cygnus preenche (E8). Como lá tudo é texto, cada consulta converte o valor com `CAST`.
Nada no painel é configurado à mão. A fonte de dados, o painel e a página inicial são **provisionados** por arquivos:
depois de `docker compose up`, `http://localhost:3000` já abre o painel com dados chegando, sem login. Esse é o critério
de reprodutibilidade (RNF-06). O Grafana lê o banco com um usuário **só de leitura**, criado por um contêiner que roda
uma vez. As consultas ficam num script Python legível, que gera o JSON do painel. Um teste automático passou em 25 de
25 verificações: o provisionamento, o acesso anônimo só de leitura, a recusa de escrita pelo banco e cada consulta
de cada painel.

**Glossário.**

| Termo | Significado |
|---|---|
| provisionar | o Grafana lê arquivos na partida e cria sozinho a fonte de dados e o painel; nada é clicado |
| fonte de dados | a conexão do Grafana com um banco; aqui, o MySQL do histórico, com o usuário `grafana` |
| Stat | painel de um número só (o valor mais recente), com cor por faixa |
| Time series | gráfico de linhas no tempo |
| State timeline | faixas coloridas que mostram estados no tempo (modo, portas, intertravamento) |
| Bar gauge | barras horizontais; aqui, a idade do dado de cada entidade |
| idade do dado | quanto tempo faz que chegou a última linha de uma entidade; cresce se o nó, o Orion ou o Cygnus param |
| janela | o intervalo de tempo escolhido no canto do painel (padrão: última hora) |

## 1. Como o painel aparece pronto

**Figura E9-2.** A ordem em que os contêineres da E9 sobem e o que cada um lê. O `mysql-usuarios` roda uma vez e sai:
cria o usuário só de leitura. O Grafana então lê a pasta `provisioning/` e cria a fonte de dados e o painel. A senha
vem do `.env` e nunca entra no repositório.

```mermaid
flowchart LR
    env[".env<br/>senhas"]
    db[("mysql-db<br/>histórico da E8")]
    usu["mysql-usuarios<br/>roda uma vez:<br/>usuário grafana,<br/>só SELECT em fei.*"]
    subgraph GF["grafana :3000"]
        direction TB
        ds["fonte de dados<br/>datasources/mysql.yml"]
        pa["painel Estufa<br/>paineis/estufa.json"]
    end
    gen["gerar_painel.py<br/>SQL e layout"]
    nav["navegador<br/>sem login, só leitura"]
    env --> usu
    env --> GF
    db -- "saudável" --> usu -- "terminou" --> GF
    gen -- "gera" --> pa
    ds -- "SELECT ... CAST" --> db
    GF --> nav
```

| Item | Valor | Por quê |
|---|---|---|
| Imagem | `grafana/grafana:10.4.0` | a versão da Aula 8 |
| Acesso | anônimo com papel *Viewer*; admin com senha do `.env` para editar | a banca abre o link e vê; ninguém altera o painel sem senha |
| Página inicial | o painel da estufa | `localhost:3000` cai direto nele |
| Usuário do banco | `grafana`, só `SELECT` no banco `fei` | o painel nunca escreve no histórico (testado: DELETE e CREATE recusados) |
| Atualização | a cada 5 s; janela padrão de 1 h | o nó publica a cada 5 s |
| Edição | `allowUiUpdates: false`: muda-se o `gerar_painel.py` e roda-se de novo | o painel no repositório é sempre o que aparece |

## 2. As três perguntas

**Figura E9-1.** O painel com dados de um ensaio acelerado (simulador e controlador a 60×). No alto, o presente: a
câmara, o alvo, o desvio, o modo e a idade do dado de cada entidade. No meio, a temperatura contra o alvo, os
atuadores e os estados no tempo. Embaixo, os números da última tarefa e a umidade da CFS.

![Painel da estufa no Grafana](figuras/E9-1.png)

| Pergunta | Painéis | Como a consulta responde |
|---|---|---|
| 1. A câmara está no alvo agora? | Câmara, Alvo, Desvio, Modo, Intertravamento, Idade do dado; Temperatura × alvo; Aquecedor/exaustão/damper; Estados | a última linha de cada tabela; o desvio fica verde dentro de ± 2 °C (RNF-02); a idade mostra se o dado é recente |
| 2. Quanto tempo para estabilizar? A impressão ficou na faixa? | Aquecimento até alvo − 2 °C (RNF-01), até estável, imprimindo dentro de ± 2 °C (RNF-02), oscilação pico a pico (RNF-05) | as transições de `mode` da estufa (`LAG`), a partir do último IDLE → HEATING da janela; só a última tarefa entra |
| 3. A sílica da CFS está saturando? | Umidade da CFS e da câmara (linhas em 17, 20 e 35 %), UR da CFS agora, Sílica (F17) | fração do tempo com o A9 ligado nos últimos 30 min e a queda da UR da CFS no mesmo intervalo |
| 4. O gêmeo acompanha a estufa? (E10) | Medida × espelho × previsão; Tempo previsto até alvo − 2 °C; Erro do espelho (RMS); Erro médio da previsão a 10 min; Sala estimada; Idade da medida no gêmeo | a tabela da `EnclosureTwin`; a previsão é desenhada 10 min depois de feita, no instante para o qual foi feita (`docs/gemeo-digital.md`) |

**Um truque que simplificou as consultas.** O controlador grava todos os atributos da estufa num só `PATCH`, a cada
5 s. No histórico, as linhas dessa atualização têm o mesmo `recvTimeTs`. Agrupando por ele, a tabela "gira": uma
linha por instante, com o modo, a temperatura da câmara e o alvo lado a lado. A fração do tempo dentro da faixa vira
um `AVG(ABS(camara - alvo) <= 2)`.

**Como a sílica é julgada (F17):** se o A9 ficou ligado em pelo menos 95 % dos últimos 30 min e a UR da CFS não caiu
2 pontos, o painel mostra **SATURADA** em vermelho. Com menos de 30 min de dados, ele diz isso, em vez de arriscar um
veredito.

## 3. Decisões tomadas nesta etapa

- **Painel gerado por script.** Escrever o JSON do Grafana à mão é ilegível; editar na tela não fica no repositório.
  O `gerar_painel.py` guarda as consultas comentadas e gera o JSON; o Grafana relê a pasta a cada 10 s.
- **Usuário só de leitura, criado por um contêiner de uma vez.** O script de inicialização do MySQL (`initdb.d`) só roda
  num volume novo, e o volume da E8 já existia. Um contêiner `mysql:8.0` que roda `CREATE USER IF NOT EXISTS` e sai
  funciona nos dois casos e pode rodar de novo sem efeito.
- **Sem login para ver.** O acesso anônimo de leitura faz o link abrir direto, na demonstração e para a banca. A porta
  só aparece em 127.0.0.1.
- **Os números da faixa 2 são da última tarefa.** A primeira versão media a janela inteira e misturava duas
  impressões (86,7 % e 21 °C de oscilação, com um ABS e um PLA na mesma hora). Agora tudo começa no último IDLE →
  HEATING.
- **Tempo real no eixo.** O painel mostra o tempo do histórico, que é o real. Com o simulador acelerado, os minutos
  da faixa 2 precisam ser multiplicados pelo fator, e a resolução fica grosseira: uma linha a cada 5 s reais equivale
  a 5 min simulados a 60×. Os experimentos (E11) rodam a 1×.

## 4. Resultado do teste (10/12/2026)

`python plataforma/grafana/testar_painel.py`: **25/25 verificações**.

| Grupo | Resultado |
|---|---|
| Provisionado | Grafana 10.4.0 no ar; fonte "Historico da estufa" (MySQL, usuário `grafana`, banco `fei`, só leitura) conecta; painel na pasta Estufa, marcado como provisionado; é a página inicial |
| Acesso | abre sem login; sem login, criar painel dá HTTP 403 |
| Banco | `DELETE` e `CREATE` recusados pelo MySQL (Error 1142, *command denied*) |
| Consultas | as 16 consultas dos painéis rodam pela API do Grafana, sem erro e com valores; cada uma leva menos de 0,15 s com 6 h de histórico. Com a faixa 4 da E10, são 22 painéis: 31/31 verificações |
| Com dados de verdade | depois dos quatro cenários do teste da E7 (a 60×, com o Grafana no ar: 31/31), a faixa 2 mostrou a última tarefa (ABS com o controlador parado no meio): 100 % dentro de ± 2 °C e 2,37 °C de oscilação, acima dos 2 °C do RNF-05 por causa da queda enquanto o controlador estava fora |

## 5. Como usar

```
cd plataforma
docker compose up -d --wait            sobe tudo, inclusive mysql-usuarios e grafana
http://localhost:3000                  o painel (sem login)
python grafana/gerar_painel.py         depois de mudar uma consulta: gera o JSON de novo
python grafana/testar_painel.py        teste de aceitação (≈ 10 s; mais dados = mais painéis com valor)
```

Para editar pela tela, entre como `admin` (senha `GRAFANA_SENHA` do `.env`), exporte o JSON e traga a mudança para o
`gerar_painel.py`. O que for salvo só na tela some no próximo provisionamento.

## 6. A conferir depois

- E10: o gêmeo digital grava `predictedTemperature` na estufa; entra como mais uma linha no gráfico de temperatura.
- E11: as figuras do artigo saem deste painel, a 1×, com a janela de cada ensaio (X2: aquecimento do ABS; X4: porta
  aberta 30 s; X3: a idade do dado crescendo com o Cygnus parado).
- E12: o acesso anônimo é aceitável em 127.0.0.1; com `BIND=0.0.0.0`, desligar o anônimo (`GF_AUTH_ANONYMOUS_ENABLED`).
