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

## Fase 2: Data lake e bronze 🔄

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

Próximos passos:

1. ⬜ **Verificação manual da bronze:** rodar duas vezes no mesmo dia e conferir com uma consulta
   que o número de linhas da partição não muda.
2. ⬜ **Última data carregada a partir da nuvem** (GCS ou BigQuery, *a definir*).
   Teste: com objetos simulados, a partição de hoje é ignorada, como no local.
3. ⬜ **Atualizar o README e a `docs/ARCHITECTURE.md`** com a Fase 2 concluída.

## Fase 3: dbt ⬜

1. ⬜ Criar o projeto em `transform/` com o perfil do BigQuery. Verificação: `dbt debug`.
2. ⬜ Declarar a fonte bronze (`sources.yml`) com teste de frescor.
3. ⬜ Modelo de staging (silver): tipar `data` como DATE e `valor` como NUMERIC, deduplicar
   por série e data. Testes: `not_null`, `unique` na combinação série + data.
4. ⬜ Marts (gold): métricas *a definir* (por exemplo, juro real e variação em 12 meses).
5. ⬜ Gerar a documentação (`dbt docs generate`).
6. ⬜ Rodar `dbt build` no CI (acesso do CI ao GCP *a definir*).

## Fase 4: Execução diária na nuvem ⬜

1. ⬜ `Dockerfile` da ingestão. Verificação: `docker build` e `docker run` locais.
2. ⬜ Imagem no Artifact Registry.
3. ⬜ Cloud Run Job com conta de serviço de privilégio mínimo.
4. ⬜ Cloud Scheduler diário (horário *a definir*).
5. ⬜ Decidir onde o dbt roda na nuvem: no mesmo job, em outro job ou no CI.
6. ⬜ Alerta de falha da execução (canal *a definir*).

## Fase 5: Terraform e deploy ⬜

1. ⬜ Criar `infra/` com o provider e o backend do estado (local do estado *a definir*).
2. ⬜ Importar os recursos criados à mão (bucket, dataset) com `terraform import`.
3. ⬜ Declarar Cloud Run, Scheduler, Artifact Registry e contas de serviço.
4. ⬜ Workflow de deploy no GitHub Actions com Workload Identity Federation.
5. ⬜ `terraform plan` em PR e `apply` no merge.

## Fase 6: Dashboard e portfólio ⬜

1. ⬜ Dashboard no Looker Studio ligado à camada gold.
2. ⬜ README de portfólio: diagrama, decisões, custos e prints.

## Débitos técnicos conhecidos

Encontrados na análise do código; ainda não corrigidos.

- Se a carga da bronze falhar e ninguém rodar de novo no mesmo dia, a partição daquele dia fica
  vazia no BigQuery, embora o dado esteja no lake. Ainda não há opção para recarregar um dia.
- O bruto local é uma lista JSON e o do GCS é NDJSON; a função `salvar_bruto` existe nos dois
  formatos com nomes parecidos.
- `ultima_data_carregada` só lê o disco local; num container efêmero, toda execução faria a carga
  histórica completa.
- Um arquivo local corrompido ou com nome de partição inválido faz `ultima_data_carregada`
  lançar `ValueError`, que o `executar` não captura: a execução inteira para, em vez de falhar só
  aquela série. Não há teste desse caso.
- Os testes de `local_store` estão em `test_main.py`; não existe `test_local_store.py`.
- `Serie.periodicidade` não é usada pelo código.
- `.github/scripts/gemini_review.py` não tem testes e não passa pelo `mypy` do CI.
- O modelo padrão do Gemini está fixo no script.
- O gatilho `@gemini-cli /review` mantém o nome da primeira versão, que usava o Gemini CLI.
- `commits.yml` não termina com quebra de linha.
- `ruff` e `mypy` não têm limite superior de versão; uma versão nova pode quebrar o CI.
- `date.today()` usa o fuso da máquina; no Cloud Run (UTC), a `ingestion_date` pode cair no dia
  seguinte ao do Brasil.
