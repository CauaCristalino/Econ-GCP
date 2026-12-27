# Dashboard no Data Studio

Passo a passo para montar o dashboard do projeto. O Data Studio é a ferramenta gratuita de
relatórios do Google; até abril de 2026 ela se chamava Looker Studio, e o endereço antigo
(`lookerstudio.google.com`) leva ao novo. Ele não tem API pública para criar relatórios, então o
dashboard é montado na tela, uma vez, pela conta dona do projeto `br-econ-pipeline`.

## O que o dashboard conta

Uma página só, lida de cima para baixo:

| Posição | Visual | Pergunta que responde | Tabela da gold |
| --- | --- | --- | --- |
| Topo | 4 cartões: Selic meta, IPCA em 12 meses, juro real e dólar | Como estão os indicadores hoje? | `mart_indicadores_atuais` |
| Meio, largura toda | Linhas: Selic meta x IPCA em 12 meses | O Banco Central sobe os juros quando a inflação sobe? | `mart_indicadores_mensais` |
| Baixo, à esquerda | Linha: juro real, com uma linha no zero | Quando o juro ficou abaixo da inflação? | `mart_indicadores_mensais` |
| Baixo, à direita | Linha: dólar médio do mês | Como o real se desvalorizou desde 2000? | `mart_indicadores_mensais` |
| Rodapé | Linhas: IPCA x IGP-M em 12 meses | Por que o aluguel (IGP-M) subiu tanto em 2020 e 2021? | `mart_indicadores_mensais` |

Os cartões vêm de uma tabela própria porque cada indicador tem um mês diferente: a Selic e o dólar
já têm o mês corrente, mas o IPCA e o IGP-M só saem no mês seguinte. O Data Studio não sabe pegar
"o último valor preenchido" de uma coluna, e o dbt já entrega esse valor pronto.

## Quanto custa

Nada. O Data Studio é gratuito (só a versão Pro é paga, e ela não é necessária). Cada vez que o
relatório busca dados, ele faz uma consulta no BigQuery, que entra no 1 TB grátis por mês: as duas
tabelas da gold têm poucas centenas de linhas, e o Data Studio guarda o resultado em cache.

## Antes de começar

1. Faça o merge do PR que cria a tabela `mart_indicadores_atuais`.
2. No GitHub, abra **Actions > dbt diário > Run workflow** (no `main`) e espere o job ficar verde.
   Se ele falhar no passo de conferência da ingestão, crie a tabela pela sua máquina, a partir de
   `transform/` e com a `.venv` ativa:

   ```powershell
   dbt build --select mart_indicadores_atuais
   ```

