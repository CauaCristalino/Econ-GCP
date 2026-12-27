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
| 5 | Terraform e GitHub Actions | em andamento |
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
    ├── dbt.yml               # dbt parse em todo PR e dbt build nos datasets do CI
    ├── dbt-diario.yml        # dbt build diário na silver e na gold (9h30)
    ├── deploy.yml            # envia a imagem da ingestão e atualiza o job no merge
    ├── docker.yml            # constrói e abre a imagem da ingestão
    ├── terraform.yml         # validate e plan do Terraform nos PRs, apply no merge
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

## Como gerenciar a infraestrutura (Terraform)

Todos os recursos do GCP estão descritos em `infra/`. O Terraform compara esse código com o que
existe no GCP e mostra o que mudaria (`plan`); só depois de você conferir é que ele muda (`apply`).
Para mudar a infraestrutura, mude o código e rode os dois comandos, em vez de rodar `gcloud`.

Os recursos foram criados à mão antes, pelos comandos que ficavam neste README. Por isso o
primeiro `apply` não cria nada de novo: os blocos `import` de `infra/importacao.tf` fazem o
Terraform adotar os recursos que já existem. O bucket do lake, o do estado e os 3 datasets não
podem ser apagados pelo Terraform (`prevent_destroy` e `deletion_policy = "PREVENT"`).

**Uso do nível gratuito:** o Terraform roda na sua máquina e não custa nada. O estado fica no
bucket `br-econ-pipeline-tfstate` (poucos KB, dentro dos 5 GB grátis do Cloud Storage em
`us-central1`), e não no repositório, que é público.

### Uma vez só: instalar e preparar (no PowerShell, um comando de cada vez)

Instalar o Terraform e abrir um PowerShell novo, para o comando valer:

```powershell
winget install --id Hashicorp.Terraform -e
```

```powershell
terraform version
```

Algumas APIs do GCP recusam o login do `gcloud auth application-default login` sem um projeto de
cota (o projeto que conta o uso da API); este comando grava o `br-econ-pipeline` nele:

```powershell
gcloud auth application-default set-quota-project br-econ-pipeline
```

O Terraform lê as permissões do projeto pela Cloud Resource Manager API:

```powershell
gcloud services enable cloudresourcemanager.googleapis.com
```

Criar o bucket do estado, com versões (cada `apply` guarda a versão anterior do estado):

```powershell
gcloud storage buckets create gs://br-econ-pipeline-tfstate --location=us-central1 --uniform-bucket-level-access --public-access-prevention
```

```powershell
gcloud storage buckets update gs://br-econ-pipeline-tfstate --versioning
```

### A cada mudança

A partir de `infra/`:

```powershell
cd infra
```

```powershell
terraform init
```

```powershell
terraform plan -out=tfplan
```

Leia o resumo no fim do `plan` (`Plan: X to import, Y to add, Z to change, W to destroy`). O que
interessa:

- `to destroy` deve ser 0, e nenhum recurso pode aparecer com `must be replaced`.
- `to import` são os recursos que o Terraform passa a gerenciar.
- `to add` são as APIs e as permissões: ligar uma API já ligada e dar um papel que a conta já tem
  não mudam nada no GCP.
- `to change` são ajustes em recursos que já existem; confira cada um antes de aplicar.

Se o plano estiver certo, aplique exatamente esse plano (o arquivo `tfplan` não é versionado):

```powershell
terraform apply tfplan
```

Depois do `apply`, um `terraform plan` novo deve responder `No changes`.

### No GitHub Actions

O workflow `terraform.yml` faz o mesmo sozinho:

- **Em todo PR que mexe em `infra/`:** `fmt`, `validate` e o `terraform plan` contra o GCP. O
  resumo do plano aparece na página da execução (aba **Summary**), com um aviso para cada recurso
  que seria apagado ou recriado. Confira o plano antes do merge, como no `plan` local.
- **Depois do merge no `main`:** o `terraform apply` do mesmo código. Para aplicar de novo à mão:
  **Actions > Terraform > Run workflow**.

O plan dos PRs usa a conta `terraform-plan`, que só lê: o plan executa o código do PR, que ainda
não foi revisado. O apply usa a conta `terraform-apply`, que administra os serviços de `infra/` e
só aceita tokens do `main`.

Uma mudança que altera as próprias contas do CI ou a Workload Identity Federation precisa de um
`apply` local antes do merge, porque o CI depende delas para rodar.

## Como publicar a imagem no Artifact Registry

O Cloud Run Job baixa a imagem do Artifact Registry. O envio é automático: a cada merge no `main`
que mexe na ingestão (`ingestion/src/`, `Dockerfile`, `.dockerignore` ou `requirements.txt`), o
workflow `deploy.yml` constrói a imagem, envia com a tag do commit e a `latest` e aponta o job
`ingestao` para a tag do commit. A próxima execução das 9h já usa a versão nova. Para repetir o
deploy à mão: **Actions > Deploy > Run workflow**. Custo: o Artifact Registry dá 0,5 GB de
armazenamento grátis por conta de faturamento, e cada versão da imagem ocupa cerca de 63 MB
comprimida; baixar a imagem na mesma região (`us-central1`) é grátis.

O repositório `pipeline` e a política de limpeza estão em `infra/artifact_registry.tf`. A
política mantém as 2 versões mais recentes da imagem e apaga as outras com mais de 1 dia, para o
repositório não passar do nível gratuito; ela roda sozinha, cerca de uma vez por dia. A varredura
de vulnerabilidades fica desligada, porque custa US$ 0,26 por imagem nova.

