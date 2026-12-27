# Arquitetura: Econ-GCP

Como o código funciona hoje. A estrutura de pastas, os comandos e as principais decisões
estão no [README](../README.md); este documento cobre o que fica por trás deles.

## 1. Fluxo

```text
API SGS (BCB)
    │  HTTPS, JSON, janelas de até 3650 dias
    ▼
extract.py ── retry, validação do corpo, deduplicação por data
    │
    ▼
main.py
    ├── 1º load_gcs.py ────► gs://<bucket>/bcb/serie=<c>/ingestion_date=<d>/dados.json  (com bucket)
    │
    └── 2º local_store.py ─► data/raw/bcb/serie=<c>/ingestion_date=<d>/dados.json      (sempre)
                                  │
                                  ▼
                        BigQuery bronze → silver → gold (dbt)          (planejado)
                                  │
                                  ▼
                           Looker Studio                                (planejado)
```

Hoje a ingestão roda localmente pela linha de comando. A execução diária planejada é um
Cloud Run Job disparado pelo Cloud Scheduler.

## 2. Stack

| Uso | Tecnologia |
| --- | --- |
| Linguagem | Python 3.12 |
| HTTP | `requests` |
| Cloud Storage | `google-cloud-storage` |
| Testes | `pytest`, `responses`, `unittest.mock` |
| Qualidade | `ruff` (lint e formatação), `mypy --strict` |
| CI | GitHub Actions |
| Planejado | BigQuery, dbt, Cloud Run, Cloud Scheduler, Terraform, Looker Studio |

As versões estão em `ingestion/requirements*.txt` e a configuração das ferramentas, no `pyproject.toml`.

## 3. Modelo de dados

### Séries (`config.py`)

```python
@dataclass(frozen=True)
class Serie:
    codigo: int  # código no SGS
    nome: str  # ex.: "selic_meta"
    periodicidade: str  # "diaria" ou "mensal" (não é usada pelo código hoje)
```

| codigo | nome | periodicidade |
| --- | --- | --- |
| 432 | `selic_meta` | diaria |
| 433 | `ipca_mensal` | mensal |
| 1 | `dolar_comercial_venda` | diaria |
| 189 | `igpm_mensal` | mensal |

### Registro bruto (`extract.py`)

```python
class Registro(TypedDict):
    data: str  # "dd/MM/aaaa", como a API devolve
    valor: str  # texto, como a API devolve
```

### Arquivos gravados

| Destino | Formato | Exemplo |
| --- | --- | --- |
| Local | Lista JSON | `[{"data": "01/05/2024", "valor": "0.46"}]` |
| GCS | NDJSON (`application/x-ndjson`) | `{"codigo_serie": 433, "data": "01/05/2024", "valor": "0.46"}` |

Os dois usam o caminho `bcb/serie=<codigo>/ingestion_date=AAAA-MM-DD/dados.json`.
`ingestion_date` é a data da execução (`date.today()`), não a data do dado.
Séries sem registros novos não geram arquivo local.

### BigQuery

Só o dataset `bronze` existe, criado no console. As tabelas das camadas bronze, silver e gold
entram nas Fases 2 e 3 (ver [PLAN](PLAN.md)).

## 4. Integrações

### API SGS do Banco Central

- `GET https://api.bcb.gov.br/dados/serie/bcdata.sgs.{codigo}/dados`, pública e sem chave.
- Parâmetros: `formato=json`, `dataInicial` e `dataFinal` em `dd/MM/aaaa`.
- Timeout de 90s: uma janela de 10 anos de dados diários pode levar mais de 30s.

| Resposta | Comportamento |
| --- | --- |
| 200 | valida o corpo (lista de objetos com `data` e `valor`) e devolve os registros |
| 404 | registra o aviso "sem dados no período" e devolve lista vazia |
| 429, 5xx, timeout, erro de conexão | nova tentativa após 2s, 4s e 8s (até 4 tentativas) |
| outro status | `ExtractError` na hora |

Nas séries mensais, a API devolve o mês em que cai a data inicial da janela, então o mesmo mês
vinha nas duas pontas de uma emenda. `_filtrar_e_deduplicar` mantém um registro por data (o
último), só dentro do período pedido.

### Google Cloud Storage

- `salvar_bruto_gcs` recebe o `storage.Client` por parâmetro e usa `upload_from_string`, que
  já repete falhas passageiras de rede.
- Autenticação por Application Default Credentials.
- O bucket vem da opção `--bucket` ou da variável de ambiente `BUCKET_RAW`. Sem nenhum dos dois,
  o `main()` nem cria o cliente, e a ingestão grava só no disco local.
- O `main()` monta um `DestinoGcs` (cliente e bucket juntos) e o repassa ao `executar`.
- O upload vem antes da gravação local. Como a "última data carregada" é lida do disco, um upload
  que falha não deixa arquivo local, e a próxima execução pede o mesmo período de novo.
- Uma falha de gravação (`GoogleAPIError` ou `OSError`) conta como falha só daquela série.
- Recursos criados no console, ainda fora do Terraform: projeto `br-econ-pipeline`, bucket
  `br-econ-pipeline-raw` e dataset `bronze`, todos em `us-central1`.

### GitHub Actions

| Workflow | Job | Gatilho | Papel |
| --- | --- | --- | --- |
| `ci.yml` | `qualidade` | todo PR e push no `main` | obrigatório |
| `commits.yml` | `conventional-commits` | todo PR | obrigatório |
| `gemini-review.yml` | `review` | PR aberto ou pronto para revisão; comentário `@gemini-cli /review` de quem tem acesso de escrita | consultivo |

A revisão do Gemini usa uma única chamada à API por PR, para caber na cota gratuita, que é
contada por requisição. A chave fica no secret `GEMINI_API_KEY` e o modelo, na variável
`GEMINI_MODEL`.

## 5. Padrões do código

- **pt-BR** em nomes, docstrings, comentários e logs.
- **Tipagem completa**, aprovada no `mypy --strict` (`TypedDict`, `dataclass(frozen=True)`, `X | None`).
- **Dependências injetadas:** a sessão HTTP, o cliente do GCS, o `sleep`, a data de hoje e a
  pasta raiz chegam por parâmetro, para os testes não tocarem na rede, no disco real nem na nuvem.
- **Constantes em `config.py`**, lidas como `config.X`.
- **Funções pequenas e puras** onde possível; E/S nas bordas; funções internas com `_`.
- **Exceção de domínio** (`ExtractError`) para erros esperados na extração. O `executar` captura
  ela e as falhas de gravação, para cada série falhar sozinha.
- **Logs em JSON** com `severity` e `message` (formato do Cloud Logging) e contexto em `extra=`.
- **Docstrings explicam o porquê** da regra.
- **Testes:** `test_<funcao>_<comportamento>`, funções soltas, HTTP com `responses`, GCS com
  `MagicMock`, disco com `tmp_path`, retry com um `SleepFalso` e entradas com `parametrize`.
