-- Gold: uma linha por mês com os 4 indicadores e as métricas derivadas, pronta para o dashboard.
-- Os códigos das séries são os de `ingestion/src/config.py`.

with series as (
    select codigo_serie, data, valor
    from {{ ref('stg_bcb_series') }}
),

-- Selic meta (432, % ao ano): a meta em vigor no último dia com dado no mês.
selic as (
    select
        date_trunc(data, month) as mes,
        array_agg(valor order by data desc limit 1)[offset(0)] as selic_meta_aa
    from series
    where codigo_serie = 432
    group by mes
),

-- Dólar comercial de venda (1, R$): média dos dias com cotação e a do último dia do mês.
dolar as (
    select
        date_trunc(data, month) as mes,
        round(avg(valor), 4) as dolar_medio,
        array_agg(valor order by data desc limit 1)[offset(0)] as dolar_fim_mes
    from series
    where codigo_serie = 1
    group by mes
),

-- IPCA (433) e IGP-M (189): variação do mês em %, com uma data por mês na API.
inflacao as (
    select
        date_trunc(data, month) as mes,
        max(if(codigo_serie = 433, valor, null)) as ipca_mes,
        max(if(codigo_serie = 189, valor, null)) as igpm_mes
    from series
    where codigo_serie in (433, 189)
    group by mes
),

-- Todos os meses entre o primeiro e o último dado, para a janela de 12 meses não pular buracos.
meses as (
    select mes
    from unnest(generate_date_array(
        (select date_trunc(min(data), month) from series),
        (select date_trunc(max(data), month) from series),
        interval 1 month
    )) as mes
),

juntos as (
    select
        meses.mes,
        selic.selic_meta_aa,
        inflacao.ipca_mes,
        inflacao.igpm_mes,
        dolar.dolar_medio,
        dolar.dolar_fim_mes
    from meses
    left join selic using (mes)
    left join inflacao using (mes)
    left join dolar using (mes)
),

-- Acumulado em 12 meses: produto de (1 + variação) na janela, por soma de logaritmos.
-- Só sai quando os 12 meses da janela têm dado; senão fica NULL.
acumulado as (
    select
        *,
        if(
            count(ipca_mes) over janela = 12,
            (exp(sum(ln(1 + cast(ipca_mes as float64) / 100)) over janela) - 1) * 100,
            null
        ) as ipca_12m,
        if(
            count(igpm_mes) over janela = 12,
            (exp(sum(ln(1 + cast(igpm_mes as float64) / 100)) over janela) - 1) * 100,
            null
        ) as igpm_12m
    from juntos
    window janela as (order by mes rows between 11 preceding and current row)
)

select
    mes,
    selic_meta_aa,
    ipca_mes,
    round(cast(ipca_12m as numeric), 4) as ipca_12m,
    igpm_mes,
    round(cast(igpm_12m as numeric), 4) as igpm_12m,
    -- Juro real ex-post: Selic meta descontada do IPCA dos últimos 12 meses (equação de Fisher).
    round(
        cast(
            ((1 + cast(selic_meta_aa as float64) / 100) / (1 + ipca_12m / 100) - 1) * 100
            as numeric
        ),
        4
    ) as juro_real_aa,
    dolar_medio,
    dolar_fim_mes
from acumulado
