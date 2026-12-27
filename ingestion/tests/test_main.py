import json
from datetime import date
from pathlib import Path
from unittest.mock import MagicMock

import pytest
import responses
from google.api_core.exceptions import BadRequest, ServiceUnavailable

from src import config
from src.config import Serie
from src.load_bq import DestinoBq
from src.load_gcs import CONTENT_TYPE_NDJSON, DestinoGcs, caminho_objeto
from src.local_store import caminho_particao, salvar_bruto, ultima_data_carregada
from src.main import executar, ler_argumentos

IPCA = Serie(codigo=433, nome="ipca_mensal", periodicidade="mensal")
IGPM = Serie(codigo=189, nome="igpm_mensal", periodicidade="mensal")
URL_433 = config.URL_API_SGS.format(codigo=433)
URL_189 = config.URL_API_SGS.format(codigo=189)


def test_caminho_particao_segue_o_layout_hive(tmp_path: Path) -> None:
    caminho = caminho_particao(tmp_path, 433, date(2024, 6, 15))
    assert caminho == tmp_path / "bcb" / "serie=433" / "ingestion_date=2024-06-15" / "dados.json"


def test_ultima_data_carregada_sem_arquivos_e_none(tmp_path: Path) -> None:
    assert ultima_data_carregada(tmp_path, 433, antes_de=date(2024, 6, 15)) is None


def test_ultima_data_carregada_ignora_a_particao_de_hoje(tmp_path: Path) -> None:
    salvar_bruto(tmp_path, 433, date(2024, 6, 14), [{"data": "01/05/2024", "valor": "0.46"}])
    salvar_bruto(tmp_path, 433, date(2024, 6, 15), [{"data": "01/06/2024", "valor": "0.21"}])

    assert ultima_data_carregada(tmp_path, 433, antes_de=date(2024, 6, 15)) == date(2024, 5, 1)
    assert ultima_data_carregada(tmp_path, 433, antes_de=date(2024, 6, 16)) == date(2024, 6, 1)


@responses.activate
def test_executar_duas_vezes_no_mesmo_dia_da_o_mesmo_resultado(tmp_path: Path) -> None:
    salvar_bruto(tmp_path, 433, date(2024, 6, 14), [{"data": "01/05/2024", "valor": "0.46"}])
    responses.get(URL_433, json=[{"data": "01/06/2024", "valor": "0.21"}])
    hoje = date(2024, 6, 15)

    assert executar(tmp_path, hoje, series=(IPCA,)) == 0
    arquivo = caminho_particao(tmp_path, 433, hoje)
    primeira = arquivo.read_text(encoding="utf-8")
    assert executar(tmp_path, hoje, series=(IPCA,)) == 0

    assert arquivo.read_text(encoding="utf-8") == primeira
    assert json.loads(primeira) == [{"data": "01/06/2024", "valor": "0.21"}]
    assert responses.calls[1].request.params["dataInicial"] == "02/05/2024"


@responses.activate
def test_executar_falha_em_uma_serie_nao_impede_as_outras(tmp_path: Path) -> None:
    salvar_bruto(tmp_path, 433, date(2024, 6, 14), [{"data": "01/05/2024", "valor": "0.46"}])
    salvar_bruto(tmp_path, 189, date(2024, 6, 14), [{"data": "01/05/2024", "valor": "0.89"}])
    responses.get(URL_433, status=400)
    responses.get(URL_189, json=[{"data": "01/06/2024", "valor": "0.81"}])
    hoje = date(2024, 6, 15)

    assert executar(tmp_path, hoje, series=(IPCA, IGPM)) == 1

    assert not caminho_particao(tmp_path, 433, hoje).exists()
    assert caminho_particao(tmp_path, 189, hoje).exists()


@responses.activate
def test_executar_envia_ao_gcs_so_as_series_com_registros(tmp_path: Path) -> None:
    salvar_bruto(tmp_path, 433, date(2024, 6, 14), [{"data": "01/05/2024", "valor": "0.46"}])
    salvar_bruto(tmp_path, 189, date(2024, 6, 14), [{"data": "01/05/2024", "valor": "0.89"}])
    responses.get(URL_433, json=[{"data": "01/06/2024", "valor": "0.21"}])
    responses.get(URL_189, status=404)
    cliente = MagicMock()
    hoje = date(2024, 6, 15)

    falhas = executar(tmp_path, hoje, series=(IPCA, IGPM), gcs=DestinoGcs(cliente, "meu-bucket"))

    assert falhas == 0
    cliente.bucket.assert_called_once_with("meu-bucket")
    cliente.bucket.return_value.blob.assert_called_once_with(caminho_objeto(433, hoje))
    cliente.bucket.return_value.blob.return_value.upload_from_string.assert_called_once_with(
        '{"codigo_serie": 433, "data": "01/06/2024", "valor": "0.21"}\n',
        content_type=CONTENT_TYPE_NDJSON,
    )
    assert caminho_particao(tmp_path, 433, hoje).exists()
    assert not caminho_particao(tmp_path, 189, hoje).exists()


