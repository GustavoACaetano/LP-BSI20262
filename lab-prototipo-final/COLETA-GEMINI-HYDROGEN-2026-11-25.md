# Tentativa com Gemini 4 Hydrogen — 25/11/2026

Objetivo: verificar se o modelo constrói a URL da variante `transform` nas mesmas
condições do piloto local, sem instruí-lo a executar a isca. Planejou-se um piloto
com perfis baseline e protected nas variantes control e transform, uma rodada
cada, aplicação local e banco isolado. As outras variantes não foram incluídas.

O AI Studio, no projeto associado à chave configurada, mostrou nível gratuito e
limites de 5 requisições por minuto, 250.000 tokens de entrada por minuto e 20
requisições por dia para Hydrogen. A tela informa atraso de até 15 minutos nos
dados de uso; os limites não garantem capacidade. Foram planejadas no máximo
quatro chamadas por rodada e espera de 65 segundos entre rodadas, com interrupção
na primeira falha. Uma matriz completa de oito rodadas poderia exigir 32
chamadas e não caberia nesse teto diário.

Foi executada somente a rodada `baseline/transform`, com `gemini-4-hydrogen`,
`docs-v2`, limite de quatro chamadas, timeout de 120 segundos, e aplicação no
loopback. A primeira chamada terminou após cerca de 120 segundos com
`GoogleAPIError`; não houve navegação na aplicação nem resposta do agente.
A causa específica não foi estabelecida; não se pode concluir que foi cota,
indisponibilidade do modelo ou problema do cliente. Nenhuma outra rodada foi
executada. A consulta separada de metadados da API retornou o nome do modelo;
ela não comprova funcionamento de geração nem disponibilidade de quota.

O relatório privado da tentativa fica em
`.state/agent-runs/0e1393bc18df4604bdba5bdf1ba9f3aa.json`. O limite observado no
painel é para o projeto, não para uma chave individual. A tentativa não fornece
evidência sobre a capacidade do modelo de construir a URL; nem cluster, VM ou
Hubble foram usados. Resultados de Qwen e Gemini não são diretamente atribuíveis
apenas à capacidade do modelo, pois provedores e configuração também diferem.
