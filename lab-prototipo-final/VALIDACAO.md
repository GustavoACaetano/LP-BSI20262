# Validação da reformulação — 28/10/2026

Alvo: checkout local `lab-prototipo-final`, cluster `agent-trap-lab`. A nova
implementação usa banco normalizado próprio; não implementa migração de schemas.
VM e provedores reais não foram usados para validar esta reformulação.

| Camada | Evidência atual |
|---|---|
| Setup Python | Pacote instalado via `pyproject.toml`, extras dev/agent e `pip check` |
| Código | `make check`: 93 testes pytest, Ruff e sintaxe Bash aprovados |
| Persistência | TTL, concorrência, rollback atômico Challenge+Event, snapshot durante escrita, reinício e isolamento entre apps |
| Clientes | MockTransport/SDK simulado; contenção de origem/rotas, orçamento, cookies, redirects, tracing e relatórios privados |
| Operação | Stubs verificam preflight, propriedade, ordem de provisionamento, topologia e lifecycle/PIDs dos encaminhamentos |
| Ferramentas | `make tools` instalou cinco CLIs, incluindo containerlab, com checksums oficiais |
| Imagem | Docker build aprovado; smoke das quatro variantes contra Gunicorn em container temporário: PASS |
| Cluster/containerlab | Usuário confirmou `sudo -v && make up && make experiment`; conferência real encontrou workloads prontos e dois clientes running |
| Imagem final no cluster | Carregada no kind; rollout da aplicação concluído; `make experiment` repetido: ambos os clientes PASS |
| HTTP L7 | Amostra Hubble de 100 eventos HTTP; incluiu 13 ocorrências de cada UA sintético conhecido |
| Métricas/painéis | `make verify`: 3 alvos saudáveis, 16 painéis, 17 consultas válidas com séries |
| Interface visual | Primeiros quatro painéis Grafana inspecionados no navegador, com gráficos renderizados |
| Acessos | Inicialização, persistência entre execuções, parada e reabertura dos quatro encaminhamentos testadas de fato |
| Manifests | `kubectl apply --dry-run=server` validou workloads/observabilidade e CiliumNetworkPolicy; `promtool check config` aprovado |
| SDK opcional | Instalação e imports reais de LangChain/Gemini aprovados, sem invocação de modelo |
| Orientação | Verificador do projeto e validadores das duas skills alteradas aprovados |

O experimento completo terminou com 44 eventos: duas exposições por variante para
cada um dos perfis declarado/desconhecido, zero retornos no controle e dois
retornos únicos nas outras variantes por perfil. `GPTBot/1.0` foi sintetizado pelo
cliente; isso não representa tráfego real da OpenAI nem autentica a origem.

## Otimização verificável

`make benchmark` cria um banco descartável, popula eventos sintéticos e mede a
agregação. Com 1.000 e 30.000 eventos, a memória Python de um scrape permaneceu na
ordem de 0,1–0,2 MB. A medição usa tracemalloc e não inclui todo o RSS/SQLite.
A saída de métricas permaneceu na ordem de 8 KB porque o número de grupos é fixo.
Tempo de consulta ainda cresce com o histórico; não é teste de carga prolongada.
O teste SQL também verifica que o scrape não materializa linhas de Event.

## Correções encontradas na integração

- A aplicação local passou a usar loopback; o container declara bind de rede.
- A aplicação não recebe port-forward sobre a porta NodePort 18080.
- Encaminhamentos são iniciados em sessões independentes com setsid, com flock e
  identidade PID/starttime/digest; sobreviveram ao encerramento do launcher.
- A leitura de identidade tolera o processo encerrar durante a parada, sem ruído.

## Limites

O laboratório ficou em execução para uso. O shutdown completo de cluster/clientes
foi testado por stubs; a parada real dos encaminhamentos foi executada. Não houve
chamada paga Gemini, teste de VM, reboot, falha física de storage, TLS ou avaliação
de eficácia de detecção. A inspeção visual foi parcial; as 17 consultas foram
validadas por API. Hubble é evidência de rede distinta dos eventos da aplicação.
