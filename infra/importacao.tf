# Recursos que já existiam, criados à mão pelos comandos do README antes do Terraform. O bloco
# import faz o Terraform adotar o recurso real no estado em vez de criar outro. Depois do primeiro
# apply eles não fazem mais nada, e ficam aqui como registro de onde cada recurso veio.
#
# As permissões (*_iam_member) não são importadas: elas só acrescentam um membro a um papel, e
# acrescentar um membro que já está lá não muda nada.

import {
  to = google_storage_bucket.raw
  id = "br-econ-pipeline-raw"
}

import {
  to = google_storage_bucket.tfstate
  id = "br-econ-pipeline-tfstate"
}

import {
  for_each = local.datasets
  to       = google_bigquery_dataset.camada[each.value]
  id       = "projects/br-econ-pipeline/datasets/${each.value}"
}

import {
  to = google_artifact_registry_repository.pipeline
  id = "projects/br-econ-pipeline/locations/us-central1/repositories/pipeline"
}

import {
  to = google_service_account.ingestao_run
  id = "projects/br-econ-pipeline/serviceAccounts/ingestao-run@br-econ-pipeline.iam.gserviceaccount.com"
}

import {
  to = google_service_account.agendador_ingestao
  id = "projects/br-econ-pipeline/serviceAccounts/agendador-ingestao@br-econ-pipeline.iam.gserviceaccount.com"
}

import {
  to = google_service_account.dbt_github
  id = "projects/br-econ-pipeline/serviceAccounts/dbt-github@br-econ-pipeline.iam.gserviceaccount.com"
}

import {
  to = google_cloud_run_v2_job.ingestao
  id = "projects/br-econ-pipeline/locations/us-central1/jobs/ingestao"
}

import {
  to = google_cloud_scheduler_job.ingestao_diaria
  id = "projects/br-econ-pipeline/locations/us-central1/jobs/ingestao-diaria"
}

import {
  to = google_iam_workload_identity_pool.github
  id = "projects/br-econ-pipeline/locations/global/workloadIdentityPools/github"
}

import {
  to = google_iam_workload_identity_pool_provider.github_actions
  id = "projects/br-econ-pipeline/locations/global/workloadIdentityPools/github/providers/github-actions"
}
