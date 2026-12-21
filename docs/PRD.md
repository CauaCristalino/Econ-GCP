# PRD: Econ-GCP

Documento de produto do pipeline de indicadores econômicos do Brasil. Ele descreve o que o
projeto resolve, o que já existe e o que falta. Itens marcados com **[CONFIRMAR]** ainda
precisam de uma decisão do dono do projeto.

## 1. Problema

Indicadores como a Selic, o IPCA, o dólar e o IGP-M são publicados pelo Banco Central na API SGS,
mas ali cada série é consultada à mão, uma de cada vez. Também há limites: as séries diárias
só aceitam pedidos de até 10 anos, e a API às vezes demora mais de 30s ou falha temporariamente.
Não existe uma base histórica consolidada, atualizada sozinha e pronta para análise.

## 2. Objetivo

Construir um **pipeline batch diário** que:

1. extrai as séries do BCB de forma incremental e idempotente;
2. guarda o dado bruto em um data lake no Cloud Storage;
3. modela o dado no BigQuery em camadas bronze, silver e gold com dbt;
4. alimenta um dashboard no Looker Studio;
5. roda só no **nível gratuito permanente (Always Free)** do Google Cloud.

O README também prevê um "README de portfólio" na Fase 6. Portanto, o projeto serve ainda para
demonstrar práticas de engenharia de dados (testes, CI, IaC, orquestração).
Se esse é um objetivo formal: [CONFIRMAR].

## 3. Usuários

| Usuário | Uso | Status |
| --- | --- | --- |
| Dono do projeto (engenheiro de dados) | Opera, evolui e mantém o pipeline | Certo pelo repositório |
| Quem consulta o dashboard no Looker Studio | Acompanha a evolução dos indicadores | [CONFIRMAR] quem é esse público |
| Recrutadores e avaliadores técnicos | Leem o README e o código como portfólio | [CONFIRMAR] |

## 4. Funcionalidades

### 4.1 Já existentes ✅

- ✅ **Extração das 4 séries** do SGS: Selic meta (432), IPCA (433), dólar comercial venda (1)
  e IGP-M (189), definidas em `ingestion/src/config.py`.
- ✅ **Carga histórica** desde 01/01/2000, dividida em janelas de até 3650 dias.
- ✅ **Carga incremental:** pede só do dia seguinte ao último dado já carregado até hoje.
- ✅ **Idempotência:** a partição do dia é ignorada no cálculo da última data, e rodar de novo
  sobrescreve a mesma partição.
- ✅ **Retry com backoff exponencial** (2s, 4s, 8s; até 4 tentativas) só para 429, 5xx,
  timeout e erro de conexão. 404 vira "sem dados"; outros erros 4xx falham na hora.
- ✅ **Validação do corpo da resposta** (precisa ser uma lista de objetos com `data` e `valor`).
- ✅ **Deduplicação por data** e filtro pelo período pedido, para não repetir o mês na emenda
  das janelas das séries mensais.
- ✅ **Falha isolada por série:** uma série com erro não impede as outras, e o processo sai
  com código 1.
- ✅ **Gravação local** do bruto em `data/raw/bcb/serie=<codigo>/ingestion_date=AAAA-MM-DD/dados.json`.
- ✅ **Logs estruturados em JSON** no formato do Cloud Logging (`severity`, `message`).
- ✅ **Módulo de envio ao Cloud Storage em NDJSON** (`load_gcs.py`), testado com mock.
  Ainda não é chamado pelo ponto de entrada (ver 4.2).
- ✅ **CI de qualidade** em todo PR: ruff (lint e formatação), mypy estrito e pytest.
- ✅ **Validação de Conventional Commits** em todo PR.
- ✅ **Revisão automática de PR por IA** (API do Gemini), consultiva.

### 4.2 Planejadas ou incompletas

| Funcionalidade | Situação | Evidência no repositório |
| --- | --- | --- |
| Ligar o `load_gcs` ao `main.py` (gravar no bucket) | 🔄 código pronto, não ligado | `main.py` só importa `local_store` |
| Calcular a "última data carregada" a partir da nuvem | ⬜ não iniciado | `ultima_data_carregada` lê só o disco local |
| Carga na camada bronze do BigQuery | ⬜ não iniciado | README, Fase 2 "em andamento"; não há `load_bq.py` |
| dbt: staging, marts, testes e docs | ⬜ não iniciado | README, Fase 3; `.gitignore` já tem `transform/` |
| Container, Cloud Run Job e Cloud Scheduler | ⬜ não iniciado | README, Fase 4; não há `Dockerfile` |
| Terraform | ⬜ não iniciado | README, Fase 5; `.gitignore` já tem regras de Terraform |
| GitHub Actions de deploy | ⬜ não iniciado | README, Fase 5; só existem workflows de qualidade |
| Dashboard no Looker Studio | ⬜ não iniciado | README, Fase 6 |
| README de portfólio | ⬜ não iniciado | README, Fase 6 |

## 5. Fora do escopo

Deduzido do README e das decisões já registradas:

- **Tempo real ou streaming:** o pipeline é batch diário.
- **Serviços pagos:** tudo precisa caber no Always Free do GCP.
- **Transformação na ingestão:** o bruto fica como texto, do jeito que a API devolve;
  a tipagem acontece no dbt.
- **Fontes além do BCB/SGS:** nenhuma outra fonte aparece no código. Se outras estão
  descartadas ou só adiadas: [CONFIRMAR].

## 6. Perguntas em aberto

1. Quem é o público do dashboard e quais perguntas ele precisa responder? [CONFIRMAR]
2. Haverá outras séries ou fontes (por exemplo, IBGE/SIDRA, CDI, desemprego)? [CONFIRMAR]
3. Em que horário o Cloud Scheduler vai disparar a execução diária, e em qual fuso? [CONFIRMAR]
4. O arquivo local (`local_store`) continua existindo depois que o GCS estiver ligado,
   ou a fonte da verdade passa a ser o bucket? [CONFIRMAR]
5. De onde a "última data carregada" virá na nuvem: listagem do GCS ou consulta ao BigQuery? [CONFIRMAR]
6. Como a camada bronze vai ser carregada de forma idempotente: substituindo a partição
   (WRITE_TRUNCATE) ou com MERGE? [CONFIRMAR]
7. Quais tabelas e métricas a camada gold vai ter? [CONFIRMAR]
8. Os recursos criados à mão no GCP (bucket, dataset, orçamento) vão ser importados para o Terraform
   ou recriados? [CONFIRMAR]
9. Qual é a política de retenção do bruto no bucket? [CONFIRMAR]
