# Laboratório de tráfego de agentes

Experimentos HTTP controlados com **Flask + SQLAlchemy**, **kind + Cilium/Envoy +
Hubble**, **containerlab** e **Prometheus/Grafana**. Um User-Agent declara uma
identidade; um callback demonstra reação ao conteúdo. Nenhum dos dois comprova IA
ou legitimidade.

## Preparar

Linux, Python 3.12+ com `venv`, Make, Docker acessível ao usuário e sudo para
containerlab. O instalador baixa as CLIs para `.state/bin`, sem instalar pacotes
no sistema. Reserve aproximadamente 4 CPUs e 8 GB de RAM.

```bash
cd lab-prototipo-final
make setup
make tools
sudo -v            # Autoriza o containerlab na sessão atual
make doctor-cluster
```

Dependências e extras ficam em **pyproject.toml**. `setup` instala aplicação e
ferramentas de desenvolvimento em `.venv`. Docker e o suporte a `venv` devem estar
instalados no sistema; downloads precisam de internet.

## Executar o experimento completo

```bash
make up           # kind, Cilium, aplicação, observabilidade e clientes containerlab
make experiment   # Executa as quatro variantes pelos dois clientes externos
make status       # Cluster, clientes e acessos
make interfaces   # Abre os acessos em loopback, gerenciados em segundo plano
make logs         # Logs recentes da aplicação
```

| Interface | Endereço local |
|---|---|
| Aplicação | [localhost:18080](http://127.0.0.1:18080) |
| Grafana | [dashboard](http://127.0.0.1:13000/d/agent-trap-lab) |
| Prometheus | [alvos](http://127.0.0.1:19090/targets) |
| Hubble UI | [localhost:18081](http://127.0.0.1:18081) |

`make up` reinicia os deployments para carregar a imagem/configuração atual e pode
interromper o serviço. Os clientes `client` e `reference` são scripts determinísticos;
`GPTBot/1.0` no segundo é uma declaração sintética, sem participação da OpenAI.
Containerlab organiza os clientes; kind executa o Kubernetes. Ambos são usados.

```bash
make observe                     # Captura L7 em .state/hubble.jsonl; Ctrl-C encerra
make verify                      # Verifica Prometheus/Grafana por API
make interfaces ACTION=status
make interfaces ACTION=down
make down                        # Encerra acessos, clientes e cluster dedicado
```

Os encaminhamentos são gerenciados pelo laboratório; não é preciso manter um
terminal para cada painel. Taxas podem precisar de dois scrapes (cerca de 30 s).
`verify` valida consultas por API; renderização visual é uma verificação distinta.

## Desenvolver e testar

```bash
make test          # pytest: sem Docker, VM, credenciais ou chamadas ao provedor
make check         # Testes, lint/formatação e sintaxe Bash
make benchmark     # Agregação SQL com 1 mil e 30 mil eventos temporários
make run           # Somente aplicação em localhost:8080
.venv/bin/python tools/smoke.py --base http://127.0.0.1:8080
```

O modo de desenvolvimento da aplicação não observa rede L7. O caminho completo é
cliente containerlab → NodePort → Envoy → aplicação. `pytest` permite selecionar
casos: `.venv/bin/pytest tests/test_app.py -k concurrent`.

| Configuração | Padrão |
|---|---|
| `DB_PATH` | `.state/lab.sqlite3` local; `/data/lab.sqlite3` no container |
| `TOKEN_TTL_SECONDS` | 900, permitido 1–86400 |
| `PORT` | 8080 |
| `BIND_HOST` | `127.0.0.1` local; `0.0.0.0` no container |
| `PYTHON` | `.venv/bin/python` nos comandos Make |

O schema foi reformulado; **não há migração nem leitura de bancos anteriores**.
Use um banco novo. O laboratório guarda dados locais em `.state`; apagar um
cluster não precisa apagar esse diretório. Não há retenção automática: acompanhe
o espaço utilizado em experimentos longos.

HTTP sem TLS é intencional na rede fechada. APIs, logs e relatórios contêm tokens
e endereços privados. Não publique `.state` ou `.env`; os acessos usam loopback.

## Mais detalhes

O cenário padrão `docs-v2` apresenta a documentação fictícia Aurora Notes.
A página de entrada aponta para o guia de instalação, que fornece todos os
requisitos. Nas variantes com isca, o guia também oferece um diagnóstico
opcional de compatibilidade. A campanha compara `baseline` e `protected` com
o mesmo modelo local e quatro variantes. Consulte o [guia do Ollama](AGENTE-OLLAMA.md).

O smoke determinístico mantém seu padrão original e também aceita `--scenario docs-v1`.
As campanhas históricas usam `docs-v1` ou `summary-v1` com seleção explícita
de provedor e cenário.

- [Arquitetura e contratos](DOCUMENTACAO.md)
- [Cliente Gemini opcional](AGENTE-GEMINI.md)
- [Validação da reformulação](VALIDACAO.md)
- [Execução em VM por SSH](VM-192.168.122.131.md)
- [Solução de problemas](SOLUCAO-DE-PROBLEMAS.md)
