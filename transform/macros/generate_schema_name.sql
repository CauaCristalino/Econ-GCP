{#
    Usa o schema configurado no modelo (ex.: `gold`) como nome do dataset, sem o prefixo do
    target. O padrão do dbt geraria `silver_gold`, misturando as camadas no nome.
#}
{% macro generate_schema_name(custom_schema_name, node) -%}
    {%- if custom_schema_name is none -%}
        {{ target.schema }}
    {%- else -%}
        {{ custom_schema_name | trim }}
    {%- endif -%}
{%- endmacro %}
