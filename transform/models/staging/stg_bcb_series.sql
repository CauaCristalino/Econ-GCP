-- Silver: um registro por série e data, com data e valor tipados.
-- A bronze guarda tudo como texto e repete a mesma data em várias partições (carga histórica e
-- incrementais se sobrepõem), então aqui fica só a versão da ingestão mais recente.

with origem as (
    select
        codigo_serie,
        data as data_texto,
        valor as valor_texto,
        -- Pseudocoluna da partição: precisa ser lida de forma explícita.
        _PARTITIONDATE as data_ingestao
    from {{ source('bronze', 'bcb_series_raw') }}
),

tipado as (
    select
        codigo_serie,
        -- SAFE_ devolve NULL em vez de quebrar a consulta; os testes not_null pegam o erro.
        safe.parse_date('%d/%m/%Y', data_texto) as data,
        safe_cast(valor_texto as numeric) as valor,
        data_ingestao
    from origem
)

select
    codigo_serie,
    data,
    valor,
    data_ingestao
from tipado
qualify row_number() over (
    partition by codigo_serie, data
    order by data_ingestao desc
) = 1
