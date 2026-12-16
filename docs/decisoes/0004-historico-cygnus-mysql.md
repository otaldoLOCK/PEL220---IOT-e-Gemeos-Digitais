# 0004 — Histórico com Cygnus + MySQL em contêiner

- **Status:** aceita (09/12/2026). Revista duas vezes: na E5 o banco passou a PostgreSQL; **na E8 (10/12/2026)
  voltou a MySQL**, a pedido do autor. Implementada e testada na E8.
- **Requisitos:** RF-06, RF-07, RNF-06 (reprodutibilidade)
- **Preocupações:** P8

## Contexto

O Orion guarda só o presente. Os experimentos (M1–M8) e o painel precisam do passado: séries de temperatura e UR,
estados e comandos, com o instante de cada um.

A primeira versão desta decisão usava o MySQL 8.0 das aulas. Na E5 ela foi revista para PostgreSQL em contêiner,
porque o autor usa o PostgreSQL no dia a dia. Ao começar a E8, o autor decidiu voltar ao MySQL. Pesou que o MySQL é o
caminho exato das Aulas 7 e 8: as consultas, o painel do Grafana e o comportamento do Cygnus já foram vistos em aula.
O PostgreSQL ficou como alternativa registrada.

## Decisão

1. **MySQL 8.0 num contêiner** (`mysql-db`), no mesmo `docker-compose.yml`:
   - com volume nomeado (`estufa_mysql-db`), para o histórico sobreviver a reinícios;
   - publicado no computador na porta 3306, só em 127.0.0.1;
   - com a senha no `.env`, que fica fora do Git (`MYSQL_SENHA`; o `.env.example` traz um valor de exemplo);
   - com `--default-authentication-plugin=mysql_native_password`, porque o conector do Cygnus não fala o método
     padrão do MySQL 8.
2. Uma subscrição do Orion grava no MySQL via **Cygnus 3.11.0** (*sink* MySQL). Quem a cria é o provisionador
   (passo 5), uma vez só. Ela usa:
   - todas as entidades e condição vazia: cada atualização dispara, inclusive o `TimeInstant` que o IoT Agent renova a
     cada medida. Assim cada medida vira uma linha, mesmo quando o valor não muda;
   - `attrsFormat: normalized`, que leva a unidade (`unitCode`) e os carimbos para o banco;
   - **sem `throttling`**, porque ele vale para a subscrição inteira e derruba notificações de várias entidades
     (Aula 8);
   - 22 atributos: as medidas, os estados, o efeito dos comandos (`activeSetpoint`, `speed`), a tarefa e os carimbos
     `dateObserved` e `TimeInstant`. Os resultados de comando (`_status`, `_info`) ficam de fora.
3. O Grafana (E9) lê o MySQL com a fonte de dados nativa dele.

## Alternativas

| Alternativa | Por que foi descartada | Custo de adotá-la |
|---|---|---|
| A. QuantumLeap + CrateDB | API de séries temporais pronta e tipos numéricos, mas fora da pilha vista nas aulas; mais um banco para aprender | menos SQL de conversão; mais risco no prazo |
| B. Cygnus + PostgreSQL 15 em contêiner (versão da E5) | o autor preferiu o caminho das aulas; a configuração do *sink* PostgreSQL e o painel do Grafana teriam de ser refeitos sem referência | o banco do dia a dia do autor; mesma reprodutibilidade |
| C. Cygnus + banco instalado no PC | o projeto passaria a depender de algo fora do Docker: quem reproduz (a banca) teria de instalar o banco e criar usuário à mão. A reprodutibilidade pesa 20 pontos na rubrica | sem mais um contêiner |
| D. Gravar CSV direto no simulador | não registra o que a **plataforma** viu, e sim o que o simulador fez; perde-se a idade e a perda do dado | simples, mas não serve para X3 |
| **E. Cygnus + MySQL 8.0 em contêiner (escolhida)** | — | o Cygnus grava **tudo em texto**, uma linha por atributo (consultas com `CAST`); mais um contêiner |

## Consequências (medidas na E8)

- `docker compose up -d --wait` sobe também o banco e o Cygnus: nada a instalar além do Docker (RNF-06).
- **Uma tabela por entidade** no banco `fei` (o `fiware-service`), com o nome
  `<servicepath>_<entityId>_<entityType>`: `pel220_urn_ngsi-ld_ChamberSensor_001_ChamberSensor`. As colunas
  `recvTimeTs`, `recvTime`, `fiwareServicePath`, `entityId`, `entityType`, `attrName`, `attrType`, `attrValue` e
  `attrMd` são todas `text`. As consultas prontas estão em `plataforma/historico/consultas.sql`.
- **Volume:** cada notificação grava uma linha por atributo. Medido: cerca de **27 mil linhas por hora** numa janela
  de 5 min que incluiu a parada do Cygnus; em regime, perto de 30 mil por hora (~300 bytes por linha, ~9 MB/h). Um
  ensaio de 2 h fica em ~20 MB. Em uso contínuo seria
  preciso retenção ou agregação (limitação para o artigo).
- O tempo das séries é o `recvTime` do Cygnus. Para a latência (X1), usar os carimbos do nó (`dateObserved`) e da
  chegada (`TimeInstant`), que também ficam no banco: nó → IoT Agent deu mediana de 33 ms.
- **Buracos.** Com o Cygnus parado por 40 s, o histórico ficou com um buraco de 46–51 s: o Orion conta a falha
  (`failsCounter`) mas não reenvia o que perdeu. Reiniciar o MySQL também perde as notificações daquele intervalo; o
  Cygnus reconecta sozinho. Isso é medido em X3.
- Na primeira notificação de cada entidade o Cygnus cria a tabela. Notificações simultâneas da mesma entidade na
  partida podem chegar antes de a tabela existir: 3 linhas perdidas no primeiro minuto, registradas em `fei_error_log`.
