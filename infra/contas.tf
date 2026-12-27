# Contas de serviço, cada uma com só o que precisa (privilégio mínimo). As permissões que valem
# num recurso só (um bucket, um dataset, o job) ficam no arquivo desse recurso.

# Roda a ingestão no Cloud Run: grava no bucket do lake e no dataset bronze.
resource "google_service_account" "ingestao_run" {
  account_id   = "ingestao-run"
  display_name = "Ingestão do BCB no Cloud Run"
}

# Dispara o job da ingestão no horário. Não tem acesso a dado nenhum.
resource "google_service_account" "agendador_ingestao" {
  account_id   = "agendador-ingestao"
  display_name = "Agendador da ingestão do BCB"
}

# Roda o dbt no GitHub Actions: lê a bronze e escreve a silver e a gold.
resource "google_service_account" "dbt_github" {
  account_id   = "dbt-github"
  display_name = "dbt no GitHub Actions"
}

# Rodar jobs do BigQuery (consultas e cargas) é uma permissão do projeto, não do dataset.
resource "google_project_iam_member" "bigquery_job_user" {
  for_each = {
    ingestao_run = google_service_account.ingestao_run.member
    dbt_github   = google_service_account.dbt_github.member
  }

  project = local.projeto
  role    = "roles/bigquery.jobUser"
  member  = each.value
}

# Ler e gravar o bruto só no bucket do lake. A carga do BigQuery lê os arquivos com a mesma conta.
resource "google_storage_bucket_iam_member" "ingestao_raw" {
  bucket = google_storage_bucket.raw.name
  role   = "roles/storage.objectUser"
  member = google_service_account.ingestao_run.member
}

# Quem acessa cada dataset. A ingestão só toca na bronze; o dbt lê a bronze e escreve o resto.
resource "google_bigquery_dataset_iam_member" "acesso" {
  for_each = {
    ingestao_bronze = { dataset = "bronze", papel = "roles/bigquery.dataEditor", conta = google_service_account.ingestao_run.member }
    dbt_bronze      = { dataset = "bronze", papel = "roles/bigquery.dataViewer", conta = google_service_account.dbt_github.member }
    dbt_silver      = { dataset = "silver", papel = "roles/bigquery.dataEditor", conta = google_service_account.dbt_github.member }
    dbt_gold        = { dataset = "gold", papel = "roles/bigquery.dataEditor", conta = google_service_account.dbt_github.member }
  }

  dataset_id = google_bigquery_dataset.camada[each.value.dataset].dataset_id
  role       = each.value.papel
  member     = each.value.conta
}
