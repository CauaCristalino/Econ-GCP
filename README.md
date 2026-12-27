# Econ-GCP

Pipeline batch diário de indicadores econômicos do Brasil (Selic, IPCA, dólar, IGP-M),
construído no Google Cloud usando só o nível gratuito permanente (Always Free).

Fonte: API SGS do Banco Central → data lake no Cloud Storage → BigQuery
(bronze/silver/gold com dbt) → dashboard no Looker Studio.

## Andamento

| Fase | Entrega | Status |
| --- | --- | --- |
| 0 | Projeto GCP, alerta de orçamento, APIs | feita |
| 1 | Ingestão local em Python (incremental, retry, testada) | feita |
| 2 | Data lake no GCS e camada bronze no BigQuery | feita |
| 3 | dbt: staging, marts, testes e docs | feita |
| 4 | Container, Cloud Run Job, Cloud Scheduler, dbt diário e alerta | feita |
| 5 | Terraform e GitHub Actions | pendente |
| 6 | Dashboard e README de portfólio | pendente |

O passo a passo detalhado está em [`docs/PLAN.md`](docs/PLAN.md).

## Documentação

| Arquivo | Conteúdo |
| --- | --- |
| [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) | fluxo, modelo de dados, integrações e padrões do código |
| [`docs/PLAN.md`](docs/PLAN.md) | fases concluídas, próximos passos e débitos técnicos |
| [`CLAUDE.md`](CLAUDE.md) | comandos, regras de trabalho e estilo de código |

## Estrutura

```text
.github/
├── scripts/gemini_review.py  # revisão de PR por IA (API do Gemini)
└── workflows/
    ├── ci.yml                # lint, formatação, tipos e testes em todo PR
    ├── commits.yml           # mensagens no padrão Conventional Commits
    ├── dbt.yml               # valida o projeto dbt (dbt parse, sem GCP)
    ├── dbt-diario.yml        # dbt build diário na silver e na gold (9h30)
    ├── docker.yml            # constrói e abre a imagem da ingestão
    └── gemini-review.yml     # revisão automática por IA (consultiva)
docs/                         # arquitetura e plano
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
│   └── marts/                # gold: mart_indicadores_mensais
├── macros/                   # generate_schema_name (dataset gold sem prefixo)
├── tests/                    # testes próprios (série + data única no staging)
├── dbt_project.yml
├── profiles.yml              # perfil do BigQuery (sem segredo; usa o login do gcloud)
└── requirements.txt          # dbt-core e dbt-bigquery
deploy/
└── limpeza-artifact-registry.json  # política de limpeza do repositório de imagens
CLAUDE.md                     # guia de trabalho no repositório
pyproject.toml                # configuração do ruff, mypy e pytest
```

A pasta `infra/` (Terraform) entra na Fase 5.

## Como rodar a ingestão

Requer Python 3.12.

Windows (PowerShell):

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r ingestion/requirements-dev.txt
```

Linux/macOS (bash):

```bash
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r ingestion/requirements-dev.txt
```

Lint, formatação, tipos e testes (a partir da raiz). São as mesmas etapas do CI; rode um
comando de cada vez, porque o PowerShell 5.1 não aceita `&&`:

```bash
ruff check .
ruff format --check .
mypy ingestion/src
pytest
```

Ingestão (a partir de `ingestion/`):

```bash
cd ingestion
python -m src.main
```

O dado bruto vai para `ingestion/data/raw/bcb/serie=<codigo>/ingestion_date=AAAA-MM-DD/dados.json`.
A pasta `data/` não é versionada. Para gravar em outra pasta, use `--saida <pasta>`.

Para enviar também ao data lake e carregar a camada bronze, informe o bucket com `--bucket` ou
com a variável de ambiente `BUCKET_RAW`. É preciso ter as credenciais do GCP na máquina
(`gcloud auth application-default login`) e o projeto padrão configurado
(`gcloud config set project br-econ-pipeline`), porque o job do BigQuery roda nesse projeto:

```bash
python -m src.main --bucket br-econ-pipeline-raw
```

O objeto vai para `gs://<bucket>/bcb/serie=<codigo>/ingestion_date=AAAA-MM-DD/dados.json`, em NDJSON.
Depois dos uploads, os arquivos do dia são carregados na tabela `bronze.bcb_series_raw`.
Sem bucket, a ingestão grava só no disco local e não precisa de credenciais.

