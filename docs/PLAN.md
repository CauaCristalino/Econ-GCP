# Plano: Econ-GCP

Legenda: ✅ concluído · 🔄 incompleto · ⬜ a fazer.
Cada passo ⬜ deve caber em um PR pequeno, com teste ou verificação própria.
Itens marcados como *a definir* ainda dependem de uma decisão.

## Fase 0: Fundação no GCP ✅

- ✅ Projeto GCP com faturamento e alerta de orçamento (feito no console, fora do código).
- ✅ APIs ativadas (feito no console, fora do código).

## Fase 1: Ingestão local ✅

- ✅ Extração das 4 séries com janelas de até 3650 dias (`extract.py`).
- ✅ Carga incremental e idempotente (`local_store.ultima_data_carregada`).
- ✅ Retry com backoff exponencial só em falhas passageiras.
- ✅ Deduplicação na emenda das janelas mensais (PR 5).
- ✅ Timeout de 90s para a carga histórica (PR 6).
- ✅ Logs JSON e falha isolada por série.
- ✅ CI (`qualidade`), Conventional Commits e revisão por IA.

## Fase 2: Data lake e bronze ✅

- ✅ Bucket e dataset `bronze` em `us-central1` (feito no console, fora do código).
- ✅ `load_gcs.py`: caminho do objeto, NDJSON e upload, com 4 testes (PR 7).
- ✅ `load_gcs` ligado ao `main.py`:
  1. ✅ Bucket por `--bucket` ou pela variável `BUCKET_RAW`; sem bucket, só local.
  2. ✅ `salvar_bruto_gcs` chamado no `executar`, com o `DestinoGcs` injetado.
  3. ✅ Falha de upload conta como falha da série; o upload vem antes do disco local.
- ✅ Carga completa do histórico das 4 séries no bucket, conferida no console.
- ✅ `load_bq.py`: tabela `bronze.bcb_series_raw` particionada por dia de ingestão, com
  WRITE_TRUNCATE na partição do dia e um job por execução.
- ✅ `load_bq` ligado ao `main.py`, depois dos uploads; falha na carga conta 1 falha.
- ✅ Idempotência conferida no BigQuery: rodar duas vezes no mesmo dia manteve 17.280 linhas.
- ✅ Com BigQuery, a última data carregada vem da bronze (partição de hoje fora), o que permite
  rodar num container sem estado.

## Fase 3: dbt ✅

1. ✅ Criar o projeto em `transform/` com o perfil do BigQuery. Verificação: `dbt debug`.
2. ✅ Declarar a fonte bronze (`sources.yml`) com teste de frescor.
3. ✅ Modelo de staging (silver): tipar `data` como DATE e `valor` como NUMERIC, deduplicar
   por série e data. Testes: `not_null`, `unique` na combinação série + data.
4. ✅ Marts (gold): `mart_indicadores_mensais`, com Selic, IPCA e IGP-M no mês e em 12 meses,
   juro real ex-post e dólar médio e de fim de mês.
5. ✅ Gerar a documentação (`dbt docs generate`), com as descrições gravadas no BigQuery.
6. ✅ Validar o dbt no CI sem acesso ao GCP (`dbt --warn-error parse`, workflow `dbt.yml`).
   O `dbt build` no CI fica para a Fase 5, junto com a Workload Identity Federation.

## Fase 4: Execução diária na nuvem ✅

1. ✅ `Dockerfile` da ingestão (`ingestion/Dockerfile`), sem root e no fuso de Brasília, com o
   workflow `docker.yml` construindo a imagem em todo PR que mexe em `ingestion/`.
   Verificação: `docker build` e `docker run` locais.
2. ✅ Imagem no Artifact Registry: repositório Docker `pipeline` em `us-central1`, sem varredura
   de vulnerabilidades (cobrada por imagem) e com a política de limpeza que mantém as 2 versões
   mais recentes (hoje em `infra/artifact_registry.tf`). Envio automático desde a Fase 5. Verificação: `gcloud artifacts docker images list` mostra a imagem.
3. ✅ Cloud Run Job `ingestao` (1 vCPU, 512 MiB, 1 nova tentativa, limite de 15 min) com a conta
   de serviço `ingestao-run`, que só escreve no bucket do lake e no dataset `bronze`.
   Verificação: `gcloud run jobs execute ingestao --wait` termina com sucesso e a bronze ganha a
   partição do dia.
4. ✅ Cloud Scheduler `ingestao-diaria`, todo dia às 9h de Brasília (`America/Sao_Paulo`),
   chamando a API do Cloud Run com a conta de serviço `agendador-ingestao`, que só pode executar
   o job `ingestao`. Verificação: `gcloud scheduler jobs run` cria uma execução nova do job.
5. ✅ O dbt roda no GitHub Actions (`dbt-diario.yml`), todo dia às 9h30 de Brasília, com a conta
   `dbt-github` pela Workload Identity Federation. A imagem do Cloud Run com o dbt ficaria com
   299 MB comprimida, e duas versões passariam dos 0,5 GB grátis do Artifact Registry.
   Verificação: rodar o workflow à mão (`workflow_dispatch`) e ver o `dbt build` verde.
