# Dashboard no Data Studio

Como o dashboard do projeto foi montado, para refazê-lo ou mudá-lo. O Data Studio é a ferramenta
gratuita de relatórios do Google; até abril de 2026 ela se chamava Looker Studio, e o endereço
antigo (`lookerstudio.google.com`) leva ao novo. Ele não tem API pública para montar relatórios,
então o dashboard é feito na tela, pela conta dona do projeto `br-econ-pipeline`.

- Relatório: <https://datastudio.google.com/reporting/fded39f9-1ff8-49a7-9db1-ba31c411dc3b>
- Print: [`docs/img/dashboard.png`](img/dashboard.png)

## O que o dashboard conta

Uma página só, lida de cima para baixo:

| Posição | Visual | Pergunta que responde | Tabela da gold |
| --- | --- | --- | --- |
| Topo | Título, subtítulo, mês de referência e controle de período | De onde vêm os dados e de quando são? | `mart_indicadores_atuais` |
| Topo | 4 cartões: Selic meta, IPCA em 12 meses, juro real e dólar | Como estão os indicadores hoje? | `mart_indicadores_atuais` |
| Meio, largura toda | Linhas: Selic meta x IPCA em 12 meses | O Banco Central sobe os juros quando a inflação sobe? | `mart_indicadores_mensais` |
| Baixo, à esquerda | Linha: juro real, com uma linha no zero | Quando o juro ficou abaixo da inflação? | `mart_indicadores_mensais` |
| Baixo, à direita | Linha: dólar médio do mês | Como o real se desvalorizou desde 2000? | `mart_indicadores_mensais` |
| Rodapé | Linhas: IPCA x IGP-M em 12 meses | Por que o aluguel (IGP-M) subiu tanto em 2020 e 2021? | `mart_indicadores_mensais` |

Os cartões vêm de uma tabela própria porque cada indicador tem um mês diferente: a Selic e o dólar
já têm o mês corrente, mas o IPCA e o IGP-M só saem no mês seguinte. O Data Studio não sabe pegar
"o último valor preenchido" de uma coluna, e o dbt já entrega esse valor pronto, com o mês dele.

## Quanto custa

Nada. O Data Studio é gratuito (só a versão Pro é paga, e ela não é necessária). Cada vez que o
relatório busca dados, ele faz uma consulta no BigQuery, que entra no 1 TB grátis por mês: as duas
tabelas da gold têm poucas centenas de linhas, e o Data Studio guarda o resultado em cache por 1
hora.

## Como foi montado

Os nomes dos botões estão como aparecem com o Data Studio em português.

### 1. Fontes de dados

