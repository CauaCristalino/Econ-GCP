# Repositório das imagens Docker, na mesma região do Cloud Run (baixar a imagem não é cobrado).
resource "google_artifact_registry_repository" "pipeline" {
  repository_id = "pipeline"
  location      = local.regiao
  format        = "DOCKER"
  description   = "Imagens do pipeline"

  # A varredura automática custa US$ 0,26 por imagem nova e não tem nível gratuito.
  vulnerability_scanning_config {
    enablement_config = "DISABLED"
  }

  # O nível gratuito tem 0,5 GB, e cada versão da imagem tem ~63 MB comprimida. A regra de
  # manter vence a de apagar: ficam as 2 versões mais recentes, e o resto com mais de 1 dia sai.
  cleanup_policy_dry_run = false

  cleanup_policies {
    id     = "manter-2-recentes"
    action = "KEEP"
    most_recent_versions {
      keep_count = 2
    }
  }

  cleanup_policies {
    id     = "apagar-antigas"
    action = "DELETE"
    condition {
      tag_state  = "ANY"
      older_than = "86400s"
    }
  }
}