6. ✅ Alerta de falha por e-mail do GitHub: o `dbt-diario` confere antes do dbt se a execução
   mais recente do dia no Cloud Run deu certo (`src/conferencia.py`) e falha se ela falhou, não
   terminou ou nem rodou. Sem alerta do Cloud Monitoring, que passa a ser cobrado a partir de
   setembro de 2027. Verificação: testes em `test_conferencia.py` e o workflow rodado à mão.

## Fase 5: Terraform e deploy ✅

1. ✅ `infra/` com o provider `hashicorp/google` 8.12 e o estado no bucket
   `br-econ-pipeline-tfstate` (versionado, criado à mão porque o Terraform precisa dele para
   começar). Workflow `terraform.yml` com `fmt` e `validate` em todo PR que mexe em `infra/`.
2. ✅ Todos os recursos criados à mão declarados e importados com blocos `import`: buckets,
   datasets, Artifact Registry (com a política de limpeza, que sai de `deploy/`), contas de serviço
   e permissões, Cloud Run Job, Cloud Scheduler e a Workload Identity Federation. Os buckets e os
   datasets não podem ser apagados pelo Terraform. Verificação: o `terraform plan` não mostra
   nada a destruir nem a recriar, e depois do `apply` responde `No changes`.
3. ✅ `terraform plan` em PR (conta `terraform-plan`, só leitura) e `apply` no merge (conta
   `terraform-apply`) pelo `terraform.yml`, com a Workload Identity Federation. O provedor passa a
   aceitar tokens de PR, e cada conta fica presa a uma origem (o `main` ou um PR) pelo atributo
   `attribute.origem`, calculado do evento e do `ref` do token. Verificação: o `terraform-plan` deste PR roda verde, e o `terraform-apply` do merge
   termina com `No changes` ou `Apply complete`.
4. ✅ Deploy automático da imagem no merge (`deploy.yml`): build, envio ao Artifact Registry e
   `gcloud run jobs update` com a tag do commit, pela conta `deploy-github`, que só faz isso.
   Verificação: rodar o workflow à mão e ver o job com a imagem do commit
   (`gcloud run jobs describe ingestao --region=us-central1`), e a execução seguinte com sucesso.
5. ✅ `dbt build --target ci` nos PRs (job `dbt-build` do `dbt.yml`), com a conta `dbt-ci` pela
   Workload Identity Federation, nos datasets `ci_silver` e `ci_gold` (expiração de 2 dias), para
   o PR não sobrescrever `silver` e `gold`. Verificação: o `dbt-build` deste PR roda verde, e
   `ci_gold.mart_indicadores_mensais` aparece no BigQuery.

## Fase 6: Dashboard e portfólio 🔄

O Looker Studio voltou a se chamar Data Studio em abril de 2026; o produto e o endereço
`lookerstudio.google.com` continuam funcionando.

1. 🔄 Dashboard no Data Studio ligado à camada gold:
   1. ✅ Mart `mart_indicadores_atuais` (último valor de cada indicador e o mês dele) para os
      cartões, com teste unitário.
   2. ✅ Passo a passo em `docs/DASHBOARD.md`: 4 cartões, juros x inflação, juro real, dólar e
      IPCA x IGP-M.
   3. ⬜ Montar o relatório na tela e publicar o link (feito pela conta do dono, fora do código).
      Verificação: o link abre numa janela anônima e os cartões mostram o mês de referência certo.
2. 🔄 README de portfólio: diagrama, decisões, custos e prints.
   1. ✅ README reescrito como vitrine (diagrama em Mermaid, decisões, custos e qualidade); os
      comandos foram para `docs/OPERACAO.md` e as decisões das Fases 1 e 2, para
      `docs/ARCHITECTURE.md`.
   2. ⬜ Print e link do dashboard no README (`docs/img/dashboard.png`).

## Débitos técnicos conhecidos

Encontrados na análise do código; ainda não corrigidos.

- O bruto local é uma lista JSON e o do GCS é NDJSON; a função `salvar_bruto` existe nos dois
  formatos com nomes parecidos.
- Com bucket, o bruto local é só uma cópia; ainda é gravado mesmo sem ser lido. No container ele
  vai para `/tmp/data/raw`, que no Cloud Run ocupa memória e some ao fim da execução.
- Sem bucket, um arquivo local corrompido ou com nome de partição inválido faz
  `ultima_data_carregada` lançar `ValueError`, que o `executar` não captura: a execução inteira
  para, em vez de falhar só aquela série. Não há teste desse caso.
- Os testes de `local_store` estão em `test_main.py`; não existe `test_local_store.py`.
- `Serie.periodicidade` não é usada pelo código.
- `.github/scripts/gemini_review.py` não tem testes e não passa pelo `mypy` do CI.
- O modelo padrão do Gemini está fixo no script.
- O gatilho `@gemini-cli /review` mantém o nome da primeira versão, que usava o Gemini CLI.
- `commits.yml` não termina com quebra de linha.
- `ruff` e `mypy` não têm limite superior de versão; uma versão nova pode quebrar o CI.
- `date.today()` usa o fuso da máquina. A imagem fixa `TZ=America/Sao_Paulo`, mas quem rodar a
  ingestão fora dela num relógio UTC ainda pode ter a `ingestion_date` no dia seguinte ao do Brasil.