1. Em [datastudio.google.com](https://datastudio.google.com), **Relatório em branco** > conector
   **BigQuery** > **br-econ-pipeline > gold > mart_indicadores_mensais** > **Adicionar**.
2. **Adicionar dados** > **BigQuery** > **gold > mart_indicadores_atuais** > **Adicionar**.
3. Em **Recurso > Gerenciar as fontes de dados adicionadas**, edite cada fonte:
   - Renomeie os campos (ex.: `selic_meta_aa` para `Selic meta (% a.a.)`, `ipca_12m` para
     `IPCA 12 meses (%)`, `dolar_medio` para `Dólar médio (R$)`) e deixe a agregação padrão em
     **Médio**, para um gráfico agrupado por ano mostrar a média e não a soma dos meses.
   - Na tabela mensal, o campo `mes` vira `Mês`, com o tipo **Data e hora > Ano e mês**.
   - **Atualização de dados: a cada hora.** O dbt atualiza a gold todo dia às 9h30, e o padrão de
     12 horas poderia deixar o relatório um dia atrasado.
   - Na tabela dos valores atuais, um campo calculado `Referência`, que vira a linha do mês de
     referência no topo:

     ```text
     CONCAT("Selic e dólar: ", FORMAT_DATETIME("%m/%Y", selic_referencia),
            "   ·   IPCA, IGP-M e juro real: ", FORMAT_DATETIME("%m/%Y", ipca_referencia))
     ```

### 2. Página

Em **Tema e layout**: tema **Edge**; na aba **Layout**, modo **Ajustar à largura** e tamanho
**Personalizado** de 1200 x 1360 px.

### 3. Topo

- Duas caixas de **Texto** (barra de ferramentas, menu ⋮): o título, tamanho 22 e negrito, e o
  subtítulo, tamanho 12.
- Uma **Tabela** da fonte `mart_indicadores_atuais` com a dimensão `Referência` e nenhuma métrica,
  sem cabeçalho, sem números das linhas, com **N principais** (sem paginação), **Ajustar texto** e
  alinhada à direita.
- Um **Controle de período**, abaixo dela.

### 4. Cartões

Quatro **Visão geral** (scorecards) da fonte `mart_indicadores_atuais`, um por métrica. Em cada um,
na aba **Estilo**: título do gráfico ligado (negrito, centralizado) com o nome do indicador,
**Ocultar nome do campo** ligado, 2 casas decimais, **Compactar números** desligado e a fonte do
valor em 72 px. O nome vai no título porque o rótulo do campo, com o tamanho automático, cortava o
texto.

### 5. Gráficos de linha

Quatro **Gráficos de séries temporais** da fonte `mart_indicadores_mensais`, com a dimensão `Mês`,
título ligado e em negrito e **Dados ausentes: Quebras de linha** (sem isso, o mês corrente, que
ainda não tem IPCA, desenha a linha caindo até zero):

| Gráfico | Métricas | Extra |
| --- | --- | --- |
| Juros x inflação: a Selic sobe depois que o IPCA acelera | Selic meta, IPCA 12 meses | |
| Juro real ex-post: abaixo de zero, a inflação ganha do juro | Juro real | linha de referência no valor 0 |
| Dólar médio do mês (R$) | Dólar médio | |
| Inflação em 12 meses: IPCA (consumidor) x IGP-M (atacado, dólar e commodities) | IPCA 12 meses, IGP-M 12 meses | |

### 6. Controle de período só nos gráficos de linha

O controle de período filtra todos os gráficos da página pelo campo de data de cada fonte. A tabela
dos valores atuais também tem datas (`selic_referencia` e as outras), então um período antigo
apagaria os cartões. Para evitar isso, os quatro gráficos de linha e o controle ficam num **grupo**
(selecione os cinco e **Organizar > Agrupar**): um controle dentro de um grupo só filtra o grupo.
Nas propriedades do grupo, a fonte é `mart_indicadores_mensais` e a **Dimensão do período** é
`Mês`.

### 7. Salvar e conferir

1. **Salvar e compartilhar** > **Confirmar e salvar**. A janela avisa que as fontes usam as
   **credenciais do proprietário**: quem vê o relatório vê os dados com o acesso do dono, sem ganhar
   acesso ao projeto nem às tabelas. Os dados são públicos do Banco Central.
2. No modo **Leitura**, confira os cartões com a consulta abaixo no
   [console do BigQuery](https://console.cloud.google.com/bigquery?project=br-econ-pipeline):

   ```sql
   select * from `br-econ-pipeline.gold.mart_indicadores_atuais`
   ```

3. No controle de período, escolha **Este ano**: os gráficos de linha passam a mostrar só o ano, e
   os cartões não mudam. **Redefinir** volta à série toda.

### 8. Publicar

1. **Compartilhar > Gerenciar acesso**.
2. Em **Acesso ao link**, escolha **Qualquer pessoa com o link pode ver** (ou **Público**, se
   quiser que ele apareça em buscas).
3. Abra o link numa janela anônima (`Ctrl+Shift+N`) para conferir que abre sem login.

## Armadilhas

- **Linking API sem modelo não funciona.** Um link `reporting/create?ds.ds0...` sem `c.reportId`
  dá o erro "ds0 não é um alias de fonte de dados válido para este relatório". Para gerar um
  relatório novo por link, é preciso usar um relatório existente como modelo (`c.reportId=<id>`).
- **Escolher um tipo de gráfico com outro gráfico selecionado converte o selecionado.** Clique num
  espaço vazio da página antes de usar **Adicionar um gráfico**.
- **Desagrupar perde a dimensão do período do grupo.** Ao agrupar de novo, escolha outra vez a
  fonte e o campo `Mês` nas propriedades do grupo.
