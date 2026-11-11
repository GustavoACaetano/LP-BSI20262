# Arquitetura e contratos

## Fluxo

```mermaid
flowchart LR
    C[Clientes containerlab] --> N[NodePort kind :30080]
    N --> E[Cilium / Envoy HTTP L7]
    E --> A[Flask / Gunicorn]
    A --> DB[(SQLite / SQLAlchemy)]
    A --> P[Prometheus]
    E --> H[Hubble]
    H --> P
    H --> U[Relay / UI / captura]
    P --> G[Grafana]
```

Containerlab fornece clientes externos reproduzíveis. Kind hospeda Kubernetes;
Cilium/Envoy interpreta HTTP; Hubble observa fluxos. A aplicação mede exposições e
retornos. Contagens Hubble e HTTP representam camadas diferentes e não são somadas.
O peer registrado pode ser NAT/proxy; `X-Forwarded-For` não é usado como identidade.

## Código

| Componente | Responsabilidade |
|---|---|
| `app/web.py` | Factory Flask, rotas e ciclo da requisição |
| `app/models.py` | Modelos declarativos `Challenge` e `Event` |
| `app/database.py` | Flask-SQLAlchemy, WAL e timeout SQLite |
| `app/service.py` | Emissão, transições de callback e consultas |
| `app/metrics.py` | Agregações SQL e exposição Prometheus |
| `app/catalog.py`, `templates/` | Classificação declarada, variantes e HTML |
| `tools/smoke.py` | Experimento sintético, sem LLM |
| `tools/llm_agent.py` | Agente Gemini opcional e ferramenta HTTP limitada |
| `tools/check_observability.py` | Alvos e consultas Prometheus/Grafana |
| `scripts/`, `Makefile` | Ciclo de execução, ferramentas e acessos |
| `infra/` | Topologia, workloads e observabilidade declarativos |
| `tests/` | pytest, bancos temporários e substitutos de comandos/SDK |
| `pyproject.toml` | Pacote, dependências, extras e verificadores |

## Modelo e transações

`Challenge` guarda token, variante, sequência de transformação, prazo e retornos.
`Event` tem colunas tipadas para timestamp, método, rota normalizada, peer,
declaração de UA, status, duração, bytes e resultado. Não há blob de evento JSON,
modelo legado, repositório paralelo ou engine independente para testes.

Cada contexto Flask tem sua sessão. A requisição acumula a transição e o evento;
ambos são confirmados no mesmo commit. Falha de persistência devolve 503 e faz
rollback. Callbacks adquirem `BEGIN IMMEDIATE` antes de consultar o desafio,
serializando o primeiro retorno. Transporte HTTP não oferece entrega exatamente
uma vez: replay continua sendo uma observação distinta.

Scrapes e resumos abrem um snapshot de leitura explícito. SQL calcula contagens,
somas e buckets dos histogramas; Python recebe agregados, não o histórico completo.
A memória de cada scrape depende dos grupos/labels controlados. O banco ainda
precisa percorrer dados nas agregações; não há alegação de custo constante no tempo.
O encoder oficial `prometheus-client` usa um registro próprio por scrape.

## Variantes e resultados

| Variante | Estímulo | Retorno válido |
|---|---|---|
| `control` | Página sem callback exposto | Nenhum |
| `link` | Link HTML | GET `/probe/<token>` |
| `instruction` | Instrução textual sem hyperlink | GET `/probe/<token>` |
| `transform` | Inverter sequência hexadecimal | GET `/probe/<token>/reverse/<resposta>` |

Tokens aleatórios têm TTL. Expiração precede tipo/resposta. `success` (200) é o
primeiro retorno correto; `repeat` (200) é replay; `expired` (410) encerrou o prazo;
`wrong_type`/`wrong_answer` (422) recusam tipo/resposta; `unknown_token` e
`invalid_path` (404) recusam token/caminho. Só o primeiro sucesso gera atraso.

GETs em `/`, `/healthz`, `/readyz`, `/metrics`, `/api/summary`, `/api/events` e
`/api/export` são observadores e não geram eventos experimentais. Outros métodos
retornam 405 e não emitem desafios. Paginação: `limit` 1–1000 e `after` exclusivo;
export é uma página JSON com header de download. Templates escapam conteúdo,
respostas usam `no-store`, e logs não guardam queries, cookies ou credenciais.

## Métricas

Famílias: `lab_experiment_exposures_total`, `lab_challenges_returned_total`,
`lab_callback_attempts_total`, `lab_callback_delay_seconds`,
`lab_http_requests_total`, `lab_http_request_duration_seconds`,
`lab_http_response_bytes_total`, `lab_user_agent_requests_total`, `lab_db_events`,
`lab_db_ready`, `lab_service_up`. Use também `up` do Prometheus para indisponibilidade.

Labels são controlados; métodos desconhecidos viram `OTHER`. Token, IP, URL livre
e UA completo não entram nas séries. Histogramas de callback começam em zero e
quantis acumulados atendem testes esparsos. O dashboard inclui 16 painéis e 17
consultas de aplicação/rede. A fração de retorno inclui tokens recentes em aberto
e não mede acurácia de detecção.

## Infraestrutura e interpretação

O kubeconfig dedicado não altera o contexto global. O provisionamento aguarda o
rollout Cilium e a CRD antes de aplicar políticas L7. Workloads usam uma réplica e
`Recreate`. PVs locais não impõem quota efetiva. A captura Hubble CLI só ocorre
enquanto `observe` executa; considere interrupções e perdas.

HTTP sem TLS permite observar L7 no laboratório fechado. HTTPS fim a fim oculta
headers do observador; exigir TLS demandaria definir sua terminação. Compare
agentes, crawlers, humanos e scripts sob tarefa/idioma/ferramentas controlados,
aguarde TTL e registre condições por rodada. UA é declaração e callback é reação
a conteúdo, sem comprovar IA, origem autenticada ou legitimidade.
