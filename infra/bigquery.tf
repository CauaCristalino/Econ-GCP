# Datasets do BigQuery, todos em us-central1: o BigQuery não junta tabelas de regiões diferentes.
# A bronze foi criada no console; a silver e a gold, pelo dbt. As tabelas e views continuam com a
# ingestão e com o dbt: o Terraform cuida só dos datasets e de quem acessa cada um.
#
# Apagar um dataset apaga as tabelas dele, por isso a mesma dupla proteção dos buckets.

locals {
  datasets = toset(["bronze", "silver", "gold"])
}

resource "google_bigquery_dataset" "camada" {
  for_each = local.datasets

  dataset_id = each.value
  location   = local.regiao

  delete_contents_on_destroy = false
  deletion_policy            = "PREVENT"

  lifecycle {
    prevent_destroy = true
  }
}
