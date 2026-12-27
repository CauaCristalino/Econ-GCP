# Versões fixas: o mesmo código gera o mesmo plano na máquina do Cauã e no GitHub Actions.
terraform {
  required_version = ">= 1.9"

  required_providers {
    google = {
      source  = "hashicorp/google"
      version = "~> 8.12"
    }
  }

  # O estado (o "mapa" entre este código e os recursos reais) fica num bucket próprio, e não no
  # repositório: ele é público, e o estado pode guardar dados sensíveis. O bucket é criado à mão
  # uma vez só (README, "Como gerenciar a infraestrutura") e depois importado em storage.tf.
  # O backend gcs trava o estado durante o apply, para dois applies não se atropelarem.
  backend "gcs" {
    bucket = "br-econ-pipeline-tfstate"
    prefix = "infra"
  }
}

provider "google" {
  project = local.projeto
  region  = local.regiao
}
