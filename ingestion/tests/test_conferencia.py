import json
from datetime import date
from typing import Any

import pytest

from src.conferencia import main, situacao_de_hoje

HOJE = date(2026, 12, 28)


def _execucao(nome: str, criada_em: str, concluida: str | None) -> dict[str, Any]:
    condicoes = [] if concluida is None else [{"type": "Completed", "status": concluida}]
    return {
        "metadata": {"name": nome, "creationTimestamp": criada_em},
        "status": {"conditions": [{"type": "Started", "status": "True"}, *condicoes]},
    }


def test_situacao_de_hoje_execucao_de_hoje_com_sucesso_e_none() -> None:
    execucoes = [_execucao("ingestao-a", "2026-12-28T12:00:41.5Z", "True")]
    assert situacao_de_hoje(execucoes, HOJE) is None


def test_situacao_de_hoje_sem_execucao_no_dia_avisa() -> None:
    execucoes = [_execucao("ingestao-a", "2026-12-27T12:00:41Z", "True")]
    assert situacao_de_hoje(execucoes, HOJE) == "nenhuma execução da ingestão em 2026-12-28"


def test_situacao_de_hoje_lista_vazia_avisa() -> None:
    assert situacao_de_hoje([], HOJE) == "nenhuma execução da ingestão em 2026-12-28"


@pytest.mark.parametrize(
    ("concluida", "esperado"),
    [
        ("False", "a execução ingestao-a falhou"),
        ("Unknown", "a execução ingestao-a ainda não terminou"),
        (None, "a execução ingestao-a ainda não terminou"),
    ],
)
def test_situacao_de_hoje_execucao_sem_sucesso_avisa(concluida: str | None, esperado: str) -> None:
    execucoes = [_execucao("ingestao-a", "2026-12-28T12:00:41Z", concluida)]
    assert situacao_de_hoje(execucoes, HOJE) == esperado


def test_situacao_de_hoje_vale_a_execucao_mais_recente_do_dia() -> None:
    execucoes = [
        _execucao("ingestao-b", "2026-12-28T13:10:00Z", "True"),
        _execucao("ingestao-a", "2026-12-28T12:00:41Z", "False"),
    ]
    assert situacao_de_hoje(execucoes, HOJE) is None


def test_situacao_de_hoje_usa_o_dia_do_brasil() -> None:
    # 01h UTC do dia 29 ainda é 22h do dia 28 em Brasília.
    execucoes = [_execucao("ingestao-a", "2026-12-29T01:00:00Z", "True")]
    assert situacao_de_hoje(execucoes, HOJE) is None


def test_situacao_de_hoje_aceita_fracao_em_nanossegundos() -> None:
    execucoes = [_execucao("ingestao-a", "2026-12-28T12:00:41.123456789Z", "True")]
    assert situacao_de_hoje(execucoes, HOJE) is None


def test_main_sai_com_1_quando_ha_problema() -> None:
    assert main(json.dumps([]), HOJE) == 1


def test_main_sai_com_0_quando_a_ingestao_deu_certo() -> None:
    execucoes = [_execucao("ingestao-a", "2026-12-28T12:00:41Z", "True")]
    assert main(json.dumps(execucoes), HOJE) == 0


@pytest.mark.parametrize("entrada", ["", "ERROR: (gcloud) sem permissão"])
def test_main_sai_com_1_quando_a_entrada_nao_e_json(entrada: str) -> None:
    assert main(entrada, HOJE) == 1
