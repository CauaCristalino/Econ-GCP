{#
    Usa o schema configurado no modelo (ex.: `gold`) como nome do dataset, sem o prefixo do
    target. O padrão do dbt geraria `silver_gold`, misturando as camadas no nome.

    No target `ci` (dbt build dos PRs), o nome ganha o prefixo `ci_` (`ci_gold`), para um PR
    nunca escrever na gold de produção. Sem schema próprio, vale o dataset do target
    (`silver` ou `ci_silver`).
#}
{% macro generate_schema_name(custom_schema_name, node) -%}
    {%- if custom_schema_name is none -%}
        {{ target.schema }}
    {%- elif target.name == 'ci' -%}
        ci_{{ custom_schema_name | trim }}
    {%- else -%}
        {{ custom_schema_name | trim }}
    {%- endif -%}
{%- endmacro %}
