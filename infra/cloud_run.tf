# Job da ingestão. Custo: cada execução é cobrada por no mínimo 1 minuto (60 vCPU-s e 30 GiB-s);
# uma por dia usa menos de 1% do nível gratuito do Cloud Run.
resource "google_cloud_run_v2_job" "ingestao" {
  name     = "ingestao"
  location = local.regiao

  deletion_protection = true

  template {
    task_count = 1

    template {
      service_account = google_service_account.ingestao_run.email
      # Uma execução que falha roda mais uma vez; pode repetir, a ingestão é idempotente no dia.
      max_retries = 1
      timeout     = "900s"

      containers {
        image = "${local.imagem_ingestao}:latest"

        env {
          name  = "BUCKET_RAW"
          value = google_storage_bucket.raw.name
        }

        resources {
          limits = {
            cpu    = "1"
            memory = "512Mi"
          }
        }
      }
    }
  }

  lifecycle {
    # A imagem é trocada pelo deploy a cada versão nova (gcloud run jobs update --image), não
    # pelo Terraform. Sem isso, todo plano mostraria a imagem do deploy voltando para a latest.
    # client e client_version só registram qual ferramenta mexeu no job por último.
    ignore_changes = [
      template[0].template[0].containers[0].image,
      client,
      client_version,
    ]
  }
}

# O agendador pode iniciar execuções do job, e nada mais.
resource "google_cloud_run_v2_job_iam_member" "agendador_invoker" {
  name     = google_cloud_run_v2_job.ingestao.name
  location = local.regiao
  role     = "roles/run.invoker"
  member   = google_service_account.agendador_ingestao.member
}

# O dbt diário lê as execuções do job para o aviso de falha (src/conferencia.py).
resource "google_cloud_run_v2_job_iam_member" "dbt_viewer" {
  name     = google_cloud_run_v2_job.ingestao.name
  location = local.regiao
  role     = "roles/run.viewer"
  member   = google_service_account.dbt_github.member
}
