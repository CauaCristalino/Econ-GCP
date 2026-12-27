# Acesso do GitHub Actions ao GCP pela Workload Identity Federation: a cada execução, o GitHub
# entrega um token de curta duração, e o GCP o troca por uma conta de serviço. Não existe chave.

resource "google_iam_workload_identity_pool" "github" {
  workload_identity_pool_id = "github"
  display_name              = "GitHub Actions"
}

resource "google_iam_workload_identity_pool_provider" "github_actions" {
  workload_identity_pool_id          = google_iam_workload_identity_pool.github.workload_identity_pool_id
  workload_identity_pool_provider_id = "github-actions"

  oidc {
    issuer_uri = "https://token.actions.githubusercontent.com"
  }

  attribute_mapping = {
    "google.subject"          = "assertion.sub"
    "attribute.repository_id" = "assertion.repository_id"
    "attribute.ref"           = "assertion.ref"
  }

  # Só aceita tokens deste repositório rodando no main.
  attribute_condition = "assertion.repository_id=='${local.repositorio_id}' && assertion.ref=='refs/heads/main'"
}

# O GitHub (só este repositório) pode agir como a conta dbt-github.
resource "google_service_account_iam_member" "dbt_github_wif" {
  service_account_id = google_service_account.dbt_github.name
  role               = "roles/iam.workloadIdentityUser"
  member             = "principalSet://iam.googleapis.com/${google_iam_workload_identity_pool.github.name}/attribute.repository_id/${local.repositorio_id}"
}
