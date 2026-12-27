# CLAUDE.md

Guia para trabalhar neste repositório. Leia também `docs/ARCHITECTURE.md` e `docs/PLAN.md`
antes de começar uma tarefa.

## O projeto

Pipeline batch diário de indicadores econômicos do BCB (API SGS) no Google Cloud,
só no nível gratuito (Always Free). Hoje existem a ingestão em Python (`ingestion/`, com o `Dockerfile` do Cloud Run Job), o projeto
dbt (`transform/`, com a fonte bronze, o staging, o mart mensal e o dos valores atuais), o
Terraform de todos os recursos do GCP (`infra/`) e o dashboard no Data Studio (antigo Looker
Studio), montado na tela pela conta do dono do projeto, com o passo a passo em `docs/DASHBOARD.md`.
Os comandos de operação, com explicações, ficam em `docs/OPERACAO.md`; o README é a vitrine do
projeto.

## Comandos

Requer Python 3.12. Todos os comandos rodam a partir da raiz do repositório, exceto a ingestão.

### Instalar

Windows (PowerShell):

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r ingestion/requirements-dev.txt
```

Linux/macOS (bash), como no CI:

```bash
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r ingestion/requirements-dev.txt
```

### Checar (as mesmas 4 etapas do job `qualidade` no CI)

Rode uma de cada vez; o PowerShell 5.1 não aceita `&&`.

```bash
ruff check .
```

```bash
ruff format --check .
```

```bash
mypy ingestion/src
```

```bash
pytest
```

Para corrigir a formatação: `ruff format .`. Para corrigir o lint automaticamente: `ruff check --fix .`.

### Rodar a ingestão

A partir de `ingestion/` (os imports usam o pacote `src`):

```bash
cd ingestion
python -m src.main
```

Opções:

- `--saida <pasta>` (padrão `data/raw`, relativo à pasta atual). O bruto vai para
  `ingestion/data/raw/bcb/serie=<codigo>/ingestion_date=AAAA-MM-DD/dados.json`.
- `--bucket <nome>` (padrão: variável de ambiente `BUCKET_RAW`). Envia também ao Cloud Storage e
  carrega a tabela `bronze.bcb_series_raw`, usando as credenciais do
  `gcloud auth application-default login` e o projeto do `gcloud config set project`.
  Sem bucket, grava só local.

O processo sai com código 1 se alguma série falhar.

### Rodar a ingestão no Docker

A partir da raiz (o contexto do build é `ingestion/`):

```bash
docker build -t ingestao ingestion
```

```bash
docker run --rm ingestao
```

Sem bucket, grava em `/tmp/data/raw` dentro do container. Para o bucket e a bronze, monte as
credenciais e passe `GOOGLE_APPLICATION_CREDENTIALS`, `GOOGLE_CLOUD_PROJECT` e `BUCKET_RAW`
(comando completo em `docs/OPERACAO.md`).

### Publicar a imagem

Repositório Docker `pipeline` no Artifact Registry (`us-central1`), imagem
`us-central1-docker.pkg.dev/br-econ-pipeline/pipeline/ingestao`, com tags do commit e `latest`.
O repositório está em `infra/artifact_registry.tf`. O envio é automático: o workflow `deploy.yml`,
a cada merge no `main` que mexe na ingestão, constrói a imagem (`--platform linux/amd64
--provenance=false`), envia e roda `gcloud run jobs update ingestao` com a tag do commit, pela conta
`deploy-github` (`infra/deploy.tf`). O envio manual está em `docs/OPERACAO.md` ("Como publicar a imagem").

### Rodar no Cloud Run

Cloud Run Job `ingestao` em `us-central1`, com a conta de serviço
`ingestao-run@br-econ-pipeline.iam.gserviceaccount.com` e `BUCKET_RAW=br-econ-pipeline-raw`.
O job está em `infra/cloud_run.tf`. Para rodar e esperar:

```bash
gcloud run jobs execute ingestao --region=us-central1 --wait
```

### Agendamento

Cloud Scheduler `ingestao-diaria` em `us-central1`, `0 9 * * *` no fuso `America/Sao_Paulo`, com a
conta `agendador-ingestao`, que só tem `roles/run.invoker` no job `ingestao` (`infra/scheduler.tf`).

### dbt diário

O workflow `dbt-diario.yml` roda `dbt source freshness` e `dbt build` às 12h30 UTC (9h30 de
Brasília) e à mão (`workflow_dispatch`), com a conta `dbt-github` pela Workload Identity
Federation (pool `github`, provedor `github-actions`, só este repositório no `main`), em `infra/github.tf`.

Antes do dbt, o workflow roda o aviso de falha: `src/conferencia.py` lê as execuções do job
`ingestao` e sai com 1 se a de hoje (fuso de Brasília) falhou, não terminou ou nem rodou. Para
testar à mão (a partir de `ingestion/`):

```bash
gcloud run jobs executions list --job=ingestao --region=us-central1 --limit=10 --format=json | python -m src.conferencia
```

### Terraform (`infra/`)

Requer o Terraform (`winget install --id Hashicorp.Terraform -e`). O estado fica no bucket
`br-econ-pipeline-tfstate`; a preparação de uma vez só está em `docs/OPERACAO.md` ("Como gerenciar a
infraestrutura"). A partir de `infra/`:

```bash
terraform fmt -recursive
```

```bash
terraform init
```

```bash
terraform plan -out=tfplan
```

```bash
terraform apply tfplan
```

Sem credenciais: `terraform init -backend=false` e `terraform validate`. No GitHub Actions
(`terraform.yml`), todo PR que mexe em `infra/` roda o `plan` (conta `terraform-plan`, só leitura) e
o merge no `main` roda o `apply` (conta `terraform-apply`). Mudança nas contas do CI ou na Workload
Identity Federation precisa de um `apply` local antes do merge.

### Rodar o dbt

Instalar (a partir da raiz, com a `.venv` ativa):

```bash
python -m pip install -r transform/requirements.txt
```

Os comandos rodam de dentro de `transform/`, onde fica o `profiles.yml` (o dbt procura nele
primeiro na pasta atual). A autenticação é a do `gcloud auth application-default login`.

```bash
cd transform
dbt debug
```

Frescor e testes da fonte bronze (`models/staging/sources.yml`):

```bash
dbt source freshness
```

```bash
dbt test --select "source:bronze"
```

Staging (view em `silver`) e seus testes:

```bash
dbt build --select stg_bcb_series
```

Tudo (silver e gold), com os testes de dados e os testes unitários dos marts:

```bash
dbt build
```

Documentação (abre em `http://localhost:8080`):

