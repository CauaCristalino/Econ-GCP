# Arquitetura: Econ-GCP

Como o código funciona hoje. A visão geral está no [README](../README.md), e os comandos, em
[`OPERACAO.md`](OPERACAO.md); este documento cobre o que fica por trás deles, e a estrutura de
pastas fica no fim (seção 8).

## 1. Fluxo

```text
API SGS (BCB)
    │  HTTPS, JSON, janelas de até 3650 dias
    ▼
extract.py ── retry, validação do corpo, deduplicação por data
    │
    ▼
main.py
    ├── 1º load_gcs.py ────► gs://<bucket>/bcb/serie=<c>/ingestion_date=<d>/dados.json  (com bucket)
    │
    ├── 2º local_store.py ─► data/raw/bcb/serie=<c>/ingestion_date=<d>/dados.json      (sempre)
    │
    └── 3º load_bq.py ─────► bronze.bcb_series_raw, partição do dia               (com bucket)
                                  │
                                  ▼
                        silver → gold (dbt, GitHub Actions)
                                  │
                                  ▼
                        Data Studio (antigo Looker Studio)
```

Todo dia às 9h de Brasília, o Cloud Scheduler dispara a imagem Docker (`ingestion/Dockerfile`)
num Cloud Run Job; às 9h30, o `dbt-diario.yml` recalcula a silver e a gold. A ingestão também roda
pela linha de comando, direto no Python ou na imagem.

### Imagem Docker (`ingestion/Dockerfile`)

- Base `python:3.12-slim`, com só `requirements.txt` e `src/` (o `.dockerignore` barra o resto,
  inclusive testes e `data/`). As dependências são instaladas antes de copiar o código, para um
  build que só muda o código reaproveitar a camada do `pip install`.
- Roda como o usuário `ingestao` (uid 10001), sem root.
- `TZ=America/Sao_Paulo`: o Cloud Run roda em UTC, e sem isso o `date.today()` passaria para o
  dia seguinte a partir das 21h de Brasília.
- `ENTRYPOINT python -m src.main` com `CMD --saida /tmp/data/raw`: o bruto local vai para uma
  pasta que o usuário sem root pode escrever. Argumentos no `docker run` substituem o `CMD`.
- O bucket vem da variável `BUCKET_RAW`; as credenciais, das Application Default Credentials (no
  Cloud Run, a conta de serviço do job).
- O workflow `docker.yml` constrói a imagem, roda `--help` e confere o usuário e o fuso.

### Artifact Registry

- Repositório Docker `pipeline` em `us-central1`, a mesma região do Cloud Run: baixar a imagem
  na mesma região não é cobrado.
- Imagem `us-central1-docker.pkg.dev/br-econ-pipeline/pipeline/ingestao`, com a tag do commit
  (`git rev-parse --short HEAD`) e `latest`.
- Criado com `--disable-vulnerability-scanning`: a varredura automática custa US$ 0,26 por imagem
  nova e fica ligada por padrão nos repositórios novos quando a Container Scanning API está ativa.
- Política de limpeza (`infra/artifact_registry.tf`): mantém as 2 versões mais
  recentes e apaga as outras com mais de 1 dia. A regra de manter vence a de apagar. Com cerca
  de 63 MB comprimidos por versão, o repositório fica bem abaixo dos 0,5 GB gratuitos.
- O build do envio usa `--platform linux/amd64` (arquitetura do Cloud Run) e `--provenance=false`
  (sem o manifesto de atestado que o Docker Desktop cria por padrão).

### Cloud Run Job

- Job `ingestao` em `us-central1`, com a imagem da tag do commit mais recente que mexeu na
  ingestão. O Cloud Run guarda o digest que a tag indicava no último `jobs update`; publicar a
  imagem sozinho não muda o que o job roda. Por isso o deploy atualiza o job a cada envio: a
  limpeza guarda só as 2 versões mais recentes e acabaria apagando a que o job usa.
- 1 tarefa, 1 vCPU e 512 MiB. A ingestão usa pouca memória, e o bruto em `/tmp` (que no Cloud Run
  é memória) tem poucos MB. Cada execução é cobrada por no mínimo 1 minuto; uma por dia usa menos
  de 1% do nível gratuito do Cloud Run.
- `--max-retries=1`: uma execução que sai com código 1 roda mais uma vez. Pode repetir sem risco,
  porque a ingestão é idempotente no dia (mesmos objetos, mesma partição).
