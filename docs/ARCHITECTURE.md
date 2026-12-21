# Arquitetura: Econ-GCP

Descreve como o código está hoje (branch `main`), não como deveria estar.
Itens marcados com **[CONFIRMAR]** não podem ser deduzidos do repositório.

## 1. Visão geral

```text
API SGS (BCB)
    │  HTTPS, JSON, janelas de até 3650 dias
    ▼
ingestion/src/extract.py   ── retry, validação, deduplicação
    │
    ├──► local_store.py ──► data/raw/bcb/serie=<c>/ingestion_date=<d>/dados.json   (ligado hoje)
    │
    └──► load_gcs.py ─────► gs://<bucket>/bcb/serie=<c>/ingestion_date=<d>/dados.json  (pronto, NÃO ligado)
                                  │
                                  ▼
                        BigQuery bronze → silver → gold (dbt)        (planejado)
                                  │
                                  ▼
                           Looker Studio                              (planejado)
```

A execução diária planejada é um Cloud Run Job disparado pelo Cloud Scheduler (README, Fase 4).
Hoje a ingestão só roda localmente, pela linha de comando.

## 2. Stack real

| Camada | Tecnologia | Onde está definida |
| --- | --- | --- |
| Linguagem | Python 3.12 | `pyproject.toml`, `ci.yml` |
| HTTP | `requests` (>=2.32,<3) | `ingestion/requirements.txt` |
| Cloud Storage | `google-cloud-storage` (>=2.18,<4) | `ingestion/requirements.txt` |
| Testes | `pytest` (>=8,<9), `responses` (>=0.25,<1), `unittest.mock` | `requirements-dev.txt` |
| Lint e formatação | `ruff` (>=0.6), regras E, F, I, UP, B, linha de 100 | `pyproject.toml` |
| Tipos | `mypy` (>=1.11) em modo `strict`, `types-requests` | `pyproject.toml` |
| CI | GitHub Actions (3 workflows) | `.github/workflows/` |
| Revisão por IA | API REST do Gemini, só com a biblioteca padrão | `.github/scripts/gemini_review.py` |
| Warehouse, transformação, IaC, orquestração | BigQuery, dbt, Terraform, Cloud Run e Scheduler | só no README (planejado) |

## 3. Estrutura de pastas atual

```text
.
├── .github/
│   ├── scripts/
│   │   └── gemini_review.py      # chama a API do Gemini com o diff do PR
│   └── workflows/
│       ├── ci.yml                # job "qualidade": ruff, ruff format, mypy, pytest
│       ├── commits.yml           # job "conventional-commits"
│       └── gemini-review.yml     # job "review": revisão por IA (consultiva)
├── ingestion/
│   ├── src/
│   │   ├── __init__.py
│   │   ├── config.py             # séries, URL da API, janela, timeout, retry
│   │   ├── extract.py            # chamadas à API, retry, validação, deduplicação
│   │   ├── load_gcs.py           # envio ao Cloud Storage em NDJSON
│   │   ├── local_store.py        # gravação local e cálculo da última data carregada
│   │   ├── logging_config.py     # formatter JSON
│   │   └── main.py               # ponto de entrada (argparse)
│   ├── tests/
│   │   ├── __init__.py
│   │   ├── test_extract.py       # 18 testes (com o caso parametrizado expandido)
│   │   ├── test_load_gcs.py      # 4 testes
│   │   └── test_main.py          # 5 testes (inclui os de local_store)
│   ├── requirements.txt
│   └── requirements-dev.txt
├── docs/                         # PRD, arquitetura e plano
├── .gitignore
├── CLAUDE.md
├── pyproject.toml                # configuração do ruff, pytest e mypy
└── README.md
```

As pastas `transform/` (dbt) e `infra/` (Terraform) ainda não existem; o `.gitignore` já tem regras
para elas.

## 4. Modelo de dados

### 4.1 Configuração (`config.py`)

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

### 4.2 Registro bruto (`extract.py`)

```python
class Registro(TypedDict):
    data: str  # "dd/MM/aaaa", como a API devolve
    valor: str  # texto, como a API devolve
```

### 4.3 Formatos gravados

| Destino | Formato | Exemplo do conteúdo |
| --- | --- | --- |
| Local (`local_store.py`) | Uma lista JSON | `[{"data": "01/05/2024", "valor": "0.46"}]` |
| GCS (`load_gcs.py`) | NDJSON, `application/x-ndjson` | `{"codigo_serie": 433, "data": "01/05/2024", "valor": "0.46"}\n` |

Os dois usam o mesmo caminho particionado no estilo Hive:

```text
bcb/serie=<codigo>/ingestion_date=AAAA-MM-DD/dados.json
```

`ingestion_date` é a data da execução (`date.today()`), não a data do dado.
Sem registros, nada é gravado no disco local (`main.py` só grava se houver registros).
No GCS, `para_ndjson` devolve texto vazio para uma lista vazia.

### 4.4 Camadas no BigQuery (planejado)

| Camada | Tabela | Situação |
| --- | --- | --- |
| bronze | [CONFIRMAR] nome; particionada por `ingestion_date` [CONFIRMAR] | dataset criado fora do código; tabela não existe |
| silver | [CONFIRMAR] | não existe |
| gold | [CONFIRMAR] | não existe |

## 5. Integrações

### 5.1 API SGS do Banco Central

