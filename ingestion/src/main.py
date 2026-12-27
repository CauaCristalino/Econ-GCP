"""Ponto de entrada da ingestão: python -m src.main (a partir da pasta ingestion/)."""

import argparse
import logging
import os
import sys
from datetime import date
from pathlib import Path

# Import pelo caminho completo: o google-cloud-bigquery publica tipos para o pacote google.cloud,
# e aí o mypy não acharia o storage (que não publica) num `from google.cloud import storage`.
import google.cloud.storage as storage
import requests
from google.api_core.exceptions import GoogleAPIError
from google.cloud import bigquery

from src import config
from src.extract import ExtractError, Registro, extrair_serie
from src.load_bq import DestinoBq, carregar_bronze, ultimas_datas_carregadas, uri_do_dia
from src.load_gcs import DestinoGcs, salvar_bruto_gcs
from src.local_store import salvar_bruto, ultima_data_carregada
from src.logging_config import configurar_logging

logger = logging.getLogger(__name__)


def executar(
    raiz: Path,
    hoje: date,
    series: tuple[config.Serie, ...] = config.SERIES,
    *,
    gcs: DestinoGcs | None = None,
    bq: DestinoBq | None = None,
) -> int:
    """Extrai cada série, grava o bruto e carrega a bronze. Devolve quantas etapas falharam.

    Cada série que falha conta 1, e a carga da bronze que falha conta mais 1.
    Com BigQuery, a última data carregada vem da bronze; sem ele, do disco local.
    """
    ultimas_bq: dict[int, date] | None = None
    if bq is not None:
        try:
            ultimas_bq = ultimas_datas_carregadas(bq, antes_de=hoje)
        except (GoogleAPIError, OSError):
            # Sem saber o que já foi carregado, qualquer pedido seria um chute.
            logger.exception("falha ao consultar a última data", extra={"tabela": bq.tabela})
            return 1

    falhas = 0
    enviadas = 0
    with requests.Session() as session:
        for serie in series:
            try:
                if ultimas_bq is None:
                    ultima = ultima_data_carregada(raiz, serie.codigo, antes_de=hoje)
                else:
                    ultima = ultimas_bq.get(serie.codigo)
                registros = extrair_serie(session, serie, ultima, hoje)
            except ExtractError:
                # Uma série fora do ar não deve impedir as outras de carregar.
                logger.exception("falha ao extrair série", extra={"serie": serie.codigo})
                falhas += 1
                continue
            if not registros:
                continue
            try:
                _gravar(raiz, serie.codigo, hoje, registros, gcs)
            except (GoogleAPIError, OSError):
                # OSError cobre o disco local e os erros de rede do requests.
                logger.exception("falha ao gravar o bruto", extra={"serie": serie.codigo})
                falhas += 1
                continue
            enviadas += 1

    if gcs is not None and bq is not None and enviadas:
        falhas += _carregar_bronze(gcs.bucket, bq, hoje)
    return falhas


def _carregar_bronze(bucket: str, bq: DestinoBq, hoje: date) -> int:
    """Carrega na bronze os arquivos do dia no bucket. Devolve 1 se falhar, 0 se der certo.

    Só roda depois dos uploads, e só se algum deu certo: sem arquivo do dia no bucket,
    o curinga não encontraria nada e a carga falharia. Se ela falhar, o dado continua
    no lake; rodar de novo no mesmo dia refaz o upload e a carga da partição.
    """
    uri = uri_do_dia(bucket, hoje)
    try:
        linhas = carregar_bronze(bq, uri, hoje)
    except (GoogleAPIError, OSError):
        logger.exception("falha ao carregar a bronze", extra={"tabela": bq.tabela, "uri": uri})
        return 1
    logger.info("bronze carregada", extra={"tabela": bq.tabela, "linhas": linhas})
    return 0


def _gravar(
    raiz: Path, codigo: int, hoje: date, registros: list[Registro], gcs: DestinoGcs | None
) -> None:
    """Envia ao bucket primeiro e só depois grava no disco local.

    A "última data carregada" é lida do disco local. Se o disco viesse primeiro e o
    upload falhasse, a próxima execução acharia que o dia já foi carregado e o dado
    nunca chegaria ao bucket. Nessa ordem, o arquivo local só existe depois que o
    upload deu certo, e uma falha faz a próxima execução pedir o mesmo período de novo.
    """
    if gcs is not None:
        uri = salvar_bruto_gcs(gcs.cliente, gcs.bucket, codigo, hoje, registros)
        logger.info("bruto enviado ao gcs", extra={"serie": codigo, "uri": uri})
    caminho = salvar_bruto(raiz, codigo, hoje, registros)
    logger.info("bruto gravado", extra={"serie": codigo, "caminho": str(caminho)})


def ler_argumentos(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Ingestão das séries do BCB (SGS).")
    parser.add_argument("--saida", type=Path, default=Path("data/raw"), help="pasta do dado bruto")
    parser.add_argument(
        "--bucket",
        # Variável vazia conta como ausente, para não tentar enviar a um bucket sem nome.
        default=os.environ.get(config.VARIAVEL_BUCKET) or None,
        help=f"bucket do data lake (padrão: variável {config.VARIAVEL_BUCKET}); "
        f"com ele, também carrega a tabela {config.TABELA_BRONZE}; sem ele, grava só local",
    )
    return parser.parse_args(argv)


def main() -> int:
    args = ler_argumentos()
    configurar_logging()
    gcs: DestinoGcs | None = None
    bq: DestinoBq | None = None
    # Os clientes só são criados com bucket: sem ele, a ingestão não precisa de credenciais.
    if args.bucket:
        gcs = DestinoGcs(storage.Client(), args.bucket)
        bq = DestinoBq(bigquery.Client(), config.TABELA_BRONZE)
    falhas = executar(args.saida, date.today(), gcs=gcs, bq=bq)
    return 1 if falhas else 0


if __name__ == "__main__":
    sys.exit(main())