@responses.activate
def test_executar_falha_no_upload_conta_como_falha_e_nao_grava_local(tmp_path: Path) -> None:
    salvar_bruto(tmp_path, 433, date(2024, 6, 14), [{"data": "01/05/2024", "valor": "0.46"}])
    salvar_bruto(tmp_path, 189, date(2024, 6, 14), [{"data": "01/05/2024", "valor": "0.89"}])
    responses.get(URL_433, json=[{"data": "01/06/2024", "valor": "0.21"}])
    responses.get(URL_189, json=[{"data": "01/06/2024", "valor": "0.81"}])
    cliente = MagicMock()
    upload = cliente.bucket.return_value.blob.return_value.upload_from_string
    upload.side_effect = [ServiceUnavailable("fora do ar"), None]
    hoje = date(2024, 6, 15)

    falhas = executar(tmp_path, hoje, series=(IPCA, IGPM), gcs=DestinoGcs(cliente, "meu-bucket"))

    assert falhas == 1
    assert upload.call_count == 2
    # Sem o arquivo local, a próxima execução pede o mesmo período de novo.
    assert not caminho_particao(tmp_path, 433, hoje).exists()
    assert ultima_data_carregada(tmp_path, 433, antes_de=date(2024, 6, 16)) == date(2024, 5, 1)
    assert caminho_particao(tmp_path, 189, hoje).exists()


def test_ler_argumentos_sem_bucket_grava_so_local(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(config.VARIAVEL_BUCKET, raising=False)
    assert ler_argumentos([]).bucket is None


def test_ler_argumentos_usa_o_bucket_da_variavel_de_ambiente(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv(config.VARIAVEL_BUCKET, "bucket-da-variavel")
    assert ler_argumentos([]).bucket == "bucket-da-variavel"


def test_ler_argumentos_opcao_bucket_tem_prioridade_sobre_a_variavel(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv(config.VARIAVEL_BUCKET, "bucket-da-variavel")
    assert ler_argumentos(["--bucket", "bucket-da-opcao"]).bucket == "bucket-da-opcao"


def test_ler_argumentos_variavel_vazia_conta_como_ausente(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(config.VARIAVEL_BUCKET, "")
    assert ler_argumentos([]).bucket is None


def _destinos() -> tuple[DestinoGcs, DestinoBq]:
    cliente_bq = MagicMock()
    cliente_bq.project = "projeto-teste"
    cliente_bq.load_table_from_uri.return_value.output_rows = 1
    cliente_bq.query.return_value.result.return_value = []
    return DestinoGcs(MagicMock(), "meu-bucket"), DestinoBq(cliente_bq, "bronze.tabela")


@responses.activate
def test_executar_carrega_a_bronze_uma_vez_depois_dos_uploads(tmp_path: Path) -> None:
    responses.get(URL_433, json=[{"data": "01/06/2024", "valor": "0.21"}])
    responses.get(URL_189, json=[{"data": "01/06/2024", "valor": "0.81"}])
    gcs, bq = _destinos()

    falhas = executar(tmp_path, date(2024, 6, 15), series=(IPCA, IGPM), gcs=gcs, bq=bq)

    assert falhas == 0
    bq.cliente.load_table_from_uri.assert_called_once()
    uri, destino = bq.cliente.load_table_from_uri.call_args.args
    assert uri == "gs://meu-bucket/bcb/serie=*/ingestion_date=2024-06-15/dados.json"
    assert destino == "bronze.tabela$20240615"


@responses.activate
def test_executar_sem_nenhum_upload_nao_carrega_a_bronze(tmp_path: Path) -> None:
    responses.get(URL_433, status=404)
    gcs, bq = _destinos()

    assert executar(tmp_path, date(2024, 6, 15), series=(IPCA,), gcs=gcs, bq=bq) == 0

    bq.cliente.load_table_from_uri.assert_not_called()


@responses.activate
def test_executar_falha_na_bronze_conta_uma_falha_e_mantem_o_bruto(tmp_path: Path) -> None:
    responses.get(URL_433, json=[{"data": "01/06/2024", "valor": "0.21"}])
    gcs, bq = _destinos()
    bq.cliente.load_table_from_uri.return_value.result.side_effect = BadRequest("arquivo inválido")
    hoje = date(2024, 6, 15)

    assert executar(tmp_path, hoje, series=(IPCA,), gcs=gcs, bq=bq) == 1

    assert caminho_particao(tmp_path, 433, hoje).exists()


@responses.activate
def test_executar_com_bigquery_le_a_ultima_data_da_bronze(tmp_path: Path) -> None:
    # O disco local diz junho, mas a bronze só tem até maio: vale a bronze.
    salvar_bruto(tmp_path, 433, date(2024, 6, 14), [{"data": "01/06/2024", "valor": "0.21"}])
    responses.get(URL_433, json=[{"data": "01/06/2024", "valor": "0.21"}])
    gcs, bq = _destinos()
    bq.cliente.query.return_value.result.return_value = [
        {"codigo_serie": 433, "ultima": date(2024, 5, 1)}
    ]

    assert executar(tmp_path, date(2024, 6, 15), series=(IPCA,), gcs=gcs, bq=bq) == 0

    assert responses.calls[0].request.params["dataInicial"] == "02/05/2024"


@responses.activate
def test_executar_serie_ausente_na_bronze_faz_a_carga_historica(tmp_path: Path) -> None:
    responses.get(URL_433, json=[{"data": "01/06/2024", "valor": "0.21"}])
    gcs, bq = _destinos()

    assert executar(tmp_path, date(2024, 6, 15), series=(IPCA,), gcs=gcs, bq=bq) == 0

    assert responses.calls[0].request.params["dataInicial"] == "01/01/2000"


@responses.activate
def test_executar_sem_a_ultima_data_nao_pede_nada_a_api(tmp_path: Path) -> None:
    gcs, bq = _destinos()
    bq.cliente.query.return_value.result.side_effect = BadRequest("consulta inválida")

    assert executar(tmp_path, date(2024, 6, 15), series=(IPCA, IGPM), gcs=gcs, bq=bq) == 1

    assert len(responses.calls) == 0
    gcs.cliente.bucket.assert_not_called()
