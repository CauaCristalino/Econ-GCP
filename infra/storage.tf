# Buckets do Cloud Storage. Os dois guardam dados que não se recriam (o bruto do BCB e o estado
# do Terraform), por isso o Terraform é proibido de apagá-los de duas formas: prevent_destroy faz
# o plano falhar, e deletion_policy = "PREVENT" faz o apply falhar.
#
# Custo: o Always Free cobre 5 GB-mês de armazenamento regional em us-central1.

resource "google_storage_bucket" "raw" {
  name          = "${local.projeto}-raw"
  location      = "US-CENTRAL1"
  storage_class = "STANDARD"

  uniform_bucket_level_access = true
  public_access_prevention    = "enforced"

  deletion_policy = "PREVENT"

  lifecycle {
    prevent_destroy = true
  }
}

resource "google_storage_bucket" "tfstate" {
  name          = "${local.projeto}-tfstate"
  location      = "US-CENTRAL1"
  storage_class = "STANDARD"

  uniform_bucket_level_access = true
  public_access_prevention    = "enforced"

  # Cada apply grava uma versão nova do estado; as antigas permitem voltar atrás se um apply
  # estragar o arquivo. Ficam só as 10 mais recentes, e o estado tem poucos KB.
  versioning {
    enabled = true
  }

  lifecycle_rule {
    action {
      type = "Delete"
    }
    condition {
      num_newer_versions = 10
      with_state         = "ARCHIVED"
    }
  }

  deletion_policy = "PREVENT"

  lifecycle {
    prevent_destroy = true
  }
}
