# Nomes fixos do projeto. Ficam aqui, e não em variáveis, porque só existe um ambiente.
locals {
  projeto        = "br-econ-pipeline"
  numero_projeto = "635518257923"
  regiao         = "us-central1"

  # Id numérico do repositório no GitHub: não muda se o repositório for renomeado.
  repositorio_id = "1454694093"

  # O "sub" do token do GitHub diz de onde a execução veio. Cada conta de serviço só aceita um:
  # o main (push, agendamento e execução à mão) ou um pull request.
  sub_main         = "repo:CauaCristalino/Econ-GCP:ref:refs/heads/main"
  sub_pull_request = "repo:CauaCristalino/Econ-GCP:pull_request"

  imagem_ingestao = "${local.regiao}-docker.pkg.dev/${local.projeto}/pipeline/ingestao"
}
