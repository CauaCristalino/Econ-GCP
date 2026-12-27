# Deploy automático da imagem da ingestão (deploy.yml): a cada merge que mexe em ingestion/, o
# GitHub Actions constrói a imagem, envia ao Artifact Registry e aponta o job para ela.
#
# A conta deploy-github só faz isso: escreve no repositório pipeline, atualiza o job ingestao e
# pode pôr nele a conta ingestao-run (que ela não usa para mais nada). Só aceita tokens do main.
resource "google_service_account" "deploy_github" {
  account_id   = "deploy-github"
  display_name = "Deploy da imagem no GitHub Actions"
}

resource "google_service_account_iam_member" "deploy_github_wif" {
  service_account_id = google_service_account.deploy_github.name
  role               = "roles/iam.workloadIdentityUser"
  member             = "${local.principal_wif}/${local.sub_main}"
}

# Enviar imagens só para o repositório pipeline.
resource "google_artifact_registry_repository_iam_member" "deploy_github_writer" {
  repository = google_artifact_registry_repository.pipeline.name
  location   = local.regiao
  role       = "roles/artifactregistry.writer"
  member     = google_service_account.deploy_github.member
}

# Trocar a imagem só do job ingestao.
resource "google_cloud_run_v2_job_iam_member" "deploy_github_developer" {
  name     = google_cloud_run_v2_job.ingestao.name
  location = local.regiao
  role     = "roles/run.developer"
  member   = google_service_account.deploy_github.member
}

# Atualizar um job exige poder "agir como" a conta com que ele roda (iam.serviceAccounts.actAs),
# para ninguém dar a um job uma conta com mais acesso do que a sua.
resource "google_service_account_iam_member" "deploy_github_act_as" {
  service_account_id = google_service_account.ingestao_run.name
  role               = "roles/iam.serviceAccountUser"
  member             = google_service_account.deploy_github.member
}
