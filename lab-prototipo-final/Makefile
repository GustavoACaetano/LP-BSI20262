.DEFAULT_GOAL := help
export PATH := $(CURDIR)/.state/bin:$(PATH)
PYTHON ?= .venv/bin/python
DB_PATH ?= $(CURDIR)/.state/lab.sqlite3
AGENT_ARGS ?= --variant control
.PHONY: help setup tools doctor doctor-cluster run test syntax check up down experiment status logs interfaces observe agent agent-setup lint format verify benchmark
help:
	@printf '%s\n' \
	 'Local: make setup -> make check -> make run (127.0.0.1:8080)' \
	 'Completo: make tools -> make doctor-cluster -> make up -> make experiment' \
	 'setup          Cria .venv e instala o projeto com extras dev' \
	 'tools          Instala kind, kubectl, Helm, Hubble e containerlab em .state/bin' \
	 'up / down      Cluster + workloads + clientes / remove clientes e cluster; preserva dados' \
	 'experiment     Smoke pelos dois clientes containerlab, via NodePort' \
	 'status / logs  Estado de cluster, clientes e interfaces / últimos logs da aplicação' \
	 'interfaces     Inicia interfaces em loopback; ACTION=up|down|status (padrão up)' \
	 'observe        Captura Hubble L7 em .state/hubble.jsonl; Ctrl-C encerra captura' \
	 'verify         Verifica observabilidade por API após make interfaces' \
	 'lint / format  Verifica / aplica regras Ruff em app, tools e tests' \
	 'agent-setup    Instala SDK opcional no mesmo .venv' \
	 'agent          Agente opcional; usa AGENT_ARGS e pode consumir quota' \
	 'doctor / doctor-cluster  Preflight local / infraestrutura, sem provisionar'
setup:
	python3 -m venv .venv
	.venv/bin/python -m pip install -e '.[dev]'
tools:
	./scripts/tools.sh
doctor:
	@PYTHON="$(PYTHON)" ./scripts/doctor.sh local
doctor-cluster:
	@./scripts/doctor.sh cluster
run: doctor
	DB_PATH="$(DB_PATH)" "$(PYTHON)" -m app.main
test: doctor
	"$(PYTHON)" -m pytest
syntax:
	@for script in scripts/*.sh; do bash -n "$$script" || exit; done
lint:
	"$(PYTHON)" -m ruff check app tools tests
	"$(PYTHON)" -m ruff format --check app tools tests
format:
	"$(PYTHON)" -m ruff check --fix app tools tests
	"$(PYTHON)" -m ruff format app tools tests
check: test syntax lint
up:
	./scripts/up.sh
down:
	./scripts/destroy.sh
experiment:
	./scripts/topology.sh test
status logs:
	@./scripts/inspect.sh $@
ACTION ?= up
interfaces:
	@./scripts/access.sh $(ACTION)
observe:
	./scripts/observe.sh
agent:
	"$(PYTHON)" tools/llm_agent.py $(AGENT_ARGS)

verify:
	"$(PYTHON)" tools/check_observability.py
agent-setup:
	"$(PYTHON)" -m pip install -e '.[agent]'

benchmark:
	"$(PYTHON)" tools/benchmark_metrics.py
