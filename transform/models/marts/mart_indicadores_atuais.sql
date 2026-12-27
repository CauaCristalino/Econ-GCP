-- Gold: uma linha só, com o valor mais recente de cada indicador e o mês a que ele se refere.
-- Alimenta os cartões do dashboard. Cada indicador tem o seu mês porque eles saem em datas
-- diferentes: a Selic e o dólar já têm dado no mês corrente, mas o IPCA e o IGP-M só saem no mês
-- seguinte, e o juro real depende do IPCA. O Data Studio não sabe pegar "o último valor não nulo"
-- de uma coluna, então a conta fica aqui.

with mensal as (
    select *
    from {{ ref('mart_indicadores_mensais') }}
)

-- Uma agregação sem GROUP BY sempre devolve uma linha, mesmo com o mart vazio.
select
    array_agg(selic_meta_aa ignore nulls order by mes desc limit 1)[safe_offset(0)]
        as selic_meta_aa,
    max(if(selic_meta_aa is not null, mes, null)) as selic_referencia,
    array_agg(ipca_12m ignore nulls order by mes desc limit 1)[safe_offset(0)] as ipca_12m,
    max(if(ipca_12m is not null, mes, null)) as ipca_referencia,
    array_agg(igpm_12m ignore nulls order by mes desc limit 1)[safe_offset(0)] as igpm_12m,
    max(if(igpm_12m is not null, mes, null)) as igpm_referencia,
    array_agg(juro_real_aa ignore nulls order by mes desc limit 1)[safe_offset(0)]
        as juro_real_aa,
    max(if(juro_real_aa is not null, mes, null)) as juro_real_referencia,
    array_agg(dolar_fim_mes ignore nulls order by mes desc limit 1)[safe_offset(0)]
        as dolar_fim_mes,
    max(if(dolar_fim_mes is not null, mes, null)) as dolar_referencia
from mensal
