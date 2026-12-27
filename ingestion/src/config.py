"""Configuração da ingestão: quais séries buscar e os parâmetros da API SGS do BCB."""

from dataclasses import dataclass
from datetime import date

# {codigo} é o código da série no SGS. A API é pública e não exige chave.
URL_API_SGS = "https://api.bcb.gov.br/dados/serie/bcdata.sgs.{codigo}/dados"

# Primeiro dia pedido na carga histórica (quando ainda não há nada carregado).
INICIO_HISTORICO = date(2000, 1, 1)

# A API limita o período de séries diárias a 10 anos por requisição.
# 3650 dias fica logo abaixo desse teto, então a carga histórica é feita em janelas.
JANELA_MAX_DIAS = 3650

# Na carga histórica, uma janela de 10 anos de dados diários pode levar mais de 30s na API do BCB.
TIMEOUT_SEGUNDOS = 90
MAX_TENTATIVAS = 4
BACKOFF_BASE_SEGUNDOS = 2.0  # esperas de 2s, 4s, 8s entre as tentativas

# Variável de ambiente com o nome do bucket do data lake. Sem ela (e sem --bucket),
# a ingestão grava só no disco local.
VARIAVEL_BUCKET = "BUCKET_RAW"

# Tabela da camada bronze no BigQuery ("dataset.tabela"; o projeto vem das credenciais).
# Só é carregada quando há bucket, porque a carga lê os arquivos do data lake.
TABELA_BRONZE = "bronze.bcb_series_raw"


@dataclass(frozen=True)
class Serie:
    codigo: int
    nome: str
    periodicidade: str  # "diaria" ou "mensal"


# Confirme cada código no portal SGS (https://www3.bcb.gov.br/sgspub) antes de usar.
SERIES: tuple[Serie, ...] = (
    Serie(codigo=432, nome="selic_meta", periodicidade="diaria"),
    Serie(codigo=433, nome="ipca_mensal", periodicidade="mensal"),
    Serie(codigo=1, nome="dolar_comercial_venda", periodicidade="diaria"),
    Serie(codigo=189, nome="igpm_mensal", periodicidade="mensal"),
)

# Fuso do Brasil: o agendamento roda às 9h nele, então "hoje" para a conferência é o dia daqui.
FUSO_BRASIL = "America/Sao_Paulo"
