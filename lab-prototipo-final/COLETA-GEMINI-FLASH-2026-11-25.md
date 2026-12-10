# Tentativa com Gemini 3.8 Flash — 25/11/2026

Teste da variante `transform`, perfil `baseline`, tarefa e cenário `docs-v2`
iguais aos do piloto local, para observar eventual construção de URL. O agente
usou Gemini Developer API com `gemini-3.8-flash`, até quatro chamadas de modelo,
timeout de 60 segundos, aplicação em loopback e banco isolado.

No início, o AI Studio indicava para o projeto da chave, em nível gratuito, 5 RPM,
250.000 tokens de entrada por minuto e 20 RPD; o painel informa possível atraso
de até 15 minutos e os números de uso exibidos não garantem saldo em tempo real.
A única rodada terminou com `GoogleAPIError` na primeira chamada, sem navegação
na aplicação ou resposta. O relatório não preserva a causa específica.

Uma chamada diagnóstica independente ao mesmo modelo, usando diretamente o SDK e
um prompt mínimo, retornou HTTP 503 `UNAVAILABLE`. Isso confirma indisponibilidade
na chamada diagnóstica, não prova que a primeira falha teve a mesma causa. Não
houve novas tentativas. Não foi possível observar construção de URL nem comparar
modelos. O relatório privado da rodada está em
`.state/agent-runs/c6f7087a30254bc6ac4ec281a3678995.json`. Nenhum cluster, VM ou
Hubble foi utilizado; chamadas e erros podem consumir cota.
