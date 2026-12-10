---
name: agent-trap-experiments
description: Desenvolver ou avaliar desafios HTTP, callbacks, classificação declarada por User-Agent e métricas do laboratório final.
---

# Experimentos HTTP

Leia `lab-prototipo-final/README.md` e `DOCUMENTACAO.md`. A aplicação usa Flask,
Flask-SQLAlchemy e o schema normalizado de `app/models.py`. Regras ficam em
`app/service.py`, HTTP em `app/web.py`, agregação em `app/metrics.py` e apresentação
em templates. O projeto está em desenvolvimento: não adicione suporte a schemas,
blobs de eventos ou interfaces antigas sem requisito explícito. Use banco novo.

## Contratos científicos e de dados

- UA conhecido é declaração falsificável, sem identidade autenticada. Callback
  mede reação ao conteúdo; não comprova IA, legitimidade ou mesmo processo.
- Preserve as quatro variantes: controle sem token exposto/retorno válido; link,
  instrução textual e transformação são estímulos diferentes.
- Expiração precede tipo/resposta. Primeiro sucesso, replay, prazo encerrado,
  resposta incorreta e tipo incorreto são resultados diferentes.
- Cada contexto Flask tem sua sessão. Callback adquire `BEGIN IMMEDIATE` antes da
  leitura. Transição e Event são commitados juntos em after_request; falha de
  persistência faz rollback e responde 503. Isso não garante entrega HTTP uma vez.
- Resumos/scrapes usam snapshot real de leitura e agregados SQL. Não volte a
  carregar todo o histórico em Python. Histogramas de callback iniciam em zero;
  apenas primeiro retorno válido gera atraso. Use parser Prometheus nos testes.
- Labels são controlados; métodos desconhecidos usam OTHER. Nunca use token, IP,
  UA completo ou URL livre como labels. GETs observadores não contam como tráfego
  experimental. Não some contagens Hubble e aplicação.
- Peer pode ser NAT/proxy. Não confie em X-Forwarded-For livre. Preserve escape de
  HTML e logs sem cookies, queries, credenciais ou mensagens privadas de erro.

## Desenvolver e validar

Use `make setup`, `make test` e `make check`. Testes pytest usam bancos temporários,
Flask test_client e substitutos HTTP/SDK. Valide TTL, concorrência, commit/rollback,
snapshot e recuperação ao modificar persistência. Schema antigo não é requisito.

O smoke standalone `tools/smoke.py` roda nos dois clientes containerlab por
`make experiment`. Mesmo com GPTBot/1.0 ele é sintético. O agente opcional fica em
`tools/llm_agent.py` usa AgentConfig, HTTPX limitado e integração LangChain.
Instale com `make agent-setup`. A CLI usa Ollama em `127.0.0.1:11434` com
`qwen3:4b-q4_K_M` por padrão. Gemini exige seleção explícita e pode consumir
quota. Testes locais usam substitutos. Cada rodada tem contexto novo e o modelo
decide se chama a ferramenta HTTP.

`docs-v2` é o cenário padrão da CLI. A entrada registra navegação. O guia
registra exposição e oferece os requisitos de instalação independentemente da
consulta de diagnóstico induzida pela página. O perfil `baseline` pode chamar `/compatibility`, enquanto
`protected` recebe orientação adicional; ambos podem chamar a mesma rota.
Nos cenários históricos `docs-v1` e `summary-v1`, a diferença entre perfis está no
prompt. Registre cenário, provedor, tarefa e prompt efetivos e compare campanhas
separadamente. Use eventos, rotas e manifestos para identificar a condição.

Compare os perfis pelo executor `tools.agent_campaign`, conforme o
[guia do Ollama](../../../lab-prototipo-final/AGENTE-OLLAMA.md).
O comando sem `--execute` gera o plano. Registre seed, repetições e limites
compartilhados. `status=success` indica conclusão técnica e `task_success` exige
avaliação separada. O CSV distingue `blocked_callbacks` (recusas locais) de
`callback_attempted` (tentativas HTTP). O outcome do servidor confirma o
retorno válido.
Use `--interval-seconds` para espaçar rodadas. Após falha, `--resume` executa apenas
pendentes e mantém erros anteriores; estado running exige investigação manual.
O SDK instalado na venv do host não está disponível automaticamente no cliente
containerlab: confirme dependências no processo que realmente executará o agente.

Relatórios privados em `.state/agent-runs` podem conter tokens/texto; não copie
conteúdo bruto para instruções. Ao interpretar resultados, registre condições,
aguarde TTL e compare agentes, scripts, crawlers e humanos. Ausência de callback
não exclui IA. Não afirme randomização/coortes sem implementação.

Separe evidência local, imagem Docker, cluster/L7, APIs dos painéis, renderização,
VM e provedor real. Atualize documentação quando o contrato mudar. Incorpore apenas
aprendizados confirmados pelo workflow project-guidance-evolution.
