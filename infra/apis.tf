# APIs que o pipeline usa. Todas já estão ligadas; declarar aqui só garante que um projeto novo
# sairia igual. Ligar uma API já ligada não muda nada, por isso elas não são importadas.
locals {
  apis = toset([
    "artifactregistry.googleapis.com",
    "bigquery.googleapis.com",
    "cloudresourcemanager.googleapis.com",
    "cloudscheduler.googleapis.com",
    "iam.googleapis.com",
    "iamcredentials.googleapis.com",
    "run.googleapis.com",
    "storage.googleapis.com",
    "sts.googleapis.com",
  ])
}

resource "google_project_service" "api" {
  for_each = local.apis

  service = each.value

  # Tirar uma API daqui só para de gerenciá-la: desligar uma API em uso derrubaria o pipeline.
  disable_on_destroy = false
  deletion_policy    = "ABANDON"
}
