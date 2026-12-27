# Nomes fixos do projeto. Ficam aqui, e não em variáveis, porque só existe um ambiente.
locals {
  projeto        = "br-econ-pipeline"
  numero_projeto = "635518257923"
  regiao         = "us-central1"

  # Id numérico do repositório no GitHub: não muda se o repositório for renomeado.
  repositorio_id = "1454694093"

  imagem_ingestao = "${local.regiao}-docker.pkg.dev/${local.projeto}/pipeline/ingestao"
}
