"""Envio do dado bruto para o data lake no Cloud Storage, em NDJSON.

O BigQuery não carrega uma lista JSON (`[{...}, {...}]`); ele espera JSON delimitado
por nova linha: um objeto por linha. Cada linha leva o código da série, porque o
arquivo sozinho não diria de qual série é. `data` e `valor` continuam como texto,
do jeito que a API devolve; a tipagem acontece no dbt.
"""

import json
from datetime import date

from google.cloud import storage

from src.extract import Registro

CONTENT_TYPE_NDJSON = "application/x-ndjson"


def caminho_objeto(codigo: int, ingestion_date: date) -> str:
    """Caminho do objeto no bucket, no mesmo layout particionado do armazenamento local."""
    return f"bcb/serie={codigo}/ingestion_date={ingestion_date.isoformat()}/dados.json"


def para_ndjson(codigo: int, registros: list[Registro]) -> str:
    """Uma linha JSON por registro, com o código da série em cada linha."""
    linhas = (
        json.dumps(
            {"codigo_serie": codigo, "data": registro["data"], "valor": registro["valor"]},
            ensure_ascii=False,
        )
        for registro in registros
    )
    return "\n".join(linhas) + "\n"


def salvar_bruto_gcs(
    cliente: storage.Client,
    bucket: str,
    codigo: int,
    ingestion_date: date,
    registros: list[Registro],
) -> str:
    """Grava (ou sobrescreve) o objeto do dia e devolve o URI gs://.

    Sobrescrever o mesmo objeto é o que torna a carga idempotente: rodar duas vezes
    no mesmo dia deixa um único arquivo por série e data.
    """
    caminho = caminho_objeto(codigo, ingestion_date)
    objeto = cliente.bucket(bucket).blob(caminho)
    objeto.upload_from_string(para_ndjson(codigo, registros), content_type=CONTENT_TYPE_NDJSON)
    return f"gs://{bucket}/{caminho}"