- URL: `https://api.bcb.gov.br/dados/serie/bcdata.sgs.{codigo}/dados`, pública e sem chave.
- Parâmetros: `formato=json`, `dataInicial` e `dataFinal` em `dd/MM/aaaa`.
- Timeout de 90s por requisição.
- Tratamento por status:

| Resposta | Comportamento |
| --- | --- |
| 200 | valida o corpo e devolve os registros |
| 404 | registra aviso "sem dados no período" e devolve lista vazia (comportamento real da API: [CONFIRMAR]) |
| 429, 500, 502, 503, 504, timeout, erro de conexão | nova tentativa com backoff |
| outro status | `ExtractError` na hora |

### 5.2 Google Cloud Storage

- Cliente `storage.Client` recebido por parâmetro em `salvar_bruto_gcs`, que usa `upload_from_string`.
- Autenticação: Application Default Credentials (implícita no `storage.Client()`; ainda não é
  instanciado no código).
- O nome do bucket não aparece no código; ainda não há variável de ambiente nem argumento para
  ele. [CONFIRMAR] como vai ser configurado.

### 5.3 GitHub Actions

| Workflow | Job | Gatilho | Papel |
| --- | --- | --- | --- |
| `ci.yml` | `qualidade` | todo `pull_request` e push no `main` | check obrigatório |
| `commits.yml` | `conventional-commits` | todo `pull_request` | check obrigatório |
| `gemini-review.yml` | `review` | PR aberto, reaberto ou pronto para revisão (não rascunho, não fork); comentário que começa com `@gemini-cli /review` de OWNER, MEMBER ou COLLABORATOR | consultivo |

O `main` é protegido por um ruleset (fora do repositório) que exige PR e os checks `qualidade`
e `conventional-commits`.

### 5.4 API do Gemini

- `POST https://generativelanguage.googleapis.com/v1beta/models/{modelo}:generateContent`.
- Chave no secret `GEMINI_API_KEY`. Modelo pela variável `GEMINI_MODEL`, com padrão fixo no script.
- Diff cortado em 300.000 caracteres; 4 tentativas com esperas de 15s, 30s e 60s; timeout de 180s.

### 5.5 Recursos no GCP criados fora do código

Não estão versionados (ainda não há Terraform). Segundo o histórico do projeto:

- Projeto `br-econ-pipeline`, com alerta de orçamento.
- Bucket `br-econ-pipeline-raw` em `us-central1`.
- Dataset `bronze` em `us-central1`.

[CONFIRMAR] se esses nomes e configurações são os definitivos.

## 6. Padrões que o código segue

- **Português do Brasil** em nomes de funções, variáveis, docstrings, comentários e mensagens de log.
- **Tipagem completa** em todas as funções, verificada com `mypy --strict`. Usa `TypedDict`,
  `dataclass(frozen=True)`, `X | None` e `collections.abc.Callable`.
- **Dependências injetadas** para facilitar o teste: a `requests.Session`, o `storage.Client`,
  a função `sleep`, a data `hoje` e a pasta `raiz` chegam por parâmetro.
- **Constantes centralizadas** em `config.py` e acessadas como `config.X` (os testes também
  montam as URLs esperadas a partir de `config.URL_API_SGS`).
- **Funções pequenas e puras** onde possível (`gerar_janelas`, `calcular_inicio`, `caminho_objeto`,
  `para_ndjson`); E/S isolada nas bordas.
- **Funções privadas** com prefixo `_` (`_validar_corpo`, `_filtrar_e_deduplicar`).
- **Exceção de domínio** (`ExtractError`) para erros esperados; o `main` captura só ela.
- **Logs estruturados:** mensagem curta em minúsculas e contexto no `extra=` (por exemplo,
  `extra={"serie": codigo}`).
- **Docstrings que explicam o porquê** (o motivo da regra), não só o quê.
- **Testes:** nome `test_<funcao>_<comportamento_esperado>`, funções soltas, HTTP simulado com
  `responses`, cliente do GCS com `MagicMock`, disco com `tmp_path`, espera do retry com um
  `SleepFalso` que só registra os segundos, casos de entrada com `pytest.mark.parametrize`.
- **Imports absolutos** a partir do pacote `src` (`from src.extract import ...`).

## 7. Decisões técnicas deduzidas

| Decisão | Motivo registrado no código ou README |
| --- | --- |
| Janelas de 3650 dias | a API limita séries diárias a 10 anos por pedido |
| Timeout de 90s | a carga histórica pode levar mais de 30s por janela |
| Retry só em falhas passageiras | repetir um 400 não resolve |
| Ignorar a partição de hoje ao buscar a última data | rodar de novo no mesmo dia sobrescreve, sem duplicar |
| Deduplicar por data, mantendo o último registro | a API repete o mês na emenda das janelas mensais |
| Bruto como texto, sem tipar | a tipagem fica no dbt; o original pode ser reprocessado |
| NDJSON no lake com `codigo_serie` por linha | o BigQuery não carrega lista JSON; o arquivo sozinho não diz a série |
| Layout Hive (`chave=valor`) | particionamento legível e compatível com carga externa |
| Logs em JSON com `severity` | formato que o Cloud Logging entende |
| Falha isolada por série com código de saída 1 | uma série fora do ar não bloqueia as outras, mas a falha aparece |
| Revisão do Gemini em uma chamada só | cota gratuita contada por requisição |
| Região `us-central1` | o Always Free do Cloud Storage só cobre armazenamento regional em algumas regiões dos EUA |
