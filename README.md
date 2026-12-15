# Cilium Lab — Prototipação de observabilidade de rede em Kubernetes

## Vídeo de apresentação sobre o tema
[![Apresentação - Identificando Tráfego de Agentes de IA com eBPF](https://i9.ytimg.com/vi_webp/266UlbZLS38/mq1.webp?sqp=CLTuhtkG-oaymwEmCMACELQB8quKqQMa8AEB-AH-CYAC0AWKAgwIABABGGIgYihiMA8=&rs=AOn4CLCT6JePvU1UHOdB68xAA_DltuFbkA)](https://youtu.be/266UlbZLS38)

---

Para trabalhar com agentes neste repositório, consulte [AGENTS.md](AGENTS.md).
As skills de operação, experimentos e evolução das instruções ficam em
[.agents/skills](.agents/skills). O laboratório atual está em
[lab-prototipo-final](lab-prototipo-final/README.md).

Este repositório reúne os materiais de apoio para um projeto de pesquisa e prototipação em redes de Kubernetes com foco em Cilium, eBPF e observabilidade de tráfego. A proposta central do trabalho é explorar a ideia de metrificar o tráfego originado por agentes de IA, avaliando a viabilidade de monitorar e classificar fluxos de rede em ambientes containerizados.

A estrutura do projeto foi organizada para permitir:

- a criação de um ambiente local com Kubernetes usando kind
- a instalação e configuração do Cilium como CNI
- a observação de tráfego com Hubble
- a validação de políticas de rede e isolamento de serviços
- a evolução do protótipo para cenários mais próximos da proposta acadêmica

---

## Contexto do projeto

O tema do grupo foi definido como: "Metrificação do Tráfego Originado Por Agentes de IA".

A ideia parte da necessidade de entender como o tráfego gerado por sistemas autônomos, assistentes inteligentes ou agentes de IA se comporta dentro de um ambiente de microserviços e clusters Kubernetes. O uso de tecnologias baseadas em eBPF, como Cilium, oferece uma base natural para observar fluxos de rede em nível de kernel, com baixa sobrecarga e melhor visibilidade sobre comunicação entre containers e serviços.

O objetivo geral é avaliar se é possível construir um protótipo que permita:

- identificar fontes de tráfego gerado por agentes de IA
- observar padrões de comunicação entre serviços
- aplicar políticas de rede e isolamento
- coletar métricas de fluxo relevantes para análise e pesquisa

---

## Objetivo do laboratório

O laboratório tem como foco demonstrar, de forma prática, o funcionamento do Cilium em um cluster Kubernetes e preparar a base para a evolução da proposta de projeto. Em termos de escopo inicial, o repositório busca mostrar:

- criação de uma VM Ubuntu para ambiente de testes
- provisionamento de um cluster Kubernetes local com kind
- instalação do Cilium e do Hubble
- observabilidade de tráfego dentro do cluster
- aplicação de políticas de rede com CiliumNetworkPolicy
- validação de comunicação entre serviços em um ambiente simples

---

## Estrutura do repositório

```text
.
├── README.md
├── install-vm.md
├── setup-vm.md
├── lab-prototipo-inicial/
│   ├── README.md
│   ├── lab-app.yaml
│   ├── lab-services.yaml
│   └── policy.yaml
├── lab-prototipo-intermediario/
│   ├── README.md
│   ├── lab-app.yaml
│   ├── lab-services.yaml
│   ├── lab-trafego.yaml
│   ├── policy.yaml
│   ├── agentes-ia.txt
│   └── metricas-agentes-ia.sh
├── lab-prototipo-final/       # Laboratório atual: aplicação, kind, containerlab e observabilidade
├── slides
│   ├── Proposta de Projeto - Lab Pesq.pptx
```

---

## Documentos principais

- [install-vm.md](install-vm.md): criação da máquina virtual Ubuntu (VirtualBox validado; virt-manager preservado)
- [setup-vm.md](setup-vm.md): preparação da VM e Docker para o laboratório final; instalação manual de kind, Cilium e Hubble para os protótipos inicial e intermediário
- [lab-prototipo-final/VM-192.168.122.131.md](lab-prototipo-final/VM-192.168.122.131.md): execução do laboratório final em VM, com túnel SSH
- [lab-prototipo-final/SOLUCAO-DE-PROBLEMAS.md](lab-prototipo-final/SOLUCAO-DE-PROBLEMAS.md): erros comuns de instalação e execução, com causa e correção
- [lab-prototipo-inicial/README.md](lab-prototipo-inicial/README.md): descrição do protótipo inicial do laboratório
- [lab-prototipo-inicial/lab-app.yaml](lab-prototipo-inicial/lab-app.yaml): manifest com os pods de exemplo do ambiente
- [lab-prototipo-inicial/lab-services.yaml](lab-prototipo-inicial/lab-services.yaml): serviços do cluster para comunicação interna
- [lab-prototipo-inicial/policy.yaml](lab-prototipo-inicial/policy.yaml): política de rede para limitar a comunicação entre pods
- [lab-prototipo-intermediario/README.md](lab-prototipo-intermediario/README.md): protótipo que metrifica requisições de agentes de IA autodeclarados pelo User-Agent
- [Proposta de Projeto - Lab Pesq.pptx](Proposta%20de%20Projeto%20-%20Lab%20Pesq.pptx): apresentação inicial da proposta do projeto

---

## Fluxo recomendado

O laboratório atual está em [lab-prototipo-final](lab-prototipo-final/README.md).
Dentro desse diretório, use `make setup`, `make tools`, `sudo -v`, `make up` e
`make experiment`. `make interfaces` abre os painéis em loopback; `make check`
executa testes e verificações locais. Containerlab e kind integram o fluxo principal.

Os protótipos inicial e intermediário continuam disponíveis para estudar as etapas
anteriores. A VM é uma opção de execução; não é requisito para desenvolver/testar
apenas a aplicação. Siga o README final para requisitos e operação atual.

---

## Prototipo inicial

O diretório [lab-prototipo-inicial](lab-prototipo-inicial) contém a base inicial do laboratório:

- [lab-prototipo-inicial/lab-app.yaml](lab-prototipo-inicial/lab-app.yaml) cria os pods `frontend`, `backend` e `database`
- [lab-prototipo-inicial/lab-services.yaml](lab-prototipo-inicial/lab-services.yaml) expõe a comunicação entre os serviços dentro do cluster
- [lab-prototipo-inicial/policy.yaml](lab-prototipo-inicial/policy.yaml) limita a comunicação para demonstrar a aplicação de políticas de rede com Cilium

Esse protótipo funciona como ponto de partida para validar conceitos essenciais de rede, isolamento e observabilidade. A partir dele, a proposta pode evoluir para cenários mais complexos, incluindo identificação e medição de tráfego associado a agentes de IA.

---

## Protótipo intermediário

O diretório [lab-prototipo-intermediario](lab-prototipo-intermediario) parte da mesma base e adiciona a metrificação do tráfego de agentes de IA:

- [lab-prototipo-intermediario/lab-trafego.yaml](lab-prototipo-intermediario/lab-trafego.yaml) cria um gerador de tráfego que envia requisições ao `frontend` com User-Agents de agentes de IA e de navegadores comuns
- [lab-prototipo-intermediario/policy.yaml](lab-prototipo-intermediario/policy.yaml) adiciona uma política L7 que faz o Cilium inspecionar o HTTP do `frontend`, permitindo que o Hubble registre o `User-Agent`
- [lab-prototipo-intermediario/metricas-agentes-ia.sh](lab-prototipo-intermediario/metricas-agentes-ia.sh) lê os fluxos do Hubble e contabiliza quantas requisições vêm de agentes de IA autodeclarados

---

## Observação

Este repositório foi organizado para facilitar a reprodução do ambiente e a compreensão do problema de pesquisa. Em sua etapa inicial, ele funciona como laboratório técnico de referência para Cilium e eBPF; em sua evolução, pode se transformar em um protótipo acadêmico aplicado à métrificação de tráfego originado por agentes de IA.