3. No [console do BigQuery](https://console.cloud.google.com/bigquery?project=br-econ-pipeline),
   confira que o dataset `gold` tem as tabelas `mart_indicadores_mensais` e
   `mart_indicadores_atuais`.

## Passo a passo

Os nomes dos botões estão como aparecem com o Data Studio em português. Se algum estiver diferente
na sua tela, procure pelo ícone ou pela palavra mais parecida.

### 1. Criar o relatório e ligar a tabela mensal

Atalho: este link (Linking API do Data Studio) já cria o relatório com a tabela mensal ligada e
pula para o passo 2. Se ele não funcionar, siga os itens abaixo.

<https://lookerstudio.google.com/reporting/create?c.mode=edit&r.reportName=Indicadores%20econ%C3%B4micos%20do%20Brasil&ds.ds0.connector=bigQuery&ds.ds0.type=TABLE&ds.ds0.projectId=br-econ-pipeline&ds.ds0.billingProjectId=br-econ-pipeline&ds.ds0.datasetId=gold&ds.ds0.tableId=mart_indicadores_mensais&ds.ds0.datasourceName=mart_indicadores_mensais>

1. Abra [lookerstudio.google.com](https://lookerstudio.google.com) com a mesma conta Google do
   projeto no GCP.
2. Clique em **Relatório em branco** (ou **Criar > Relatório**).
3. Na janela **Adicionar dados ao relatório**, escolha o conector **BigQuery**. Na primeira vez,
   clique em **Autorizar** e aceite o acesso.
4. Escolha **Meus projetos > br-econ-pipeline > gold > mart_indicadores_mensais** e clique em
   **Adicionar** e depois em **Adicionar ao relatório**.
5. Dê um nome ao relatório no canto superior esquerdo: `Indicadores econômicos do Brasil`.

### 2. Ajustar os campos da tabela mensal

Assim os gráficos já saem com nomes bons e não somam valores por engano.

1. Menu **Recurso > Gerenciar as fontes de dados adicionadas** e clique em **Editar** na linha
   `mart_indicadores_mensais`.
2. Em cada campo abaixo, troque o nome (clicando nele) e a coluna **Agregação padrão** para
   **Média**. Com média, um gráfico agrupado por ano mostra a média do ano, e não a soma dos meses.

   | Campo | Nome novo |
   | --- | --- |
   | `selic_meta_aa` | Selic meta (% a.a.) |
   | `ipca_mes` | IPCA no mês (%) |
   | `ipca_12m` | IPCA 12 meses (%) |
   | `igpm_mes` | IGP-M no mês (%) |
   | `igpm_12m` | IGP-M 12 meses (%) |
   | `juro_real_aa` | Juro real (% a.a.) |
   | `dolar_medio` | Dólar médio (R$) |
   | `dolar_fim_mes` | Dólar fim do mês (R$) |

3. No campo `mes`, mude o nome para `Mês` e o tipo para **Data e hora > Ano mês**.
4. No alto da tela, em **Atualização de dados**, escolha **A cada hora**. O dbt atualiza a gold
   todo dia às 9h30, e o padrão de 12 horas poderia deixar o relatório um dia atrasado.
5. Clique em **Concluído** e feche a janela de fontes de dados.

### 3. Ligar a tabela dos valores atuais

1. Clique em **Adicionar dados** (barra de ferramentas) > **BigQuery** > **br-econ-pipeline >
   gold > mart_indicadores_atuais** > **Adicionar** > **Adicionar ao relatório**.
2. Em **Recurso > Gerenciar as fontes de dados adicionadas**, edite `mart_indicadores_atuais` e
   renomeie: `selic_meta_aa` para `Selic meta (% a.a.)`, `ipca_12m` para `IPCA 12 meses (%)`,
   `juro_real_aa` para `Juro real (% a.a.)` e `dolar_fim_mes` para `Dólar (R$)`.
3. Mude **Atualização de dados** para **A cada hora** também, e clique em **Concluído**.

### 4. Tema e tamanho da página

1. Menu **Tema e layout** (ou **Página > Configurações do tema e do layout**): escolha o tema
   **Simples** ou **Constelação**.
2. Na aba **Layout**, em **Tamanho da tela**, escolha **Personalizado** com largura `1200` e altura
   `1400`.
3. Clique no relatório fora de qualquer gráfico e apague a tabela que o Data Studio cria sozinho no
   começo (selecione e aperte `Delete`).

### 5. Título

1. **Inserir > Texto** e desenhe uma caixa no topo. Escreva `Indicadores econômicos do Brasil`,
   tamanho 24, negrito.
2. Outra caixa logo abaixo, tamanho 12: `Dados do Banco Central (API SGS), atualizados todo dia às
   9h30. Pipeline no Google Cloud: github.com/CauaCristalino/Econ-GCP`.

### 6. Os 4 cartões

1. **Adicionar um gráfico > Visão geral** (o ícone com um número grande) e desenhe o cartão abaixo do
   título, ocupando um quarto da largura.
2. No painel à direita, aba **Configuração**: em **Fonte de dados**, escolha
   `mart_indicadores_atuais`; em **Métrica**, `Selic meta (% a.a.)`.
3. Aba **Estilo**: em **Número**, escolha 2 casas decimais e desmarque **Número compacto**.
4. Copie o cartão (`Ctrl+C`, `Ctrl+V`) três vezes, coloque os quatro lado a lado e troque a métrica
   de cada cópia: `IPCA 12 meses (%)`, `Juro real (% a.a.)` e `Dólar (R$)`.
5. Embaixo dos cartões, uma caixa de texto pequena (tamanho 10): `Selic e dólar: mês atual. IPCA e
   juro real: último mês divulgado (o IPCA sai por volta do dia 10 do mês seguinte).`

### 7. Controle de período

1. **Adicionar um controle > Controle de período** e coloque-o à direita, abaixo dos cartões.
2. Em **Período padrão**, deixe **Automático**: o relatório abre com toda a série, desde 2000. Quem
   visita escolhe o período e todos os gráficos de linha mudam juntos. Os cartões não mudam, porque
   a tabela deles não tem data.

### 8. Gráfico principal: juros x inflação

1. **Adicionar um gráfico > Gráfico de séries temporais** e desenhe-o com a largura toda.
2. Aba **Configuração**: **Fonte de dados** `mart_indicadores_mensais`, **Dimensão** `Mês`,
   **Métricas** `Selic meta (% a.a.)` e `IPCA 12 meses (%)`.
3. Aba **Estilo**:
   - Em **Dados ausentes**, escolha **Quebras de linha**. Sem isso, o mês corrente, que ainda não tem
     IPCA, desenha a linha caindo até zero.
   - Em **Série 1** e **Série 2**, escolha duas cores bem diferentes (por exemplo, azul e laranja).
4. No título do gráfico (aba **Estilo > Título do gráfico**, ou uma caixa de texto acima dele):
   `Juros x inflação: a Selic acompanha o IPCA com atraso`.

### 9. Juro real

1. Copie o gráfico principal, cole embaixo, à esquerda, com metade da largura.
2. Troque as métricas por uma só: `Juro real (% a.a.)`.
3. Aba **Estilo > Linhas de referência > Adicionar uma linha de referência**: tipo **Valor
   constante**, valor `0`, rótulo `inflação = juro`.
4. Título: `Juro real ex-post: abaixo de zero, o dinheiro parado perde para a inflação`.

### 10. Dólar

1. Copie o gráfico do juro real e cole à direita dele.
2. Métrica `Dólar médio (R$)`, sem linha de referência (apague-a na aba **Estilo**).
3. Título: `Dólar comercial (média do mês)`.

### 11. IPCA x IGP-M

1. Copie o gráfico principal e cole no rodapé, com a largura toda.
2. Métricas `IPCA 12 meses (%)` e `IGP-M 12 meses (%)`.
3. Título: `IPCA x IGP-M: o IGP-M, índice dos aluguéis, sente mais o dólar`.

### 12. Conferir

1. Clique em **Visualizar**, no canto superior direito.
2. Confira os cartões no [console do BigQuery](https://console.cloud.google.com/bigquery?project=br-econ-pipeline)
   com esta consulta, que deve trazer os mesmos números:

   ```sql
   select * from `br-econ-pipeline.gold.mart_indicadores_atuais`
   ```

3. Mude o período no controle (por exemplo, de 2015 a 2020) e veja os 4 gráficos de linha mudarem.

### 13. Publicar

1. Clique em **Compartilhar > Gerenciar acesso**.
2. Em **Acesso ao link**, escolha **Público: qualquer pessoa na Internet pode encontrar e ver**
   (ou **Qualquer pessoa com o link pode ver**, se preferir que ele não apareça em buscas).
3. Copie o link e abra numa janela anônima (`Ctrl+Shift+N`) para conferir que abre sem login.

Quem vê o relatório só vê os gráficos: as consultas rodam com as suas credenciais (é o padrão do
conector do BigQuery, **Credenciais do proprietário**), mas o visitante não ganha acesso ao
projeto nem às tabelas. Os dados são públicos do Banco Central.

### 14. Print para o README

1. Com o relatório no modo **Visualizar**, aperte `Win+Shift+S`, selecione a página inteira e cole
   no Paint (`Ctrl+V`). Salve como `dashboard.png`.
2. Mande o print e o link do relatório na conversa do projeto: eles entram no README
   (`docs/img/dashboard.png`) num PR.
