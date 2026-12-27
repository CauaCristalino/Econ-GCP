{% docs __overview__ %}

# Econ-GCP: indicadores econômicos do BCB

Transformações dbt do pipeline que busca séries da API SGS do Banco Central e as carrega no
BigQuery.

| Camada | Dataset | O que tem |
| --- | --- | --- |
| Bronze | `bronze` | `bcb_series_raw`: o dado bruto, com `data` e `valor` como texto, uma partição por dia de ingestão |
| Silver | `silver` | `stg_bcb_series`: um registro por série e data, tipado e sem duplicatas |
| Gold | `gold` | `mart_indicadores_mensais`: um mês por linha, com Selic, IPCA, IGP-M, juro real e dólar |

Séries usadas (códigos do SGS): 432 (Selic meta), 433 (IPCA), 189 (IGP-M) e 1 (dólar comercial
de venda).

O código e as decisões estão no repositório, em `README.md`, `docs/ARCHITECTURE.md` e `docs/OPERACAO.md`.

{% enddocs %}
