# Acesso do GitHub Actions ao GCP pela Workload Identity Federation: a cada execução, o GitHub
# entrega um token de curta duração, e o GCP o troca por uma conta de serviço. Não existe chave.
#
# Duas travas em sequência:
#   1. o provedor só aceita tokens deste repositório (attribute_condition);
#   2. cada conta de serviço só aceita tokens de uma origem (attribute.origem): o main ou um PR.
# Assim, um PR consegue rodar o terraform plan (conta só de leitura), mas não o dbt de produção
# nem o apply, que só aceitam o main.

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
    # De onde a execução veio, sem barras, para servir de nome de grupo (principalSet):
    # "pr" num pull request, "main" no main (push, agendamento, execução à mão) e "outro" no resto.
    # Não usa o "sub" do token porque o formato dele mudou: em repositórios criados depois de
    # julho de 2026, ele traz também os ids do dono e do repositório.
    "attribute.origem" = "assertion.event_name == 'pull_request' ? 'pr' : (assertion.ref == 'refs/heads/main' ? 'main' : 'outro')"
  }

  # Só este repositório (pelo id, que não muda se o repositório for renomeado). Até a Fase 5
  # exigia também o main; agora quem escolhe entre main e PR é cada conta de serviço.
  attribute_condition = "assertion.repository_id=='${local.repositorio_id}'"
}

locals {
  # Todos os tokens deste repositório vindos do main, ou de um PR.
  membro_main = "principalSet://iam.googleapis.com/${google_iam_workload_identity_pool.github.name}/attribute.origem/main"
  membro_pr   = "principalSet://iam.googleapis.com/${google_iam_workload_identity_pool.github.name}/attribute.origem/pr"
}

# O dbt de produção (dbt-diario.yml) só roda a partir do main.
resource "google_service_account_iam_member" "dbt_github_wif" {
  service_account_id = google_service_account.dbt_github.name
  role               = "roles/iam.workloadIdentityUser"
  member             = local.membro_main
}

# --- Terraform no GitHub Actions (terraform.yml) ---

# Roda o terraform plan em todo PR que mexe em infra/. Só lê: o código de um PR ainda não foi
# revisado, e o plan executa esse código.
resource "google_service_account" "terraform_plan" {
  account_id   = "terraform-plan"
  display_name = "terraform plan nos PRs (só leitura)"
}

resource "google_service_account_iam_member" "terraform_plan_wif" {
  service_account_id = google_service_account.terraform_plan.name
  role               = "roles/iam.workloadIdentityUser"
  member             = local.membro_pr
}

# viewer lê os recursos; securityReviewer lê as permissões de cada um (o viewer não lê).
resource "google_project_iam_member" "terraform_plan" {
  for_each = toset([
    "roles/viewer",
    "roles/iam.securityReviewer",
  ])

  project = local.projeto
  role    = each.value
  member  = google_service_account.terraform_plan.member
}

# Ler o estado. O plan dos PRs roda com -lock=false, porque travar o estado é uma escrita.
resource "google_storage_bucket_iam_member" "terraform_plan_estado" {
  bucket = google_storage_bucket.tfstate.name
  role   = "roles/storage.objectViewer"
  member = google_service_account.terraform_plan.member
}

# Roda o terraform apply depois do merge no main. Precisa administrar tudo o que está em infra/,
# inclusive permissões, por isso só aceita o main: o código já passou pela revisão do PR.
resource "google_service_account" "terraform_apply" {
  account_id   = "terraform-apply"
  display_name = "terraform apply no main"
}

resource "google_service_account_iam_member" "terraform_apply_wif" {
  service_account_id = google_service_account.terraform_apply.name
  role               = "roles/iam.workloadIdentityUser"
  member             = local.membro_main
}

# Um papel de administrador por serviço declarado em infra/, em vez do owner do projeto.
resource "google_project_iam_member" "terraform_apply" {
  for_each = toset([
    "roles/artifactregistry.admin",
    "roles/bigquery.dataOwner",
    "roles/cloudscheduler.admin",
    "roles/iam.serviceAccountAdmin",
    "roles/iam.serviceAccountUser", # pôr as contas no job e no agendamento
    "roles/iam.workloadIdentityPoolAdmin",
    "roles/resourcemanager.projectIamAdmin",
    "roles/run.admin",
    "roles/serviceusage.serviceUsageAdmin",
    "roles/storage.admin",
  ])

  project = local.projeto
  role    = each.value
  member  = google_service_account.terraform_apply.member
}
