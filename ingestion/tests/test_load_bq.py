from datetime import date
from unittest.mock import MagicMock

from google.cloud import bigquery

from src.load_bq import ESQUEMA_BRONZE, DestinoBq, carregar_bronze, uri_do_dia


def _cliente_falso(linhas: int = 0) -> MagicMock:
    cliente = MagicMock()
    cliente.project = "projeto-teste"
    cliente.load_table_from_uri.return_value.output_rows = linhas
    return cliente


def test_uri_do_dia_pega_todas_as_series_daquele_dia() -> None:
    uri = uri_do_dia("meu-bucket", date(2026, 12, 26))
    assert uri == "gs://meu-bucket/bcb/serie=*/ingestion_date=2026-12-26/dados.json"


def test_carregar_bronze_cria_a_tabela_particionada_por_dia_se_nao_existir() -> None:
    cliente = _cliente_falso()

    carregar_bronze(DestinoBq(cliente, "bronze.tabela"), "gs://b/x", date(2026, 12, 26))

    tabela = cliente.create_table.call_args.args[0]
    assert tabela.table_id == "tabela"
    assert tabela.project == "projeto-teste"
    assert tabela.dataset_id == "bronze"
    assert tabela.schema == ESQUEMA_BRONZE
    assert tabela.time_partitioning.type_ == bigquery.TimePartitioningType.DAY
    assert tabela.time_partitioning.field is None  # partição pelo dia de ingestão
    assert cliente.create_table.call_args.kwargs == {"exists_ok": True}


def test_carregar_bronze_substitui_so_a_particao_do_dia() -> None:
    cliente = _cliente_falso(linhas=9700)

    linhas = carregar_bronze(DestinoBq(cliente, "bronze.tabela"), "gs://b/x", date(2026, 12, 26))

    assert linhas == 9700
    uri, destino = cliente.load_table_from_uri.call_args.args
    assert uri == "gs://b/x"
    assert destino == "bronze.tabela$20261226"
    config_carga = cliente.load_table_from_uri.call_args.kwargs["job_config"]
    assert config_carga.write_disposition == bigquery.WriteDisposition.WRITE_TRUNCATE
    assert config_carga.source_format == bigquery.SourceFormat.NEWLINE_DELIMITED_JSON
    assert config_carga.schema == ESQUEMA_BRONZE
    cliente.load_table_from_uri.return_value.result.assert_called_once_with()