## Como rodar a ingestão no Docker

É a mesma imagem que vai rodar no Cloud Run Job. Requer o Docker (no Windows, o Docker
Desktop). A partir da raiz:

```bash
docker build -t ingestao ingestion
docker run --rm ingestao
```

Sem bucket, o bruto vai para `/tmp/data/raw` dentro do container e some quando ele termina; serve
para conferir que a imagem roda. A imagem usa o fuso de Brasília (`TZ=America/Sao_Paulo`), para a
`ingestion_date` ser a data do Brasil mesmo num servidor em UTC.

Para gravar no bucket e na bronze de dentro do container, monte as credenciais do
`gcloud auth application-default login` e informe o projeto, porque o container não tem o `gcloud`
para descobri-lo. No PowerShell:

```powershell
docker run --rm `
  -v "$env:APPDATA\gcloud\application_default_credentials.json:/tmp/adc.json:ro" `
  -e GOOGLE_APPLICATION_CREDENTIALS=/tmp/adc.json `
  -e GOOGLE_CLOUD_PROJECT=br-econ-pipeline `
  -e BUCKET_RAW=br-econ-pipeline-raw `
  ingestao
```

## Como publicar a imagem no Artifact Registry

O Cloud Run Job baixa a imagem do Artifact Registry. Até a Fase 5 automatizar o deploy, o envio
é manual, a partir da raiz e com o `main` atualizado. Custo: o Artifact Registry dá 0,5 GB de
armazenamento grátis por conta de faturamento, e cada versão da imagem ocupa cerca de 63 MB
comprimida; baixar a imagem na mesma região (`us-central1`) é grátis.

Uma vez só, para preparar o repositório (no PowerShell; os comandos com `` ` `` no fim continuam na
linha de baixo):

```powershell
# Deve responder "Listed 0 items.": com a Container Scanning API ligada, cada imagem nova é
# varrida automaticamente e cobrada (US$ 0,26 por varredura).
gcloud services list --enabled --filter="name:containerscanning.googleapis.com"

gcloud services enable artifactregistry.googleapis.com

gcloud artifacts repositories create pipeline `
  --repository-format=docker `
  --location=us-central1 `
  --description="Imagens do pipeline" `
  --disable-vulnerability-scanning

gcloud artifacts repositories set-cleanup-policies pipeline `
  --location=us-central1 `
  --policy=deploy/limpeza-artifact-registry.json

gcloud auth configure-docker us-central1-docker.pkg.dev
```

A política de limpeza mantém as 2 versões mais recentes da imagem e apaga as outras com mais de
1 dia, para o repositório não passar do nível gratuito. Ela roda sozinha, cerca de uma vez por dia.

A cada versão nova, montar e enviar a imagem com a tag do commit e a `latest`:

```powershell
$tag = git rev-parse --short HEAD
$imagem = "us-central1-docker.pkg.dev/br-econ-pipeline/pipeline/ingestao"
docker build --platform linux/amd64 --provenance=false -t "${imagem}:$tag" -t "${imagem}:latest" ingestion
docker push --all-tags $imagem
gcloud artifacts docker images list us-central1-docker.pkg.dev/br-econ-pipeline/pipeline --include-tags
```

`--platform linux/amd64` é a arquitetura do Cloud Run, e `--provenance=false` evita que o Docker
Desktop envie um manifesto de atestado junto, que contaria como versão extra no repositório.

## Como rodar a ingestão no Cloud Run

O Cloud Run Job `ingestao` roda a imagem `latest` do Artifact Registry com uma conta de serviço
própria, `ingestao-run`, que só pode mexer no bucket do lake e no dataset `bronze`. Requer a imagem
já publicada (seção anterior).