```bash
dbt docs generate
```

```bash
dbt docs serve
```

## Regras de trabalho

- **Nunca commitar no `main`.** Ele é protegido: exige PR e os checks `qualidade`,
  `conventional-commits` e `dbt-parse`. Um branch por mudança, criado a partir do `main` atualizado.
- **Nome do branch:** `tipo/descricao-curta` (`feat/`, `fix/`, `ci/`, `chore/`, `docs/`).
- **Mensagens de commit** em Conventional Commits, verificadas pelo CI:
  `tipo(escopo opcional): descrição`, com os tipos
  `feat|fix|docs|style|refactor|perf|test|build|ci|chore|revert`. Descrição em pt-BR, no
  infinitivo e em minúsculas (ex.: `fix(ingestao): aumentar o timeout da API do BCB para 90s`).
- **Autor dos commits:** `CauaCristalino`, com o e-mail noreply do GitHub; nunca o e-mail pessoal.
- **`git add` só de arquivos específicos.** Nunca `git add -A` ou `git add .`
  (a `.venv` já foi versionada por engano assim).
- **Antes de abrir o PR,** rode as 4 checagens localmente. Se mexer em `transform/`, rode também
  `dbt build --target ci` (o mesmo do job `dbt-build` do CI, nos datasets `ci_silver` e `ci_gold`).
- **Todo comportamento novo vem com teste.** Rede, disco e nuvem sempre simulados nos testes.
- **Nunca versionar dados nem segredos** (`data/`, `.env`, chaves JSON). Segredos ficam nos secrets
  do GitHub ou no Secret Manager.
- **Recursos do GCP só pelo Terraform** (`infra/`), nunca criados ou alterados à mão pelo `gcloud`.
  Um `plan` que destrói ou recria um bucket ou um dataset nunca é aplicado.
- **Custo zero:** recursos do GCP só dentro do Always Free, na região `us-central1`.
  Não crie nada que gere cobrança sem confirmar antes.
- **A revisão do Gemini é consultiva**, não é obrigatória para o merge.
- **Mudanças pequenas:** siga os passos de `docs/PLAN.md`, um PR por passo, e atualize o status
  do passo no próprio PR.
- **Atualize o README e os `docs/`** quando a mudança alterar a estrutura, os comandos ou uma
  decisão registrada.
- Quando não souber algo, pergunte; não invente nomes de recursos,
  tabelas ou séries.

## Estilo de código

- **pt-BR** em nomes, docstrings, comentários e mensagens de log. Termos técnicos consagrados
  ficam em inglês (`bucket`, `retry`, `backoff`).
- **Tipagem completa**, aprovada no `mypy --strict`. Prefira `X | None`, `list[...]`, `TypedDict`,
  `dataclass(frozen=True)` e `collections.abc`.
- **ruff** com linha de 100 caracteres e regras E, F, I, UP e B. Imports ordenados e absolutos a
  partir de `src` (`from src.extract import Registro`).
- **Constantes em `config.py`**, acessadas como `config.NOME` (nunca valores soltos no meio do código).
- **Injete as dependências** (sessão HTTP, clientes do GCS e do BigQuery, `sleep`, data de hoje, pasta raiz) por
  parâmetro; não crie clientes dentro das funções de negócio.
- **Funções pequenas e puras** onde der; E/S fica nas bordas. Funções internas começam com `_`.
- **Erros esperados** viram `ExtractError` (ou uma exceção de domínio equivalente) com uma
  mensagem que diga a série e o motivo.
- **Logs** pelo `logging.getLogger(__name__)`, mensagem curta em minúsculas e contexto em
  `extra={...}` (ex.: `logger.info("bruto gravado", extra={"serie": codigo})`). Nunca `print` na
  ingestão.
- **Docstrings explicam o porquê** da regra, não repetem o código.
- **Testes** em `ingestion/tests/test_<modulo>.py`, funções soltas chamadas
  `test_<funcao>_<comportamento>`, anotadas com `-> None`. HTTP com `responses`, nuvem com
  `MagicMock`, disco com `tmp_path`, `sleep` falso para o retry não deixar o teste lento.
