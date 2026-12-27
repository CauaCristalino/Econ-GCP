# Econ-GCP: indicadores econômicos do Brasil no Google Cloud

[![CI](https://github.com/CauaCristalino/Econ-GCP/actions/workflows/ci.yml/badge.svg)](https://github.com/CauaCristalino/Econ-GCP/actions/workflows/ci.yml)
[![dbt diário](https://github.com/CauaCristalino/Econ-GCP/actions/workflows/dbt-diario.yml/badge.svg)](https://github.com/CauaCristalino/Econ-GCP/actions/workflows/dbt-diario.yml)

Pipeline de dados batch que coleta todo dia a **Selic, o IPCA, o dólar e o IGP-M** na API do Banco
Central, guarda o bruto num data lake, modela as camadas bronze, silver e gold no BigQuery com dbt
e publica um dashboard. Tudo roda sozinho no Google Cloud, é criado por Terraform e entra em
produção por GitHub Actions, **com custo zero**: só o nível gratuito permanente (Always Free).

## Dashboard

O dashboard no Data Studio (antigo Looker Studio) lê a camada gold e responde a quatro perguntas:
como estão os indicadores hoje, se o Banco Central sobe os juros quando a inflação sobe, quando o
juro ficou abaixo da inflação e por que o IGP-M, o índice dos aluguéis, disparou em 2020 e 2021.

**[Abrir o dashboard](https://datastudio.google.com/reporting/fded39f9-1ff8-49a7-9db1-ba31c411dc3b)**

![Dashboard com os indicadores atuais e as séries de juros, inflação e dólar desde 2000](docs/img/dashboard.png)

Como ele foi montado: [`docs/DASHBOARD.md`](docs/DASHBOARD.md).

## Arquitetura

```mermaid
flowchart LR
    bcb["API SGS<br/>Banco Central"]

    subgraph gcp["Google Cloud, us-central1"]
        sch["Cloud Scheduler<br/>todo dia, 9h"]
        ar["Artifact Registry<br/>imagem Docker"]
        job["Cloud Run Job<br/>ingestão em Python"]
        gcs[("Cloud Storage<br/>data lake, NDJSON")]
        bronze[("BigQuery bronze<br/>bruto particionado")]
        silver[("silver<br/>tipado e sem duplicatas")]
        gold[("gold<br/>indicadores mensais")]
    end

    subgraph gh["GitHub Actions"]
        dbt["dbt diário, 9h30"]
        cd["Terraform e deploy<br/>a cada merge"]
    end

    ds["Data Studio<br/>dashboard público"]

    sch --> job
    ar -.-> job
    bcb -->|HTTPS| job
    job --> gcs --> bronze
    bronze --> silver --> gold
    dbt -->|"Workload Identity<br/>Federation"| silver
    cd -.->|"infraestrutura e<br/>imagem nova"| gcp
    gold --> ds
```

1. **Ingestão (9h):** o Cloud Scheduler dispara o Cloud Run Job, que pede à API do BCB só os dias
   que ainda faltam, grava o JSON bruto no Cloud Storage e carrega a partição do dia na bronze.
2. **Transformação (9h30):** o GitHub Actions roda o `dbt build`: a silver tipa e deduplica, e a
   gold calcula o acumulado em 12 meses, o juro real e o dólar médio, com testes em cada camada.
   Antes, ele confere se a ingestão do dia deu certo e falha (com e-mail) se não deu.
3. **Dashboard:** o Data Studio lê a gold, com cache de 1 hora.
4. **Entrega:** todo PR passa por lint, tipos, testes, `dbt build` em datasets de CI e
   `terraform plan`; o merge no `main` aplica o Terraform e publica a imagem nova.

## Stack

| Camada | Ferramenta |
| --- | --- |
| Ingestão | Python 3.12 (`requests`, clientes do Cloud Storage e do BigQuery), Docker |
| Execução e agendamento | Cloud Run Jobs, Cloud Scheduler |
| Armazenamento | Cloud Storage (lake), BigQuery (bronze, silver e gold) |
| Transformação | dbt Core com dbt-bigquery: modelos, testes de dados, testes unitários e docs |
| Infraestrutura | Terraform (provider `google` 8.12), estado num bucket do GCS |
| CI/CD | GitHub Actions, Workload Identity Federation (sem chave de conta de serviço) |
| Qualidade | ruff, mypy `--strict`, pytest, Conventional Commits, revisão de PR por IA |
| Visualização | Data Studio (antigo Looker Studio) |

## Decisões

- **Carga incremental e idempotente:** cada execução pede só do dia seguinte ao último dado até
  hoje, e a partição do dia é sobrescrita. Rodar duas vezes no mesmo dia não duplica nada, e um
  dia que falhou é refeito sozinho no dia seguinte, porque a última data vem da própria bronze.
- **Bruto sem transformação no lake:** datas e valores ficam como texto, do jeito que a API
  devolve; a tipagem acontece no dbt, e o original sempre pode ser reprocessado.
- **Retry só no que é passageiro:** 429, 5xx, timeout e queda de conexão têm backoff exponencial;
  um 400 falha na hora. Uma série que falha não derruba as outras.
- **dbt no GitHub Actions, não no Cloud Run:** a imagem com o dbt teria 299 MB comprimida, e duas
  versões passariam dos 0,5 GB grátis do Artifact Registry. No GitHub, o repositório público não
  paga minutos.
- **Sem chaves guardadas:** o GitHub entra no GCP pela Workload Identity Federation, com um token
  de curta duração. Cada conta de serviço só aceita uma origem: o `main` (dbt de produção, deploy e
  `terraform apply`) ou um PR (`terraform plan`, só leitura, e o dbt nos datasets de CI).
- **Menor permissão:** uma conta de serviço por tarefa. A ingestão só escreve no lake e na bronze,
  o agendador só dispara o job e o deploy só envia a imagem e atualiza o job.
- **Tudo no Terraform, com os dados protegidos:** os recursos criados à mão no começo foram
  importados, e os buckets e datasets não podem ser apagados por um `apply`.
- **Alerta pelo próprio GitHub:** o alerta do Cloud Monitoring passa a ser cobrado em 2027; o
  workflow do dbt falha quando a ingestão do dia falhou, e o GitHub manda o e-mail.

Os detalhes de cada decisão estão em [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md).

## Custos

O projeto foi desenhado para caber no nível gratuito permanente, com alerta de orçamento no
faturamento.

| Serviço | Nível gratuito | Uso do projeto |
| --- | --- | --- |
| Cloud Run Jobs | 240.000 vCPU-s e 450.000 GiB-s por mês | cerca de 1.800 vCPU-s (0,75%) e 900 GiB-s (0,2%) |
| Cloud Scheduler | 3 agendamentos por mês | 1 |
| Artifact Registry | 0,5 GB | 2 versões da imagem, cerca de 63 MB cada |
| Cloud Storage | 5 GB em `us-central1` | JSON das 4 séries e o estado do Terraform |
| BigQuery | 10 GB de armazenamento e 1 TB de consulta por mês | poucos MB; nenhuma consulta pode ler mais de 1 GB |
| GitHub Actions | ilimitado em repositório público | dbt diário, CI e deploy |
| Data Studio | gratuito (só a versão Pro é paga) | 1 relatório |

Dois custos foram evitados de propósito: a varredura de vulnerabilidades do Artifact Registry
(US$ 0,26 por imagem) fica desligada, e não há alerta do Cloud Monitoring.

## Qualidade

- **Testes:** pytest na ingestão, com rede, disco e nuvem simulados; testes de dados (`not_null`,
  `unique`, valores aceitos, frescor da fonte) e testes unitários do dbt nos marts.
- **CI em todo PR:** ruff, mypy `--strict`, pytest, `dbt parse`, `dbt build` nos datasets de CI,
  build da imagem Docker, `terraform plan` e Conventional Commits.
- **`main` protegido:** só entra por PR, com os checks obrigatórios verdes.

## Andamento

| Fase | Entrega | Status |
| --- | --- | --- |
| 0 | Projeto GCP, alerta de orçamento, APIs | feita |
| 1 | Ingestão local em Python (incremental, retry, testada) | feita |
| 2 | Data lake no GCS e camada bronze no BigQuery | feita |
| 3 | dbt: staging, marts, testes e docs | feita |
| 4 | Container, Cloud Run Job, Cloud Scheduler, dbt diário e alerta | feita |
| 5 | Terraform e GitHub Actions | feita |
| 6 | Dashboard e README de portfólio | feita |

O passo a passo de cada fase está em [`docs/PLAN.md`](docs/PLAN.md).

## Como rodar

Requer Python 3.12. No Windows (PowerShell), a partir da raiz:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r ingestion/requirements-dev.txt
```

Ingestão local, sem nuvem (grava em `ingestion/data/raw/`):

```powershell
cd ingestion
python -m src.main
```

Os comandos completos, para o Docker, o Cloud Run, o dbt e o Terraform, estão em
[`docs/OPERACAO.md`](docs/OPERACAO.md).

## Documentação

| Arquivo | Conteúdo |
| --- | --- |
| [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) | fluxo, modelo de dados, integrações, infraestrutura e decisões |
| [`docs/OPERACAO.md`](docs/OPERACAO.md) | como instalar, rodar e manter cada parte, com os custos de cada uma |
| [`docs/DASHBOARD.md`](docs/DASHBOARD.md) | como o dashboard foi montado no Data Studio |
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
docs/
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

## Como contribuir

- Um branch por mudança, no padrão `tipo/descricao` (`feat/`, `fix/`, `ci/`, `chore/`, `docs/`).
- Mensagens de commit em Conventional Commits (`tipo(escopo): descrição`), conferidas pelo CI.
- O `main` é protegido: toda mudança entra por PR, com os checks `qualidade`,
  `conventional-commits` e `dbt-parse` verdes. A revisão do Gemini é só consultiva.
