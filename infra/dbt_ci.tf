# dbt build nos PRs (dbt.yml, job dbt-build): roda os modelos e os testes de verdade no BigQuery,
# mas em datasets próprios do CI, para um PR nunca sobrescrever a silver e a gold de produção.
# O target ci do profiles.yml grava em ci_silver, e a macro generate_schema_name troca gold
# por ci_gold.

locals {
  datasets_ci = toset(["ci_silver", "ci_gold"])
}

# Só guardam o resultado do último PR: tabelas e views somem sozinhas 2 dias depois de criadas,
# e o Terraform pode apagar estes datasets (não há prevent_destroy).
resource "google_bigquery_dataset" "ci" {
  for_each = local.datasets_ci

  dataset_id                  = each.value
  location                    = local.regiao
  description                 = "Saída do dbt build dos PRs; recriada a cada execução."
  default_table_expiration_ms = 2 * 24 * 60 * 60 * 1000
  delete_contents_on_destroy  = true
}

# Conta do dbt nos PRs: lê a bronze e escreve só nos datasets do CI. Só aceita tokens de PR.
resource "google_service_account" "dbt_ci" {
  account_id   = "dbt-ci"
  display_name = "dbt build nos PRs"
}

resource "google_service_account_iam_member" "dbt_ci_wif" {
  service_account_id = google_service_account.dbt_ci.name
  role               = "roles/iam.workloadIdentityUser"
  member             = "${local.principal_wif}/${local.sub_pull_request}"
}

resource "google_project_iam_member" "dbt_ci_job_user" {
  project = local.projeto
  role    = "roles/bigquery.jobUser"
  member  = google_service_account.dbt_ci.member
}

resource "google_bigquery_dataset_iam_member" "dbt_ci_bronze" {
  dataset_id = google_bigquery_dataset.camada["bronze"].dataset_id
  role       = "roles/bigquery.dataViewer"
  member     = google_service_account.dbt_ci.member
}

resource "google_bigquery_dataset_iam_member" "dbt_ci_escrita" {
  for_each = local.datasets_ci

  dataset_id = google_bigquery_dataset.ci[each.value].dataset_id
  role       = "roles/bigquery.dataEditor"
  member     = google_service_account.dbt_ci.member
}
