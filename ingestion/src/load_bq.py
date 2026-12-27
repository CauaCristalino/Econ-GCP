"""Carga do data lake na camada bronze do BigQuery.

A tabela é particionada por dia de ingestão. Cada execução substitui só a partição
do dia (WRITE_TRUNCATE no decorator `tabela$AAAAMMDD`) com todos os arquivos daquele
dia no bucket: rodar de novo no mesmo dia refaz a partição em vez de duplicar linhas.
A data da partição fica na pseudocoluna `_PARTITIONDATE`; `data` e `valor` continuam
como texto, e a tipagem acontece no dbt.
"""

from dataclasses import dataclass
from datetime import date

from google.cloud import bigquery

ESQUEMA_BRONZE = [
    bigquery.SchemaField("codigo_serie", "INT64", mode="REQUIRED"),
    bigquery.SchemaField("data", "STRING", mode="REQUIRED"),
    bigquery.SchemaField("valor", "STRING", mode="REQUIRED"),
]


@dataclass(frozen=True)
class DestinoBq:
    """Para onde o bruto vai no BigQuery: cliente e tabela ("dataset.tabela")."""

    cliente: bigquery.Client
    tabela: str


def uri_do_dia(bucket: str, ingestion_date: date) -> str:
    """URI com curinga que pega o arquivo de todas as séries gravadas naquele dia."""
    return f"gs://{bucket}/bcb/serie=*/ingestion_date={ingestion_date.isoformat()}/dados.json"


def carregar_bronze(destino: DestinoBq, uri: str, ingestion_date: date) -> int:
    """Substitui a partição do dia pelos arquivos de `uri` e devolve quantas linhas entraram.

    A tabela é criada na primeira vez, se ainda não existir; criar e carregar do GCS
    não é cobrado no BigQuery.
    """
    cliente = destino.cliente
    tabela = bigquery.Table(f"{cliente.project}.{destino.tabela}", schema=ESQUEMA_BRONZE)
    tabela.time_partitioning = bigquery.TimePartitioning(type_=bigquery.TimePartitioningType.DAY)
    cliente.create_table(tabela, exists_ok=True)

    config_carga = bigquery.LoadJobConfig(
        source_format=bigquery.SourceFormat.NEWLINE_DELIMITED_JSON,
        schema=ESQUEMA_BRONZE,
        write_disposition=bigquery.WriteDisposition.WRITE_TRUNCATE,
    )
    particao = f"{destino.tabela}${ingestion_date:%Y%m%d}"
    job = cliente.load_table_from_uri(uri, particao, job_config=config_carga)
    job.result()  # espera o fim do job; lança exceção se a carga falhar
    return int(job.output_rows)