- `--task-timeout=15m`: a carga incremental leva segundos e a histórica, menos de 1 minuto.
- Só a variável `BUCKET_RAW`. O projeto vem do servidor de metadados do Cloud Run, sem
  `GOOGLE_CLOUD_PROJECT`.
- Os logs JSON da saída padrão vão para o Cloud Logging, que lê `severity` e `message`.

### Conta de serviço `ingestao-run`

Privilégio mínimo: cada permissão vale só onde a ingestão precisa.

| Papel | Onde | Para quê |
| --- | --- | --- |
| `roles/storage.objectUser` | bucket `br-econ-pipeline-raw` | gravar e sobrescrever o bruto; a carga do BigQuery lê os arquivos com a mesma conta |
| `roles/bigquery.jobUser` | projeto `br-econ-pipeline` | rodar a consulta da última data e o job de carga |
| `roles/bigquery.dataEditor` | dataset `bronze` | criar a tabela, ler a última data e substituir a partição do dia |

O papel do dataset é dado por SQL (`GRANT ... ON SCHEMA`), porque o `bq add-iam-policy-binding`
só trata tabelas. A conta não tem acesso a `silver` nem `gold`: o dbt roda com outra credencial.

### Cloud Scheduler `ingestao-diaria`

- Todo dia às 9h no fuso `America/Sao_Paulo`: o BCB costuma publicar a Selic e o dólar do dia útil anterior
  antes disso. O fuso do agendador é o mesmo da imagem, então a `ingestion_date` é o dia do disparo.
- Alvo HTTP `POST https://run.googleapis.com/v2/projects/br-econ-pipeline/locations/us-central1/jobs/ingestao:run`,
  a API do Cloud Run que inicia uma execução do job.
- Autenticação por token OAuth da conta `agendador-ingestao`, que só tem `roles/run.invoker` no
  job `ingestao` (permissão `run.jobs.run`). Separada da `ingestao-run`: quem dispara o job não
  tem acesso aos dados, e quem acessa os dados não dispara nada.
- Sem novas tentativas no agendador: a nova tentativa fica no próprio job (`--max-retries=1`).
- 1 dos 3 agendamentos gratuitos por conta de faturamento.

## 2. Stack

| Uso | Tecnologia |
| --- | --- |
| Linguagem | Python 3.12 |
| HTTP | `requests` |
| Cloud Storage | `google-cloud-storage` |
| BigQuery | `google-cloud-bigquery` |
| Testes | `pytest`, `responses`, `unittest.mock` |
| Qualidade | `ruff` (lint e formatação), `mypy --strict` |
| CI | GitHub Actions |
| Transformação | dbt Core com `dbt-bigquery` (projeto em `transform/`: fonte bronze, staging e os dois marts) |
| Container | Docker (`python:3.12-slim`) |
| Infraestrutura | Terraform 1.17 com o provider `hashicorp/google` 8.12 (`infra/`) |
| Dashboard | Data Studio (antigo Looker Studio), ligado à gold |

As versões estão em `ingestion/requirements*.txt` e `transform/requirements.txt`; a configuração
das ferramentas, no `pyproject.toml`.

### Perfil do dbt (`transform/profiles.yml`)

- `method: oauth`: o dbt usa as Application Default Credentials, como a ingestão. Não há chave
  JSON, por isso o perfil fica versionado.
- `project: br-econ-pipeline` e `location: us-central1`: os datasets criados pelo dbt ficam na
  região da bronze, porque o BigQuery não junta tabelas de regiões diferentes numa consulta.
- `dataset: silver`: dataset padrão dos modelos.
- `maximum_bytes_billed: 1000000000`: uma consulta que leria mais de 1 GB é recusada em vez de
  cobrada.
- O dbt-core fica fixado em `transform/requirements.txt` porque o dbt-bigquery aceita versões
  beta do dbt-core.

## 3. Modelo de dados

### Séries (`config.py`)

```python
@dataclass(frozen=True)
class Serie:
    codigo: int  # código no SGS
    nome: str  # ex.: "selic_meta"
    periodicidade: str  # "diaria" ou "mensal" (não é usada pelo código hoje)
```

| codigo | nome | periodicidade |
| --- | --- | --- |
| 432 | `selic_meta` | diaria |
| 433 | `ipca_mensal` | mensal |
| 1 | `dolar_comercial_venda` | diaria |
| 189 | `igpm_mensal` | mensal |

