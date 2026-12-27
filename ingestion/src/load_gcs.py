"""Envio do dado bruto para o data lake no Cloud Storage, em NDJSON.

O BigQuery não carrega uma lista JSON (`[{...}, {...}]`); ele espera JSON delimitado
por nova linha: um objeto por linha. Cada linha leva o código da série, porque o
arquivo sozinho não diria de qual série é. `data` e `valor` continuam como texto,
do jeito que a API devolve; a tipagem acontece no dbt.
"""

import json
from dataclasses import dataclass
from datetime import date

# Import pelo caminho completo: o google-cloud-bigquery publica tipos para o pacote google.cloud,
# e aí o mypy não acharia o storage (que não publica) num `from google.cloud import storage`.
import google.cloud.storage as storage

from src.extract import Registro

CONTENT_TYPE_NDJSON = "application/x-ndjson"


@dataclass(frozen=True)
class DestinoGcs:
    """Para onde o bruto vai no Cloud Storage.

    Cliente e bucket andam juntos: um sem o outro não serve para nada, então não
    existe meio-termo em que só um deles foi informado.
    """

    cliente: storage.Client
    bucket: str


def caminho_objeto(codigo: int, ingestion_date: date) -> str:
    """Caminho do objeto no bucket, no mesmo layout particionado do armazenamento local."""
    return f"bcb/serie={codigo}/ingestion_date={ingestion_date.isoformat()}/dados.json"


def para_ndjson(codigo: int, registros: list[Registro]) -> str:
    """Uma linha JSON por registro, com o código da série em cada linha.

    Sem registros, devolve texto vazio: um arquivo com uma linha em branco poderia
    virar uma linha vazia na carga.
    """
    linhas = (
        json.dumps(
            {"codigo_serie": codigo, "data": registro["data"], "valor": registro["valor"]},
            ensure_ascii=False,
        )
        for registro in registros
    )
    return "".join(f"{linha}\n" for linha in linhas)


def salvar_bruto_gcs(
    cliente: storage.Client,
    bucket: str,
    codigo: int,
    ingestion_date: date,
    registros: list[Registro],
) -> str:
    """Grava (ou sobrescreve) o objeto do dia e devolve o URI gs://.

    Sobrescrever o mesmo objeto é o que torna a carga idempotente: rodar duas vezes
    no mesmo dia deixa um único arquivo por série e data. Falhas passageiras de rede
    já são repetidas pela própria biblioteca (retry padrão do upload_from_string).
    """
    caminho = caminho_objeto(codigo, ingestion_date)
    objeto = cliente.bucket(bucket).blob(caminho)
    objeto.upload_from_string(para_ndjson(codigo, registros), content_type=CONTENT_TYPE_NDJSON)
    return f"gs://{bucket}/{caminho}"