**Uso do nível gratuito:** o Cloud Run dá 240.000 vCPU-segundos e 450.000 GiB-segundos por mês.
Cada execução é cobrada por no mínimo 1 minuto: com 1 vCPU e 512 MiB, são 60 vCPU-s e 30 GiB-s.
Uma execução por dia usa cerca de 1.800 vCPU-s (0,75% do limite) e 900 GiB-s (0,2%). Criar a
conta de serviço, dar permissões e consultar a bronze não têm custo neste volume.

Uma vez só, para criar a conta de serviço e dar as permissões (no PowerShell):

```powershell
gcloud services enable run.googleapis.com

gcloud iam service-accounts create ingestao-run `
  --display-name="Ingestão do BCB no Cloud Run"

$conta = "ingestao-run@br-econ-pipeline.iam.gserviceaccount.com"

# Uma conta de serviço nova leva até 1 minuto para valer em todos os serviços do GCP: dar a
# permissão logo em seguida pode falhar com "Service account ... does not exist".
Start-Sleep -Seconds 60

# Ler e gravar objetos só no bucket do lake.
gcloud storage buckets add-iam-policy-binding gs://br-econ-pipeline-raw `
  --member="serviceAccount:$conta" `
  --role=roles/storage.objectUser

# Rodar jobs do BigQuery (consulta e carga) no projeto.
gcloud projects add-iam-policy-binding br-econ-pipeline `
  --member="serviceAccount:$conta" `
  --role=roles/bigquery.jobUser `
  --condition=None

# Ler e escrever tabelas só no dataset bronze.
bq query --use_legacy_sql=false --location=us-central1 `
  "GRANT ``roles/bigquery.dataEditor`` ON SCHEMA ``br-econ-pipeline.bronze`` TO 'serviceAccount:$conta'"
```

Rode os comandos acima um de cada vez e confira se cada um terminou sem `ERROR`. Se uma
permissão falhar com "does not exist", espere mais um minuto e repita só aquele comando.

No PowerShell, a crase dupla (` `` `) vira uma crase só dentro das aspas, que é como o BigQuery
escreve nomes com hífen.

Criar o job e rodar uma vez, esperando o fim:

```powershell
gcloud run jobs create ingestao `
  --image=us-central1-docker.pkg.dev/br-econ-pipeline/pipeline/ingestao:latest `
  --region=us-central1 `
  --service-account=ingestao-run@br-econ-pipeline.iam.gserviceaccount.com `
  --set-env-vars=BUCKET_RAW=br-econ-pipeline-raw `
  --cpu=1 `
  --memory=512Mi `
  --tasks=1 `
  --max-retries=1 `
  --task-timeout=15m

gcloud run jobs execute ingestao --region=us-central1 --wait
```

O `execute --wait` termina com `Execution [ingestao-xxxxx] has successfully completed.` Se
terminar com `The execution failed`, os erros da execução aparecem com o comando abaixo (o mais
recente primeiro); os logs também ficam no console (Cloud Run > Jobs > ingestao > Logs):

```powershell
gcloud logging read "resource.type=cloud_run_job AND resource.labels.job_name=ingestao AND severity>=WARNING" `
  --limit=10 --format="value(jsonPayload.message,jsonPayload.exception)"
```

Depois de publicar uma imagem nova, o job precisa ser apontado para ela de novo, porque ele guarda
a imagem que a tag `latest` indicava quando foi criado. Faça isso a cada envio: a limpeza do
Artifact Registry guarda só as 2 versões mais recentes e acabaria apagando a que o job usa:

```powershell
gcloud run jobs update ingestao `
  --region=us-central1 `
  --image=us-central1-docker.pkg.dev/br-econ-pipeline/pipeline/ingestao:latest
```

## Como agendar a execução diária

O Cloud Scheduler `ingestao-diaria` dispara o job `ingestao` todo dia às 9h de Brasília. Configure
só depois que o `gcloud run jobs execute ingestao --wait` da seção anterior tiver dado certo.

**Uso do nível gratuito:** o Cloud Scheduler dá 3 agendamentos grátis por mês por conta de
faturamento, e este é o único (1 de 3). O preço é por agendamento existente, não por disparo; um
agendamento pausado também conta. As execuções do job já estão contadas na seção anterior.

O agendador usa uma conta de serviço própria, `agendador-ingestao`, que só pode executar o job
`ingestao` (no PowerShell):