### Registro bruto (`extract.py`)

```python
class Registro(TypedDict):
    data: str  # "dd/MM/aaaa", como a API devolve
    valor: str  # texto, como a API devolve
```

### Arquivos gravados

| Destino | Formato | Exemplo |
| --- | --- | --- |
| Local | Lista JSON | `[{"data": "01/05/2024", "valor": "0.46"}]` |
| GCS | NDJSON (`application/x-ndjson`) | `{"codigo_serie": 433, "data": "01/05/2024", "valor": "0.46"}` |

Os dois usam o caminho `bcb/serie=<codigo>/ingestion_date=AAAA-MM-DD/dados.json`.
`ingestion_date` é a data da execução (`date.today()`), não a data do dado.
Séries sem registros novos não geram arquivo local.

### BigQuery: `bronze.bcb_series_raw`

| Coluna | Tipo | Origem |
| --- | --- | --- |
| `codigo_serie` | INT64 | linha do NDJSON |
| `data` | STRING | linha do NDJSON (`dd/MM/aaaa`) |
| `valor` | STRING | linha do NDJSON |
| `_PARTITIONDATE` | DATE (pseudocoluna) | partição escolhida na carga (= `ingestion_date`) |

Particionada por dia de ingestão. Uma mesma data pode aparecer em várias partições (a carga
histórica e as incrementais se sobrepõem); a deduplicação por série e data fica no staging do dbt.
As camadas silver e gold entram na Fase 3 (ver [PLAN](PLAN.md)).

No dbt, a tabela é a fonte `bronze.bcb_series_raw` (`transform/models/staging/sources.yml`):

- **Frescor** pela pseudocoluna `_PARTITIONTIME` (meia-noite UTC do dia da carga): aviso com mais
  de 48 horas, erro com mais de 96. Com uma execução diária, um dia sem carga já gera aviso.
  Consultar só a pseudocoluna não lê bytes da tabela.
- **Testes de coluna:** `not_null` em `codigo_serie`, `data` e `valor`, e `accepted_values` em
  `codigo_serie` com os 4 códigos do `config.py`. Uma série nova precisa entrar nos dois lugares.

### Silver: `silver.stg_bcb_series` (view)

| Coluna | Tipo | Origem |
| --- | --- | --- |
| `codigo_serie` | INT64 | bronze |
| `data` | DATE | `SAFE.PARSE_DATE('%d/%m/%Y', data)` |
| `valor` | NUMERIC | `SAFE_CAST(valor AS NUMERIC)` |
| `data_ingestao` | DATE | `_PARTITIONDATE` da partição de onde veio o registro |

- **Deduplicação:** `QUALIFY ROW_NUMBER()` por série e data, ficando a partição mais recente.
  Se o BCB revisar um valor, a última ingestão vale.
- **Conversão segura:** um texto fora do formato vira NULL em vez de quebrar a consulta, e os
  testes `not_null` acusam o problema.
- **Unicidade de série + data:** teste próprio em `transform/tests/`, para não depender do pacote
  `dbt_utils`.
- **View:** a bronze é pequena, então ler a bronze a cada consulta custa pouco e o
  dado fica sempre atual, sem tabela para manter.

### Gold: `gold.mart_indicadores_mensais` (tabela)

Uma linha por mês, do primeiro ao último mês com dado (meses sem dado entram com NULL, para a
janela de 12 meses não pular buracos).

| Coluna | Cálculo |
| --- | --- |
| `mes` | primeiro dia do mês |
| `selic_meta_aa` | Selic meta (432) no último dia com dado do mês, % a.a. |
| `ipca_mes`, `igpm_mes` | variação do mês (433 e 189), % |
| `ipca_12m`, `igpm_12m` | `(produto de (1 + mês/100) nos 12 meses - 1) * 100`; NULL se faltar um mês |
| `juro_real_aa` | `((1 + selic/100) / (1 + ipca_12m/100) - 1) * 100` (Fisher, ex-post) |
| `dolar_medio` | média do dólar de venda (1) nos dias com cotação do mês, R$ |
| `dolar_fim_mes` | dólar de venda no último dia com cotação do mês, R$ |

- **Dataset próprio:** o mart usa `+schema: gold`, e a macro `generate_schema_name` usa esse
  nome sem o prefixo do target (o padrão do dbt criaria `silver_gold`).
