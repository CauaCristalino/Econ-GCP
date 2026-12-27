"""Ponto de entrada da ingestão: python -m src.main (a partir da pasta ingestion/)."""

import argparse
import logging
import os
import sys
from datetime import date
from pathlib import Path

import requests
from google.api_core.exceptions import GoogleAPIError
from google.cloud import storage

from src import config
from src.extract import ExtractError, Registro, extrair_serie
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
) -> int:
    """Extrai cada série e grava o bruto. Devolve quantas séries falharam."""
    falhas = 0
    with requests.Session() as session:
        for serie in series:
            try:
                ultima = ultima_data_carregada(raiz, serie.codigo, antes_de=hoje)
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
    return falhas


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
        "sem ele, grava só no disco local",
    )
    return parser.parse_args(argv)


def main() -> int:
    args = ler_argumentos()
    configurar_logging()
    # O cliente só é criado com bucket: sem ele, a ingestão não precisa de credenciais do GCP.
    gcs = DestinoGcs(storage.Client(), args.bucket) if args.bucket else None
    falhas = executar(args.saida, date.today(), gcs=gcs)
    return 1 if falhas else 0


if __name__ == "__main__":
    sys.exit(main())