```powershell
gcloud services enable cloudscheduler.googleapis.com

gcloud iam service-accounts create agendador-ingestao `
  --display-name="Agendador da ingestão do BCB"

$agendador = "agendador-ingestao@br-econ-pipeline.iam.gserviceaccount.com"

# Como na conta da ingestão: espera a conta nova valer antes de dar a permissão.
Start-Sleep -Seconds 60

gcloud run jobs add-iam-policy-binding ingestao `
  --region=us-central1 `
  --member="serviceAccount:$agendador" `
  --role=roles/run.invoker

gcloud scheduler jobs create http ingestao-diaria `
  --location=us-central1 `
  --schedule="0 9 * * *" `
  --time-zone="America/Sao_Paulo" `
  --uri="https://run.googleapis.com/v2/projects/br-econ-pipeline/locations/us-central1/jobs/ingestao:run" `
  --http-method=POST `
  --oauth-service-account-email=$agendador
```

Para testar sem esperar as 9h, dispare o agendamento na hora e confira a execução nova do job.
A permissão `run.invoker` pode levar alguns minutos para valer depois de dada: espere uns 5
minutos antes do teste. Se nenhuma execução nova aparecer com `RUN BY` igual a
`agendador-ingestao`, espere mais e repita os dois comandos.

```powershell
gcloud scheduler jobs run ingestao-diaria --location=us-central1
Start-Sleep -Seconds 120
gcloud run jobs executions list --job=ingestao --region=us-central1 --limit=3
```

A execução mais recente aparece no topo; a coluna `COMPLETE` vira `1 / 1` quando ela termina bem.
Para trocar o horário: `gcloud scheduler jobs update http ingestao-diaria --location=us-central1
--schedule="0 10 * * *"`.

## Como o dbt roda todo dia

O workflow `dbt-diario.yml` roda `dbt source freshness` e `dbt build` todo dia às 9h30 de
Brasília, meia hora depois da ingestão. Ele roda no GitHub Actions, e não no Cloud Run, porque a
imagem com o dbt ficaria com 299 MB comprimida, e duas versões passariam dos 500 MB grátis do
Artifact Registry.

**Uso do nível gratuito:** o repositório é público, e o GitHub Actions não cobra minutos de
repositórios públicos. No BigQuery, o `dbt build` lê poucos MB por dia, de 1 TB grátis por mês, e
o perfil recusa qualquer consulta acima de 1 GB. A Workload Identity Federation não tem custo.

O GitHub entra no GCP pela Workload Identity Federation: a cada execução, o GitHub entrega um
token de curta duração que só vale para este repositório no `main`, e o GCP o troca pela conta de
serviço `dbt-github`. Não existe chave guardada em lugar nenhum.

Uma vez só, para criar o acesso (no PowerShell, um comando de cada vez):

```powershell
gcloud services enable iamcredentials.googleapis.com sts.googleapis.com

gcloud iam workload-identity-pools create github `
  --location=global `
  --display-name="GitHub Actions"

# Só aceita tokens deste repositório (id 1454694093) rodando no main.
gcloud iam workload-identity-pools providers create-oidc github-actions `
  --location=global `
  --workload-identity-pool=github `
  --issuer-uri="https://token.actions.githubusercontent.com" `
  --attribute-mapping="google.subject=assertion.sub,attribute.repository_id=assertion.repository_id,attribute.ref=assertion.ref" `
  --attribute-condition="assertion.repository_id=='1454694093' && assertion.ref=='refs/heads/main'"

gcloud iam service-accounts create dbt-github `
  --display-name="dbt no GitHub Actions"

# Espera a conta nova valer antes de dar as permissões.
Start-Sleep -Seconds 60

$dbt = "dbt-github@br-econ-pipeline.iam.gserviceaccount.com"

# O GitHub (só este repositório) pode agir como a conta dbt-github.
gcloud iam service-accounts add-iam-policy-binding $dbt `
  --role=roles/iam.workloadIdentityUser `
  --member="principalSet://iam.googleapis.com/projects/635518257923/locations/global/workloadIdentityPools/github/attribute.repository_id/1454694093"

# Rodar consultas no projeto.
gcloud projects add-iam-policy-binding br-econ-pipeline `
  --member="serviceAccount:$dbt" `
  --role=roles/bigquery.jobUser `
  --condition=None