- **Tabela, não view:** o dashboard lê a gold muitas vezes; a tabela é recalculada a cada
  `dbt build` e as leituras ficam baratas.
- **Descrições no BigQuery:** `+persist_docs` grava as descrições dos YAML nas tabelas, views e
  colunas, para o console e o Data Studio mostrarem o significado de cada campo. A página
  inicial do `dbt docs` vem de `transform/models/overview.md`.
- **Testes unitários** (`unit_tests` no YAML do mart): com IPCA de 1% em todos os meses de 2024 e
  Selic de 10,5%, conferem o acumulado de 12 meses, o juro real e o dólar de dezembro; sem o IPCA
  de junho, conferem que o acumulado fica NULL.

### Gold: `gold.mart_indicadores_atuais` (tabela)

Uma linha só, com o valor mais recente de cada indicador do mart mensal e o mês a que ele se
refere (`selic_meta_aa` e `selic_referencia`, `ipca_12m` e `ipca_referencia`, `igpm_12m` e
`igpm_referencia`, `juro_real_aa` e `juro_real_referencia`, `dolar_fim_mes` e `dolar_referencia`).

- **Por que existe:** os cartões do dashboard mostram o número de hoje, mas cada indicador tem um
  mês diferente: a Selic e o dólar já têm o mês corrente, enquanto o IPCA e o IGP-M só saem no mês
  seguinte (e o juro real depende do IPCA). O Data Studio não tem a agregação "último valor não
  nulo", então a conta fica no dbt, com `array_agg(... ignore nulls order by mes desc limit 1)`.
- **Sempre uma linha:** a agregação não tem `GROUP BY`. Os testes `not_null` nos valores acusam um
  cartão que ficaria vazio.
- **Teste unitário:** com dezembro trazendo só a Selic e o dólar, os cartões mostram esses dois de
  dezembro e os outros de novembro.

### Dashboard (Data Studio)

Relatório de uma página, montado na tela pela conta do dono do projeto (o Data Studio não tem
API pública para criar relatórios); o passo a passo está em [`DASHBOARD.md`](DASHBOARD.md). Ele lê
as duas tabelas da gold pelo conector do BigQuery, com as credenciais do dono, e guarda o resultado
em cache por até 1 hora. O Data Studio é gratuito, e as consultas entram no 1 TB mensal grátis do
BigQuery.

## 4. Integrações

### API SGS do Banco Central

- `GET https://api.bcb.gov.br/dados/serie/bcdata.sgs.{codigo}/dados`, pública e sem chave.
- Parâmetros: `formato=json`, `dataInicial` e `dataFinal` em `dd/MM/aaaa`.
- Timeout de 90s: uma janela de 10 anos de dados diários pode levar mais de 30s.

| Resposta | Comportamento |
| --- | --- |
| 200 | valida o corpo (lista de objetos com `data` e `valor`) e devolve os registros |
| 404 | registra o aviso "sem dados no período" e devolve lista vazia |
| 429, 5xx, timeout, erro de conexão | nova tentativa após 2s, 4s e 8s (até 4 tentativas) |
| outro status | `ExtractError` na hora |

Nas séries mensais, a API devolve o mês em que cai a data inicial da janela, então o mesmo mês
vinha nas duas pontas de uma emenda. `_filtrar_e_deduplicar` mantém um registro por data (o
último), só dentro do período pedido.

### Google Cloud Storage

- `salvar_bruto_gcs` recebe o `storage.Client` por parâmetro e usa `upload_from_string`, que
  já repete falhas passageiras de rede.
- Autenticação por Application Default Credentials.
- O bucket vem da opção `--bucket` ou da variável de ambiente `BUCKET_RAW`. Sem nenhum dos dois,
  o `main()` nem cria o cliente, e a ingestão grava só no disco local.
- O `main()` monta um `DestinoGcs` (cliente e bucket juntos) e o repassa ao `executar`.
- O upload vem antes da gravação local: um upload que falha não deixa arquivo local para trás.
- Uma falha de gravação (`GoogleAPIError` ou `OSError`) conta como falha só daquela série.

### BigQuery

- `carregar_bronze` recebe um `DestinoBq` (cliente e tabela) e cria a tabela na primeira vez
  (`create_table(..., exists_ok=True)`).
- Um único job de carga por execução, depois de todos os uploads, com a URI curinga
  `gs://<bucket>/bcb/serie=*/ingestion_date=<d>/dados.json` e WRITE_TRUNCATE na partição
  `bcb_series_raw$AAAAMMDD`. A partição fica igual ao que o lake tem naquele dia.
