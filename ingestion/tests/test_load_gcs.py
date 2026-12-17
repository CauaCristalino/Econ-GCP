import json
from datetime import date
from unittest.mock import MagicMock

from src.extract import Registro
from src.load_gcs import CONTENT_TYPE_NDJSON, caminho_objeto, para_ndjson, salvar_bruto_gcs

REGISTROS: list[Registro] = [
    {"data": "01/01/2000", "valor": "0.62"},
    {"data": "01/02/2000", "valor": "0.13"},
]


def test_caminho_objeto_segue_o_layout_hive() -> None:
    assert (
        caminho_objeto(433, date(2026, 12, 17))
        == "bcb/serie=433/ingestion_date=2026-12-17/dados.json"
    )


def test_para_ndjson_gera_uma_linha_valida_por_registro() -> None:
    conteudo = para_ndjson(433, REGISTROS)

    linhas = conteudo.splitlines()
    assert len(linhas) == 2
    assert [json.loads(linha) for linha in linhas] == [
        {"codigo_serie": 433, "data": "01/01/2000", "valor": "0.62"},
        {"codigo_serie": 433, "data": "01/02/2000", "valor": "0.13"},
    ]
    assert conteudo.endswith("\n")


def test_para_ndjson_sem_registros_gera_so_uma_quebra_de_linha() -> None:
    assert para_ndjson(433, []) == "\n"


def test_salvar_bruto_gcs_envia_ndjson_e_devolve_o_uri() -> None:
    cliente = MagicMock()

    uri = salvar_bruto_gcs(cliente, "meu-bucket", 433, date(2026, 12, 17), REGISTROS)

    caminho = "bcb/serie=433/ingestion_date=2026-12-17/dados.json"
    assert uri == f"gs://meu-bucket/{caminho}"
    cliente.bucket.assert_called_once_with("meu-bucket")
    cliente.bucket.return_value.blob.assert_called_once_with(caminho)
    cliente.bucket.return_value.blob.return_value.upload_from_string.assert_called_once_with(
        para_ndjson(433, REGISTROS), content_type=CONTENT_TYPE_NDJSON
    )
