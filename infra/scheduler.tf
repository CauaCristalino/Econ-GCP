# Dispara a ingestão todo dia às 9h de Brasília, pela API do Cloud Run que inicia uma execução.
# Custo: 1 dos 3 agendamentos grátis por conta de faturamento (o preço é por agendamento, não
# por disparo).
resource "google_cloud_scheduler_job" "ingestao_diaria" {
  name      = "ingestao-diaria"
  region    = local.regiao
  schedule  = "0 9 * * *"
  time_zone = "America/Sao_Paulo"

  http_target {
    http_method = "POST"
    uri         = "https://run.googleapis.com/v2/projects/${local.projeto}/locations/${local.regiao}/jobs/${google_cloud_run_v2_job.ingestao.name}:run"

    oauth_token {
      service_account_email = google_service_account.agendador_ingestao.email
      scope                 = "https://www.googleapis.com/auth/cloud-platform"
    }
  }

  # Sem novas tentativas no agendador: a nova tentativa fica no próprio job (max_retries = 1).
  # Estes são os valores que o gcloud grava por padrão.
  retry_config {
    retry_count          = 0
    max_retry_duration   = "0s"
    min_backoff_duration = "5s"
    max_backoff_duration = "3600s"
    max_doublings        = 5
  }
}