- Sem nenhum upload na execução, não há carga (o curinga não acharia arquivo).
- Uma falha na carga conta 1 falha. O bruto continua no lake e no disco; rodar de novo no
  mesmo dia refaz o upload e a carga.
- Antes de extrair, `ultimas_datas_carregadas` consulta a maior `data` de cada série na bronze,
  só nas partições anteriores a hoje (parâmetro `@antes_de`). Tabela inexistente vale como
  "nada carregado"; série ausente faz a carga histórica. Se a consulta falhar, a execução para
  com 1 falha, sem chamar a API.
- Como a última data vem da bronze, uma série cujo upload ou carga falhou não avança, e a
  execução seguinte pede o período de novo. Sem bucket, a última data vem do disco local.
- O projeto do job vem das credenciais (`gcloud config set project`); a região vem do dataset.
- Jobs de carga a partir do GCS não são cobrados.
- O projeto `br-econ-pipeline` foi criado no console; o bucket `br-econ-pipeline-raw` e os
  datasets, todos em `us-central1`, estão no Terraform (`infra/`).

### GitHub Actions

| Workflow | Job | Gatilho | Papel |
| --- | --- | --- | --- |
| `ci.yml` | `qualidade` | todo PR e push no `main` | obrigatório |
| `commits.yml` | `conventional-commits` | todo PR | obrigatório |
| `dbt.yml` | `dbt-parse` | todo PR e push no `main` | obrigatório |
| `dbt.yml` | `dbt-build` | todo PR, depois do `dbt-parse` | não obrigatório |
| `docker.yml` | `imagem` | PR e push no `main` que mexem em `ingestion/` | não obrigatório |
| `terraform.yml` | `terraform-validate`, `terraform-plan`, `terraform-apply` | PR (validate e plan) e push no `main` (validate e apply) que mexem em `infra/` | não obrigatório |
| `dbt-diario.yml` | `dbt-build` | todo dia às 12h30 UTC e à mão | não é check de PR |
| `deploy.yml` | `imagem` | push no `main` que mexe na ingestão, e à mão | não é check de PR |
| `gemini-review.yml` | `review` | PR aberto ou pronto para revisão; comentário `@gemini-cli /review` de quem tem acesso de escrita | consultivo |

O `dbt-parse` roda `dbt --warn-error parse`, que confere os YAML, o Jinja e as referências entre
modelos sem conexão com o BigQuery (o `dbt compile` precisa de credenciais). Ele não pega erro de
SQL do BigQuery, coluna inexistente nem teste que falha nos dados: isso só aparece no `dbt build`.

Por isso, em PR, o job `dbt-build` do mesmo workflow roda `dbt build --target ci` no BigQuery, com
a conta `dbt-ci` pela Workload Identity Federation (só aceita tokens de PR). O target `ci` grava em
`ci_silver`, e a macro `generate_schema_name` prefixa os schemas próprios com `ci_` (`ci_gold`). A
conta só lê a bronze e só escreve nesses dois datasets, que ficam em `infra/dbt_ci.tf` com
expiração de 2 dias nas tabelas. Os PRs rodam um de cada vez (`concurrency`), porque escrevem nos
mesmos datasets.

O `dbt-diario` é o dbt de produção: ele escreve na `silver` e na `gold` de verdade, por isso só
roda no `main`, nunca em PR.

- **Por que no GitHub Actions:** a imagem do Cloud Run com o dbt-bigquery fica com 299 MB
  comprimida (o pacote traz o pyarrow, o pandas e bibliotecas do Vertex AI), e duas versões
  passariam dos 0,5 GB grátis do Artifact Registry. No GitHub, o repositório público não paga
  minutos e nada fica guardado no GCP.
- **Horário:** 9h30 de Brasília, meia hora depois do agendamento da ingestão. O dbt não sabe se a
  ingestão do dia terminou; se ela falhar, o `dbt source freshness` avisa com mais de 48 horas sem
  carga e falha com mais de 96.
