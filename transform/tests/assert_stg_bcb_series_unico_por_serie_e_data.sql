-- Unicidade da combinação série + data no staging. O dbt só tem `unique` para uma coluna, e um
-- teste próprio evita instalar um pacote (dbt_utils) só para isso. Qualquer linha devolvida é falha.
select
    codigo_serie,
    data,
    count(*) as quantidade
from {{ ref('stg_bcb_series') }}
group by codigo_serie, data
having count(*) > 1