O deploy usa a conta `deploy-github` (`infra/deploy.tf`), que só envia imagens ao repositório
`pipeline`, só atualiza o job `ingestao` e só aceita tokens do `main`.

Se o GitHub Actions estiver fora do ar, o envio manual a partir da sua máquina continua
funcionando. Uma vez só, para o Docker enviar imagens ao Artifact Registry com o seu login do
`gcloud`:

```powershell
gcloud auth configure-docker us-central1-docker.pkg.dev
```

Montar e enviar a imagem com a tag do commit e a `latest`, a partir da raiz e com o `main`
atualizado:

```powershell
$tag = git rev-parse --short HEAD
$imagem = "us-central1-docker.pkg.dev/br-econ-pipeline/pipeline/ingestao"
docker build --platform linux/amd64 --provenance=false -t "${imagem}:$tag" -t "${imagem}:latest" ingestion
docker push --all-tags $imagem
gcloud artifacts docker images list us-central1-docker.pkg.dev/br-econ-pipeline/pipeline --include-tags
```

`--platform linux/amd64` é a arquitetura do Cloud Run, e `--provenance=false` evita que o Docker
Desktop envie um manifesto de atestado junto, que contaria como versão extra no repositório.

Depois do envio manual, aponte o job para a imagem nova (o Cloud Run guarda a imagem que a tag
indicava no último update, e a limpeza acabaria apagando a antiga):

```powershell
gcloud run jobs update ingestao --region=us-central1 --image="${imagem}:$tag"
```

## Como rodar a ingestão no Cloud Run

O Cloud Run Job `ingestao` roda a imagem `latest` do Artifact Registry com uma conta de serviço
própria, `ingestao-run`, que só pode mexer no bucket do lake e no dataset `bronze`. Requer a imagem
já publicada (seção anterior).

**Uso do nível gratuito:** o Cloud Run dá 240.000 vCPU-segundos e 450.000 GiB-segundos por mês.
Cada execução é cobrada por no mínimo 1 minuto: com 1 vCPU e 512 MiB, são 60 vCPU-s e 30 GiB-s.
Uma execução por dia usa cerca de 1.800 vCPU-s (0,75% do limite) e 900 GiB-s (0,2%). Contas de
serviço, permissões e a consulta à bronze não têm custo neste volume.

O job, a conta `ingestao-run` e as permissões dela estão em `infra/cloud_run.tf` e
`infra/contas.tf`. Para rodar uma vez, esperando o fim:

```powershell
gcloud run jobs execute ingestao --region=us-central1 --wait
```

O `execute --wait` termina com `Execution [ingestao-xxxxx] has successfully completed.` Se
terminar com `The execution failed`, os erros da execução aparecem com o comando abaixo (o mais
recente primeiro); os logs também ficam no console (Cloud Run > Jobs > ingestao > Logs):

```powershell
gcloud logging read "resource.type=cloud_run_job AND resource.labels.job_name=ingestao AND severity>=WARNING" `
  --limit=10 --format="value(jsonPayload.message,jsonPayload.exception)"
```

## Como agendar a execução diária

O Cloud Scheduler `ingestao-diaria` dispara o job `ingestao` todo dia às 9h de Brasília.

**Uso do nível gratuito:** o Cloud Scheduler dá 3 agendamentos grátis por mês por conta de
faturamento, e este é o único (1 de 3). O preço é por agendamento existente, não por disparo; um
agendamento pausado também conta. As execuções do job já estão contadas na seção anterior.

O agendamento está em `infra/scheduler.tf`. Ele usa uma conta de serviço própria,
`agendador-ingestao`, que só pode executar o job `ingestao` (`infra/cloud_run.tf`).

Para testar sem esperar as 9h, dispare o agendamento na hora e confira a execução nova do job.
Se nenhuma execução nova aparecer com `RUN BY` igual a `agendador-ingestao`, espere mais e repita
os dois comandos.

```powershell
gcloud scheduler jobs run ingestao-diaria --location=us-central1
Start-Sleep -Seconds 120
gcloud run jobs executions list --job=ingestao --region=us-central1 --limit=3
```

A execução mais recente aparece no topo; a coluna `COMPLETE` vira `1 / 1` quando ela termina bem.
Para trocar o horário, mude o `schedule` em `infra/scheduler.tf` e rode o `plan` e o `apply`.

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

O pool `github`, o provedor `github-actions`, a conta `dbt-github` e as permissões dela estão em
`infra/github.tf` e `infra/contas.tf`. O provedor só aceita tokens deste repositório (id
1454694093), e a conta `dbt-github` só aceita os que vêm do `main`.

### Aviso de falha

Antes do dbt, o workflow confere a execução mais recente do dia do job `ingestao` no Cloud Run
(`ingestion/src/conferencia.py`). Se ela falhou, ainda não terminou ou nem rodou, o workflow falha
e o GitHub manda um e-mail de "workflow run failed" para quem fez o último commit no agendamento do
workflow. Não há alerta do Cloud Monitoring, que passa a ser cobrado a partir de setembro de 2027.

A conferência lê as execuções do job com o papel `roles/run.viewer`, dado só no job `ingestao`
(`infra/cloud_run.tf`).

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

Nos PRs, o job `dbt-build` do workflow `dbt.yml` roda `dbt build --target ci`: os mesmos modelos e
testes, mas nos datasets `ci_silver` e `ci_gold`, para um PR nunca mexer na silver e na gold de
produção. As tabelas desses datasets somem sozinhas 2 dias depois de criadas. Para rodar igual na
sua máquina (a partir de `transform/`): `dbt build --target ci`.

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