- **Workload Identity Federation:** pool `github` e provedor OIDC `github-actions`, que só aceita
  tokens com o `repository_id` deste repositório. O atributo `attribute.origem` vale `pr` num pull
  request, `main` quando o `ref` é `refs/heads/main` (push, agendamento e execução à mão) e `outro`
  no resto. Cada conta de serviço só aceita uma origem (`roles/iam.workloadIdentityUser` para o
  `principalSet://.../attribute.origem/<origem>`): `dbt-github` e `terraform-apply` aceitam `main`,
  e `terraform-plan` aceita `pr`. Assim um PR roda o `plan`, mas não o dbt de produção nem o
  `apply`. O `sub` do token não é usado: em repositórios criados depois de julho de 2026 (como
  este), o GitHub inclui nele os ids do dono e do repositório, e a comparação com o formato antigo
  (`repo:dono/repo:ref:...`) recusou o token. Os eventos com `ref` do `main` disparados por
  comentário (`issue_comment`) também contam como `main`, mas rodam o workflow do `main`, já
  revisado. O provedor e a conta ficam no workflow em texto, porque não são segredos.
- **Conta `dbt-github`:** `roles/bigquery.jobUser` no projeto, `dataViewer` na `bronze`,
  `dataEditor` na `silver` e na `gold` e `roles/run.viewer` só no job `ingestao` (para o aviso de
  falha). Ela não toca no bucket e não dispara o job.
- **Aviso de falha:** antes do dbt, `src/conferencia.py` lê as execuções do job (`gcloud run jobs
  executions list --format=json`) e olha a mais recente criada hoje no fuso de Brasília. Sai com 1
  se não houver nenhuma (a ingestão nem rodou), se a condição `Completed` for `False` (falhou) ou
  ainda não for `True` (não terminou). Vale a mais recente para uma nova execução à mão com sucesso
  apagar o aviso. O workflow para nesse passo, e o e-mail de falha do GitHub é o alerta. O alerta do
  Cloud Monitoring avisaria antes, mas é cobrado a partir de setembro de 2027.
- O GitHub desliga workflows agendados de repositórios públicos depois de 60 dias sem atividade no
  repositório; aí é preciso religar o workflow na aba Actions.

A revisão do Gemini usa uma única chamada à API por PR, para caber na cota gratuita, que é
contada por requisição. A chave fica no secret `GEMINI_API_KEY` e o modelo, na variável
`GEMINI_MODEL`.

## 5. Padrões do código

- **pt-BR** em nomes, docstrings, comentários e logs.
- **Tipagem completa**, aprovada no `mypy --strict` (`TypedDict`, `dataclass(frozen=True)`, `X | None`).
- **Dependências injetadas:** a sessão HTTP, o cliente do GCS, o `sleep`, a data de hoje e a
  pasta raiz chegam por parâmetro, para os testes não tocarem na rede, no disco real nem na nuvem.
- **Constantes em `config.py`**, lidas como `config.X`.
- **Funções pequenas e puras** onde possível; E/S nas bordas; funções internas com `_`.
- **Exceção de domínio** (`ExtractError`) para erros esperados na extração. O `executar` captura
  ela e as falhas de gravação, para cada série falhar sozinha.
- **Logs em JSON** com `severity` e `message` (formato do Cloud Logging) e contexto em `extra=`.
- **Docstrings explicam o porquê** da regra.
- **Testes:** `test_<funcao>_<comportamento>`, funções soltas, HTTP com `responses`, GCS com
  `MagicMock`, disco com `tmp_path`, retry com um `SleepFalso` e entradas com `parametrize`.

## 6. Infraestrutura (`infra/`)

Todos os recursos do GCP, menos o projeto e o faturamento, estão no Terraform. Um arquivo por
serviço; as permissões que valem num recurso só ficam junto desse recurso.

- **Estado no bucket `br-econ-pipeline-tfstate`** (backend `gcs`, prefixo `infra`): o repositório
  é público e o estado pode guardar dados sensíveis. O backend trava o estado durante o `apply`.
  O bucket tem versões (ficam as 10 mais recentes), para voltar atrás se um `apply` estragar o
  arquivo. Ele é o único recurso criado à mão antes do primeiro `terraform init`, porque o
  Terraform precisa dele para começar; depois é importado como os outros.
- **Recursos importados, não recriados:** tudo foi criado pelo `gcloud` nas Fases 2 a 4. Os blocos
  `import` de `importacao.tf` fazem o Terraform adotar cada recurso pelo id. As permissões
  (`*_iam_member`) não são importadas: elas só acrescentam um membro a um papel, e acrescentar
  um membro que já existe não muda nada.
