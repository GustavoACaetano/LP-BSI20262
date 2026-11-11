---
name: agent-trap-operations
description: Operar, validar e diagnosticar o laboratório final kind, Cilium, Hubble e containerlab, localmente ou em VM.
---

# Operação do laboratório

Comece por `lab-prototipo-final/README.md`, Makefile e scripts atuais. O laboratório
completo usa kind para Kubernetes e containerlab para clientes externos. Os
protótipos inicial/intermediário e workloads de outros projetos têm escopo separado.
O caminho remoto da VM deve ser confirmado; não deduza rename a partir do checkout.

## Ciclo principal

- `make setup`: pacote/extras dev em .venv, a partir de pyproject.toml.
- `make tools`: kind, kubectl, Helm, Hubble e containerlab em .state/bin, com
  checksums oficiais. Docker, Make, Python/venv e sudo são requisitos do sistema.
- `make doctor`: dependências locais; `make doctor-cluster`: CLIs, Docker,
  permissões containerlab e propriedade da topologia/cluster, sem provisionar.
- Containerlab precisa de root/sudo. `sudo -v` no terminal do usuário pode autorizar
  seus próximos comandos nessa sessão; nunca solicite/grave a senha.
- `make up`: cluster dedicado, Cilium, imagem/workloads e clientes containerlab.
  Reaplicar reinicia deployments; pode interromper o serviço.
- `make experiment`: smoke determinístico nos dois clientes, pelo NodePort.
- `make status` / `make logs`: recursos/clientes/acessos e logs recentes.
- `make interfaces`: encaminhamentos em loopback gerenciados; ACTION=down|status.
  A aplicação usa o NodePort já publicado em 127.0.0.1:18080, sem port-forward que
  desviaria do caminho Envoy. Não mate processos alheios para liberar portas.
- `make observe`: captura Hubble no terminal e JSONL; não é coletor permanente.
- `make verify`: consultas Prometheus/Grafana por API, sem prova visual.
- `make down`: encerra acessos próprios, clientes e cluster dedicado; dados locais
  podem permanecer. Não use prune global ou exclusão da rede kind compartilhada.

Mantenha kubeconfig explícito .state/kubeconfig e contexto global intacto. Recuse
adoção de cluster/topologia homônimos sem verificar propriedade. Aguarde Cilium
Ready e CRD Established antes da política L7. containerlab resolve binário local ou
no PATH; não imponha um único caminho de instalação. Scripts antigos de acesso
systemd não fazem parte do fluxo atual.

## Validação e limites

Para código, `make check` cobre pytest, Ruff e sintaxe Bash. Testes de operação usam
stubs e não provam execução real. Quando infraestrutura estiver no escopo, confira
pods/PVC, clientes e tráfego L7; depois APIs dos painéis. Não confunda teste local
Flask/port-forward com cliente externo pelo NodePort. HTTP legível é requisito
para observar UA no Envoy; TLS fim a fim oculta os headers.

Falta de socket, sudo, rede ou Docker é limitação operacional, não motivo para
escalar modelo nem contornar permissão. Separe resultado local, Docker, cluster,
containerlab, VM, interfaces por API, renderização e LLM real.

Na VM, leia `lab-prototipo-final/VM-192.168.122.131.md`. Use loopback e túneis SSH;
IP, serviços e caminhos de uma instalação antiga não provam estado atual. Não
amplie exposição, storage ou acesso remoto por inferência de uma refatoração local.
Preserve configurações e recursos de outros laboratórios. Nunca registre senhas,
kubeconfig, chaves ou conteúdo bruto de capturas em instruções.

Documente alvo/resultado/limites e aplique project-guidance-evolution somente por
evidência confirmada. Não promova um estado remoto temporário a regra permanente.
