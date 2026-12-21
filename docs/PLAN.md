# Plano: Econ-GCP

Legenda: ✅ concluído · 🔄 incompleto · ⬜ a fazer.
Cada passo ⬜ deve caber em um PR pequeno, com teste ou verificação própria.
Itens com **[CONFIRMAR]** dependem de decisão do dono do projeto.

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
- 🔄 Ligar o `load_gcs` ao `main.py`. O código está pronto, mas nada o chama.

Próximos passos:

1. ⬜ **Configurar o bucket:** argumento `--bucket` ou variável de ambiente [CONFIRMAR qual].
   Teste: sem bucket, a execução continua só local.
2. ⬜ **Chamar `salvar_bruto_gcs` no `executar`** quando houver bucket, com o cliente injetado.
   Teste: `MagicMock` recebe um upload por série com registros e nenhum para série vazia.
3. ⬜ **Tratar falha de upload como falha da série** (soma em `falhas`, não derruba as outras).
   Teste: um upload que lança exceção conta 1 falha e as outras séries seguem.
4. ⬜ **Última data carregada a partir da nuvem** (GCS ou BigQuery [CONFIRMAR]).
   Teste: com objetos simulados, a partição de hoje é ignorada, como no local.
5. ⬜ **Verificação manual:** rodar contra o bucket real e listar com `gcloud storage ls`.
6. ⬜ **`load_bq.py`:** carregar o NDJSON do dia na tabela bronze [CONFIRMAR nome], particionada
   por `ingestion_date`, de forma idempotente (WRITE_TRUNCATE na partição ou MERGE [CONFIRMAR]).
   Teste: o job de carga recebe o URI, o schema e a partição certos (cliente com mock).
7. ⬜ **Ligar o `load_bq` ao `main.py`** depois do upload.
   Teste: rodar duas vezes no mesmo dia não duplica linhas (verificação com consulta no BigQuery).
8. ⬜ **Atualizar o README** (estrutura, comandos, decisões da Fase 2).

## Fase 3: dbt ⬜

1. ⬜ Criar o projeto em `transform/` com o perfil do BigQuery. Verificação: `dbt debug`.
2. ⬜ Declarar a fonte bronze (`sources.yml`) com teste de frescor.
3. ⬜ Modelo de staging (silver): tipar `data` como DATE e `valor` como NUMERIC, deduplicar
   por série e data. Testes: `not_null`, `unique` na combinação série + data.
4. ⬜ Marts (gold): [CONFIRMAR quais métricas, por exemplo juro real, variação em 12 meses].
5. ⬜ Gerar a documentação (`dbt docs generate`).
6. ⬜ Rodar `dbt build` no CI [CONFIRMAR se o CI terá credenciais do GCP].

## Fase 4: Execução diária na nuvem ⬜

1. ⬜ `Dockerfile` da ingestão. Verificação: `docker build` e `docker run` locais.
2. ⬜ Imagem no Artifact Registry.
3. ⬜ Cloud Run Job com conta de serviço de privilégio mínimo.
4. ⬜ Cloud Scheduler diário [CONFIRMAR horário e fuso].
5. ⬜ Decidir onde o dbt roda na nuvem [CONFIRMAR: mesmo job, outro job ou CI].
6. ⬜ Alerta de falha da execução [CONFIRMAR canal].

## Fase 5: Terraform e deploy ⬜

1. ⬜ Criar `infra/` com o provider e o backend do estado [CONFIRMAR onde fica o estado].
2. ⬜ Importar os recursos criados à mão (bucket, dataset) [CONFIRMAR importar ou recriar].
3. ⬜ Declarar Cloud Run, Scheduler, Artifact Registry e contas de serviço.
4. ⬜ Workflow de deploy no GitHub Actions com Workload Identity Federation [CONFIRMAR].
5. ⬜ `terraform plan` em PR e `apply` no merge [CONFIRMAR].

## Fase 6: Dashboard e portfólio ⬜

1. ⬜ Dashboard no Looker Studio ligado à camada gold.
2. ⬜ README de portfólio: diagrama, decisões, custos e prints.

## Débitos técnicos conhecidos

Encontrados na análise do código; ainda não corrigidos.

- `load_gcs.py` não é chamado por ninguém.
- O bruto local é uma lista JSON e o do GCS é NDJSON; a função `salvar_bruto` existe nos dois
  formatos com nomes parecidos.
- `ultima_data_carregada` só lê o disco local; num container efêmero, toda execução faria a carga
  histórica completa.
- O `executar` só captura `ExtractError`. Um arquivo local corrompido ou um erro de disco derruba
  a execução inteira, em vez de falhar só aquela série. Não há teste desse caso.
- Os testes de `local_store` estão em `test_main.py`; não existe `test_local_store.py`.
- `Serie.periodicidade` não é usada pelo código.
- `.github/scripts/gemini_review.py` não tem testes e não passa pelo `mypy` do CI.
- O modelo padrão do Gemini está fixo no script.
- O gatilho `@gemini-cli /review` mantém o nome da primeira versão, que usava o Gemini CLI.
- `commits.yml` não termina com quebra de linha.
- O README está desatualizado: a estrutura não mostra `commits.yml`, `gemini-review.yml` nem o
  script, e os comandos (`source`, `&&`) não funcionam no PowerShell 5.1.
- `ruff` e `mypy` não têm limite superior de versão; uma versão nova pode quebrar o CI.
- `date.today()` usa o fuso da máquina; no Cloud Run (UTC), a `ingestion_date` pode cair no dia
  seguinte ao do Brasil.