- **Dados protegidos:** os buckets e os datasets têm `prevent_destroy` (o `plan` falha se for
  apagar) e `deletion_policy = "PREVENT"` (o `apply` falha). O job do Cloud Run tem
  `deletion_protection`. Para apagar um deles de propósito, é preciso tirar a proteção num PR antes.
- **Permissões aditivas (`*_iam_member`):** cada recurso acrescenta um membro a um papel, sem
  apagar os membros que o Terraform não conhece (como os papéis padrão do projeto). As versões
  autoritativas (`*_iam_policy`, `*_iam_binding`) removeriam o que não estivesse no código.
- **A imagem do job fica fora do Terraform** (`ignore_changes`): quem troca a imagem é o deploy,
  a cada versão nova. O Terraform cuida do resto do job (conta, CPU, memória, variáveis).
- **APIs com `disable_on_destroy = false`:** tirar uma API do código só para de gerenciá-la, sem
  desligar uma API em uso.
- **Plan e apply no GitHub Actions (`terraform.yml`):** em PR, `terraform plan -lock=false` com a
  conta `terraform-plan` (`roles/viewer` e `roles/iam.securityReviewer` no projeto, leitura do
  bucket do estado). O plan executa o código do PR, então a conta não escreve nada; o
  `-lock=false` existe porque travar o estado é uma escrita. O plano vai para o resumo da execução,
  com um aviso para cada recurso apagado ou recriado. No `main`, `plan -out` e `apply` desse mesmo
  plano com a conta `terraform-apply`, que tem um papel de administrador por serviço de `infra/`
  (Artifact Registry, BigQuery, Cloud Scheduler, contas de serviço, Workload Identity, IAM do
  projeto, Cloud Run, Service Usage e Cloud Storage) em vez do `owner`. Ela pode dar permissões,
  então vale tanto quanto o projeto: por isso só aceita o `main`, que passou pela revisão.
- **Deploy da imagem (`deploy.yml`):** a cada push no `main` que mexe em `ingestion/src/`, no
  `Dockerfile`, no `.dockerignore` ou no `requirements.txt` (os testes não entram na imagem),
  constrói a imagem, roda `--help`, envia com a tag do commit e a `latest` e roda
  `gcloud run jobs update ingestao --image=<tag do commit>`. A conta `deploy-github` tem
  `roles/artifactregistry.writer` só no repositório `pipeline`, `roles/run.developer` só no job
  `ingestao` e `roles/iam.serviceAccountUser` só na conta `ingestao-run` (atualizar um job exige
  poder agir como a conta dele). Só aceita tokens do `main`.
- **Versões fixas:** Terraform `>= 1.9` e provider `~> 8.12`, com os hashes do provider no
  `.terraform.lock.hcl` para Linux, Windows e macOS. O CI (`terraform.yml`) usa o Terraform 1.17.3.

## 7. Decisões da ingestão

### Fase 1: ingestão

- **Carga incremental:** cada execução pede só do dia seguinte ao último dado já carregado até hoje.
  A primeira execução faz a carga histórica desde 2000, em janelas de até 3650 dias,
  porque a API limita o período das séries diárias.
- **Idempotência:** a "última data carregada" ignora a partição do próprio dia. Rodar duas vezes
  no mesmo dia refaz o mesmo pedido e sobrescreve o mesmo arquivo, sem duplicar nada.
- **Retry com backoff exponencial:** só para falhas passageiras (429, 5xx, timeout, conexão).
  Erros como 400 falham na hora, porque repetir não resolve.
- **Bruto sem transformação:** datas e valores ficam como texto, do jeito que a API devolve.
  A tipagem acontece no dbt, e o original sempre pode ser reprocessado.
- **Falha isolada:** se uma série falha, as outras são carregadas e o processo termina com código 1.

### Fase 2: data lake e bronze

- **NDJSON no lake:** o BigQuery não carrega uma lista JSON, então cada linha do arquivo no bucket
  é um objeto, com `codigo_serie` em cada linha.
- **A última data carregada vem da bronze:** com bucket, a ingestão consulta o maior `data` de
  cada série no BigQuery, sem a partição de hoje. Assim ela roda num container sem estado, e se
  um upload ou a carga de um dia falharem, a data não avança e a execução seguinte pede o período
  de novo: o buraco se corrige sozinho. Sem bucket, a última data continua vindo do disco local.