# Ler a bronze; ler e escrever a silver e a gold.
bq query --use_legacy_sql=false --location=us-central1 `
  "GRANT ``roles/bigquery.dataViewer`` ON SCHEMA ``br-econ-pipeline.bronze`` TO 'serviceAccount:$dbt'"

bq query --use_legacy_sql=false --location=us-central1 `
  "GRANT ``roles/bigquery.dataEditor`` ON SCHEMA ``br-econ-pipeline.silver`` TO 'serviceAccount:$dbt'"

bq query --use_legacy_sql=false --location=us-central1 `
  "GRANT ``roles/bigquery.dataEditor`` ON SCHEMA ``br-econ-pipeline.gold`` TO 'serviceAccount:$dbt'"
```

### Aviso de falha

Antes do dbt, o workflow confere a execução mais recente do dia do job `ingestao` no Cloud Run
(`ingestion/src/conferencia.py`). Se ela falhou, ainda não terminou ou nem rodou, o workflow falha
e o GitHub manda um e-mail de "workflow run failed" para quem fez o último commit no agendamento do
workflow. Não há alerta do Cloud Monitoring, que passa a ser cobrado a partir de setembro de 2027.

A conferência precisa ler as execuções do job (uma vez só):

```powershell
gcloud run jobs add-iam-policy-binding ingestao `
  --region=us-central1 `
  --member="serviceAccount:dbt-github@br-econ-pipeline.iam.gserviceaccount.com" `
  --role=roles/run.viewer
```

Para receber o e-mail, confira em GitHub > Settings > Notifications > System > Actions se está
marcado "Email" e "Only notify for failed workflows".

Para testar sem esperar as 9h30: no GitHub, abra **Actions > dbt diário > Run workflow** (no
`main`). O job `dbt-build` deve terminar verde, com `Completed successfully` no passo do `dbt build`.

## Como rodar o dbt

Com o mesmo ambiente virtual ativo, instale o dbt (a partir da raiz):

```bash
python -m pip install -r transform/requirements.txt
```

Os comandos do dbt rodam de dentro de `transform/`, porque o dbt procura o `profiles.yml` primeiro
na pasta atual. Ele usa as mesmas credenciais da ingestão (`gcloud auth application-default login`):

```bash
cd transform
dbt debug
```

Se tudo estiver certo, o `dbt debug` termina com `All checks passed!`.

Para conferir a bronze (frescor e testes de coluna):

```bash
dbt source freshness
dbt test --select "source:bronze"
```

O frescor avisa quando a última carga tem mais de 48 horas e falha com mais de 96.

Para criar a camada silver e rodar os testes dela:

```bash
dbt build --select stg_bcb_series
```

A view `silver.stg_bcb_series` tem uma linha por série e data, com `data` como DATE e `valor`
como NUMERIC.

Para criar tudo (silver e gold) e rodar todos os testes, incluindo o teste unitário do mart:

```bash
dbt build
```

A tabela `gold.mart_indicadores_mensais` tem uma linha por mês, com os indicadores e as métricas.

Para ver a documentação do projeto (modelos, colunas, testes e o grafo de dependências):

```bash
dbt docs generate
dbt docs serve
```

O `dbt docs serve` abre a página em `http://localhost:8080`; `Ctrl+C` encerra. O `dbt build` também
grava as descrições nas tabelas e colunas do BigQuery, que aparecem no console e no Looker Studio.

## Como contribuir

- Um branch por mudança, no padrão `tipo/descricao` (`feat/`, `fix/`, `ci/`, `chore/`, `docs/`).
- Mensagens de commit em Conventional Commits (`tipo(escopo): descrição`), conferidas pelo CI.
- O `main` é protegido: toda mudança entra por PR, com os checks `qualidade`,
  `conventional-commits` e `dbt-parse` verdes. A revisão do Gemini é só consultiva.

## Decisões da Fase 1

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

## Decisões da Fase 2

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
