"""Confere se a ingestão do dia rodou e terminou bem no Cloud Run.

Uso (a partir de ingestion/), com a lista de execuções em JSON na entrada:
    gcloud run jobs executions list --job=ingestao --region=us-central1 --limit=10 --format=json \\
        | python -m src.conferencia

Sai com código 1 se a ingestão de hoje (no fuso do Brasil) falhou, ainda não terminou ou nem
rodou. O workflow dbt-diario roda isto antes do dbt: a falha dele vira o e-mail de aviso do
GitHub, sem nenhum serviço de alerta pago no GCP.
"""

import json
import logging
import re
import sys
from collections.abc import Mapping, Sequence
from datetime import date, datetime
from typing import Any
from zoneinfo import ZoneInfo

from src import config
from src.logging_config import configurar_logging

logger = logging.getLogger(__name__)


def situacao_de_hoje(execucoes: Sequence[Mapping[str, Any]], hoje: date) -> str | None:
    """Devolve o problema da ingestão de hoje, ou None se a execução mais recente do dia deu certo.

    Vale a execução mais recente do dia: se a primeira falhou e alguém rodou de novo com
    sucesso, o dado de hoje está carregado e não há o que avisar.
    """
    fuso = ZoneInfo(config.FUSO_BRASIL)
    do_dia = [e for e in execucoes if _criada_em(e).astimezone(fuso).date() == hoje]
    if not do_dia:
        return f"nenhuma execução da ingestão em {hoje.isoformat()}"
    mais_recente = max(do_dia, key=_criada_em)
    nome = mais_recente.get("metadata", {}).get("name", "?")
    estado = _estado_concluida(mais_recente)
    if estado == "True":
        return None
    if estado == "False":
        return f"a execução {nome} falhou"
    return f"a execução {nome} ainda não terminou"


def _criada_em(execucao: Mapping[str, Any]) -> datetime:
    # O Cloud Run devolve o horário em UTC no formato RFC 3339 (ex.: 2026-12-27T12:00:41.123Z).
    # A fração pode vir com até 9 dígitos, e o datetime só guarda 6.
    texto = str(execucao["metadata"]["creationTimestamp"]).replace("Z", "+00:00")
    return datetime.fromisoformat(re.sub(r"(\.\d{6})\d+", r"\1", texto))


def _estado_concluida(execucao: Mapping[str, Any]) -> str:
    """Estado da condição "Completed": "True" (deu certo), "False" (falhou) ou "Unknown"."""
    for condicao in execucao.get("status", {}).get("conditions", []):
        if condicao.get("type") == "Completed":
            return str(condicao.get("status", "Unknown"))
    return "Unknown"


def main(entrada: str, hoje: date) -> int:
    configurar_logging()
    try:
        execucoes = json.loads(entrada)
    except json.JSONDecodeError:
        # Entrada vazia ou quebrada: o gcloud falhou antes. Sem a lista, não dá para dizer que
        # a ingestão rodou, então isso também conta como problema.
        logger.exception("lista de execuções ilegível", extra={"inicio": entrada[:200]})
        return 1
    problema = situacao_de_hoje(execucoes, hoje)
    if problema is not None:
        logger.error("ingestão de hoje com problema", extra={"motivo": problema})
        return 1
    logger.info("ingestão de hoje concluída", extra={"dia": hoje.isoformat()})
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.stdin.read(), datetime.now(ZoneInfo(config.FUSO_BRASIL)).date()))