- **Primeiro o bucket, depois o disco local:** sem bucket, o disco é a fonte da última data, e
  um upload que falha não deixa arquivo local para trás.
- **Mesmo layout particionado** do armazenamento local (`bcb/serie=<codigo>/ingestion_date=...`),
  e o objeto do dia é sobrescrito, o que mantém a carga idempotente.
- **Bronze particionada por dia de ingestão:** cada execução substitui só a partição do dia
  (WRITE_TRUNCATE em `bcb_series_raw$AAAAMMDD`) com todos os arquivos daquele dia no bucket.
  Rodar de novo no mesmo dia refaz a partição, sem duplicar linhas. A data fica na pseudocoluna
  `_PARTITIONDATE`, e `data` e `valor` continuam como texto até o dbt.
- **Região `us-central1`:** o nível gratuito do Cloud Storage só cobre armazenamento regional
  em algumas regiões dos EUA.

## 8. Estrutura de pastas

```text
.github/
├── scripts/gemini_review.py  # revisão de PR por IA (API do Gemini)
└── workflows/
    ├── ci.yml                # lint, formatação, tipos e testes em todo PR
    ├── commits.yml           # mensagens no padrão Conventional Commits
    ├── dbt.yml               # dbt parse em todo PR e dbt build nos datasets do CI
    ├── dbt-diario.yml        # dbt build diário na silver e na gold (9h30)
    ├── deploy.yml            # envia a imagem da ingestão e atualiza o job no merge
    ├── docker.yml            # constrói e abre a imagem da ingestão
    ├── terraform.yml         # validate e plan do Terraform nos PRs, apply no merge
    └── gemini-review.yml     # revisão automática por IA (consultiva)
docs/
├── img/dashboard.png        # print do dashboard usado no README
├── ARCHITECTURE.md           # como o código funciona e as decisões
├── OPERACAO.md               # comandos de instalação, execução e manutenção
├── DASHBOARD.md              # passo a passo do dashboard no Data Studio
└── PLAN.md                   # fases, próximos passos e débitos técnicos
ingestion/
├── src/
│   ├── config.py             # séries, URL da API, limites de retry e de janela
│   ├── extract.py            # chamadas à API SGS com retry e carga incremental
│   ├── local_store.py        # grava o JSON bruto no layout particionado
│   ├── load_gcs.py           # envia o bruto ao Cloud Storage em NDJSON
│   ├── load_bq.py            # carrega o lake na tabela bronze do BigQuery
│   ├── logging_config.py     # logs estruturados em JSON
│   ├── conferencia.py        # confere se a ingestão de hoje deu certo no Cloud Run
│   └── main.py               # ponto de entrada
├── tests/
├── Dockerfile                # imagem do Cloud Run Job (só requirements.txt e src/)
├── .dockerignore
├── requirements.txt
└── requirements-dev.txt
transform/                    # projeto dbt (silver e gold no BigQuery)
├── models/
│   ├── staging/              # silver: fonte bronze (sources.yml) e stg_bcb_series
│   └── marts/                # gold: mart_indicadores_mensais e mart_indicadores_atuais
├── macros/                   # generate_schema_name (dataset gold sem prefixo)
├── tests/                    # testes próprios (série + data única no staging)
├── dbt_project.yml
├── profiles.yml              # perfil do BigQuery (sem segredo; usa o login do gcloud)
└── requirements.txt          # dbt-core e dbt-bigquery
infra/                        # Terraform: todos os recursos do GCP
├── versions.tf               # versões, provider e estado no bucket br-econ-pipeline-tfstate
├── locals.tf                 # nomes fixos (projeto, região, repositório)
├── apis.tf                   # APIs ligadas
├── storage.tf                # buckets do lake e do estado
├── bigquery.tf               # datasets bronze, silver e gold
├── artifact_registry.tf      # repositório de imagens, com a política de limpeza
├── contas.tf                 # contas de serviço e permissões
├── cloud_run.tf              # job da ingestão
├── scheduler.tf              # agendamento diário
├── github.tf                 # Workload Identity Federation e contas do Terraform no CI
├── deploy.tf                 # conta do deploy da imagem
├── dbt_ci.tf                 # datasets e conta do dbt build nos PRs
├── importacao.tf             # recursos criados à mão antes do Terraform
└── .terraform.lock.hcl       # versão e hashes do provider
CLAUDE.md                     # guia de trabalho no repositório
pyproject.toml                # configuração do ruff, mypy e pytest
```
