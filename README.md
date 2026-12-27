# 📊 Econ-GCP: indicadores econômicos do Brasil no Google Cloud

![Cloud Run Jobs](https://img.shields.io/badge/Cloud%20Run-Jobs-4285F4?logo=googlecloud&logoColor=white)
![Cloud Scheduler diário](https://img.shields.io/badge/Cloud%20Scheduler-di%C3%A1rio-4285F4?logo=googlecloud&logoColor=white)
![Cloud Storage data lake](https://img.shields.io/badge/Cloud%20Storage-data%20lake-4285F4?logo=googlecloud&logoColor=white)
![BigQuery bronze · silver · gold](https://img.shields.io/badge/BigQuery-bronze%20%C2%B7%20silver%20%C2%B7%20gold-4285F4?logo=googlebigquery&logoColor=white)
![Artifact Registry imagens](https://img.shields.io/badge/Artifact%20Registry-imagens-4285F4?logo=googlecloud&logoColor=white)

![Python 3.12](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![dbt 1.12](https://img.shields.io/badge/dbt-1.12-FF694B?logo=dbt&logoColor=white)
![Docker container](https://img.shields.io/badge/Docker-container-2496ED?logo=docker&logoColor=white)
![Terraform IaC](https://img.shields.io/badge/Terraform-IaC-7B42BC?logo=terraform&logoColor=white)
![GitHub Actions CI/CD](https://img.shields.io/badge/GitHub%20Actions-CI%2FCD-2088FF?logo=githubactions&logoColor=white)
![Data Studio Dashboard](https://img.shields.io/badge/Data%20Studio-Dashboard-669DF6?logo=looker&logoColor=white)
![Status Concluído](https://img.shields.io/badge/Status-Conclu%C3%ADdo-4C1)

[![CI](https://github.com/CauaCristalino/Econ-GCP/actions/workflows/ci.yml/badge.svg)](https://github.com/CauaCristalino/Econ-GCP/actions/workflows/ci.yml)
[![dbt diário](https://github.com/CauaCristalino/Econ-GCP/actions/workflows/dbt-diario.yml/badge.svg)](https://github.com/CauaCristalino/Econ-GCP/actions/workflows/dbt-diario.yml)

O Banco Central publica juros, inflação e dólar em séries separadas, com frequências diferentes.
Este projeto junta tudo e mostra se o juro está ganhando da inflação.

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

### O que os dados mostram

- **Juro abaixo da inflação:** o juro real ficou negativo entre 2020 e 2021, quando a Selic chegou
  a 2% e a inflação subiu. Nesse período, a inflação corroía o rendimento da renda fixa.
- **IGP-M x IPCA:** em 2020 e 2021, o IGP-M em 12 meses passou de 35%, enquanto o IPCA ficou na
  casa dos 10%. O IGP-M pesa mais os preços no atacado, que andam com o dólar e as commodities.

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
| [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) | fluxo, modelo de dados, integrações, infraestrutura, decisões e estrutura de pastas |
| [`docs/OPERACAO.md`](docs/OPERACAO.md) | como instalar, rodar e manter cada parte, com os custos de cada uma |
| [`docs/DASHBOARD.md`](docs/DASHBOARD.md) | como o dashboard foi montado no Data Studio |
| [`docs/PLAN.md`](docs/PLAN.md) | fases concluídas, próximos passos e débitos técnicos |
| [`CLAUDE.md`](CLAUDE.md) | comandos, regras de trabalho e estilo de código |

## Estrutura

Aqui estão só as pastas principais. A estrutura completa, arquivo por arquivo, está em
[`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md#8-estrutura-de-pastas).

```text
.github/      # workflows do GitHub Actions: CI, dbt diário, Terraform e deploy
docs/         # arquitetura, operação, dashboard e plano das fases
ingestion/    # ingestão em Python (coleta na API do BCB), testes e Dockerfile do Cloud Run Job
transform/    # projeto dbt: silver (staging) e gold (marts), com testes
infra/        # Terraform com todos os recursos do GCP
```

## Como contribuir

- Um branch por mudança, no padrão `tipo/descricao` (`feat/`, `fix/`, `ci/`, `chore/`, `docs/`).
- Mensagens de commit em Conventional Commits (`tipo(escopo): descrição`), conferidas pelo CI.
- O `main` é protegido: toda mudança entra por PR, com os checks `qualidade`,
  `conventional-commits` e `dbt-parse` verdes. A revisão do Gemini é só consultiva.
