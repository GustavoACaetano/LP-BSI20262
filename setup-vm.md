# Cilium Lab — Preparação da máquina virtual

Este guia continua a configuração iniciada em [`install-vm.md`](./install-vm.md), após a
instalação do Ubuntu Server e o primeiro login na máquina virtual.

Ele tem duas partes:

- **Passos 1 a 5 — laboratório final** ([lab-prototipo-final](lab-prototipo-final/README.md)):
  preparar a VM, instalar o Docker, obter o código e executar. As demais ferramentas
  (kind, kubectl, Helm, Hubble CLI e containerlab) são baixadas por `make tools`, em
  `.state/bin`, nas versões fixadas pelo projeto.
- **Passos 6 a 13 — protótipos inicial e intermediário:** instalação manual de kind,
  Cilium e Hubble, necessária apenas para esses protótipos. **Não é necessária** para o
  laboratório final e não deve ser misturada com ele: evite manter os dois clusters ao
  mesmo tempo (memória) e prefira as versões de `.state/bin`.

Em caso de erro, consulte
[lab-prototipo-final/SOLUCAO-DE-PROBLEMAS.md](lab-prototipo-final/SOLUCAO-DE-PROBLEMAS.md).

> **Última validação:** 10/12/2026 — Ubuntu Server 26.04.1 (Python 3.14 no sistema; a
> imagem do laboratório usa `python:3.12-slim`), catálogo `2026-10-14`. O README do
> laboratório documenta Ubuntu 24.04.

---

## 1. Atualizar o sistema

Após reiniciar a máquina e fazer login no Ubuntu, atualize a lista de pacotes e os
pacotes instalados:

```bash
sudo apt update && sudo apt upgrade -y
```

> Se o `apt update` informar `Release file ... is not valid yet`, o relógio da VM está
> atrasado: veja [Relógio da VM atrasado](lab-prototipo-final/SOLUCAO-DE-PROBLEMAS.md#apt-release-file-is-not-valid-yet-relógio-da-vm-atrasado).

---

## 2. Instalar ferramentas básicas

Instale as ferramentas que serão utilizadas durante o laboratório:

```bash
sudo apt install -y \
  curl \
  wget \
  git \
  vim \
  jq \
  net-tools \
  iproute2 \
  iputils-ping \
  dnsutils \
  ca-certificates \
  gnupg \
  lsb-release \
  apt-transport-https \
  make \
  unzip \
  python3 \
  python3-venv \
  python3-pip
```

`make`, `python3-venv` e `unzip` são exigidos pelo laboratório final
(`make setup` cria um `.venv`).

---

## 3. Instalar o Docker

Se `docker info` já funcionar sem `sudo`, pule este passo.

### Opção A — repositório oficial do Docker

```bash
sudo install -m 0755 -d /etc/apt/keyrings
sudo curl -fsSL https://download.docker.com/linux/ubuntu/gpg -o /etc/apt/keyrings/docker.asc
sudo chmod a+r /etc/apt/keyrings/docker.asc

echo \
  "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.asc] https://download.docker.com/linux/ubuntu $(. /etc/os-release && echo "$VERSION_CODENAME") stable" | \
  sudo tee /etc/apt/sources.list.d/docker.list > /dev/null

sudo apt update
sudo apt install docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin -y
```

### Opção B — pacote do próprio Ubuntu

Use-a se o `apt update` da opção A reclamar de repositório inexistente para o codinome
da sua versão do Ubuntu (versões recém-lançadas podem ainda não ter pacotes no
repositório da Docker):

```bash
sudo apt install -y docker.io
```

### Permitir o uso sem `sudo`

```bash
sudo usermod -aG docker $USER
```

Encerre a sessão e entre novamente (ou execute `newgrp docker`) para que a alteração
tenha efeito. Confirme:

```bash
docker info
```

Se aparecer `permission denied ... docker.sock`, a sessão ainda não recebeu o grupo
`docker`: veja a [solução de problemas](lab-prototipo-final/SOLUCAO-DE-PROBLEMAS.md#permission-denied-while-trying-to-connect-to-the-docker-api).

---

## 4. Obter o código do laboratório

**Por Git**, direto na VM (a rede NAT dá acesso à internet):

```bash
git clone <URL-do-repositório> ~/LP-BSI20262-main
```

**Por cópia do arquivo `.zip`**, a partir do host. Use o nome real do arquivo, e o
terminal **do host**, não o da VM:

```bash
scp -P 2222 LP-BSI20262-main.zip <usuario>@127.0.0.1:~/
```

Na VM:

```bash
unzip LP-BSI20262-main.zip
```

---

## 5. Executar o laboratório final

Os comandos abaixo rodam **na VM** e **dentro da pasta do laboratório** (um `make` na
pasta inicial resulta em `No rule to make target`):

```bash
cd ~/LP-BSI20262-main/lab-prototipo-final
make setup
make tools
sudo -v                 # em linha própria: autoriza o containerlab na sessão
make doctor-cluster
make up
make experiment
make interfaces
```

`make tools` e `sudo -v` devem ficar em **linhas separadas** (ou ligados por `&&`).
O fluxo completo, o túnel SSH para ver os painéis no navegador do host, os valores de
referência e o encerramento estão em
[lab-prototipo-final/VM-192.168.122.131.md](lab-prototipo-final/VM-192.168.122.131.md).

---

# Parte B — Protótipos inicial e intermediário (instalação manual)

Os passos abaixo preservam o procedimento original para os protótipos
[inicial](lab-prototipo-inicial/README.md) e
[intermediário](lab-prototipo-intermediario/README.md). O laboratório final não os usa.

## 6. Instalar o kind

Baixe o executável do **kind**:

```bash
curl -Lo ./kind https://kind.sigs.k8s.io/dl/v0.33.0/kind-linux-amd64
```

Dê permissão de execução:

```bash
chmod +x ./kind
```

Mova o executável para `/usr/local/bin`:

```bash
sudo mv ./kind /usr/local/bin/kind
```

Verifique a instalação:

```bash
kind version
```

---

## 7. Criar o cluster Kubernetes

Crie um cluster local utilizando o kind:

```bash
kind create cluster
```

---

## 8. Instalar o Cilium CLI

Obtenha a versão estável atual do Cilium CLI:

```bash
CILIUM_CLI_VERSION=$(curl -s https://raw.githubusercontent.com/cilium/cilium-cli/main/stable.txt)
```

Defina a arquitetura da máquina:

```bash
CLI_ARCH=amd64
if [ "$(uname -m)" = "aarch64" ]; then CLI_ARCH=arm64; fi
```

Baixe o Cilium CLI e o arquivo de checksum:

```bash
curl -L --fail --remote-name-all \
  https://github.com/cilium/cilium-cli/releases/download/${CILIUM_CLI_VERSION}/cilium-linux-${CLI_ARCH}.tar.gz{,.sha256sum}
```

Valide o arquivo baixado:

```bash
sha256sum --check cilium-linux-${CLI_ARCH}.tar.gz.sha256sum
```

Instale o binário em `/usr/local/bin`:

```bash
sudo tar xzvfC cilium-linux-${CLI_ARCH}.tar.gz /usr/local/bin
```

Remova os arquivos utilizados na instalação:

```bash
rm cilium-linux-${CLI_ARCH}.tar.gz{,.sha256sum}
```

---

## 9. Instalar o Cilium

Instale o Cilium no cluster Kubernetes:

```bash
cilium install 1.20.2
```

---

## 10. Habilitar o Hubble

Habilite o Hubble no cluster:

```bash
cilium hubble enable
```

---

## 11. Instalar o kubectl

No Ubuntu, instale o cliente do Kubernetes:

```bash
sudo apt update
sudo apt install -y kubectl
```

Se preferir usar a instalação oficial do repositório do Kubernetes, também é possível seguir este procedimento:

```bash
sudo apt-get update
sudo apt-get install -y ca-certificates curl

curl -fsSL https://pkgs.k8s.io/core:/stable:/v1.34/deb/Release.key | \
  sudo gpg --dearmor -o /etc/apt/keyrings/kubernetes-apt-keyring.gpg

echo 'deb [signed-by=/etc/apt/keyrings/kubernetes-apt-keyring.gpg] https://pkgs.k8s.io/core:/stable:/v1.34/deb/ /' | \
  sudo tee /etc/apt/sources.list.d/kubernetes.list

sudo apt-get update
sudo apt-get install -y kubectl
```

---

## 12. Instalar o Hubble CLI

Instale o cliente do Hubble para inspecionar fluxos de rede do cluster:

```bash
sudo apt update

sudo apt install -y kubectl

HUBBLE_VERSION=$(curl -s https://raw.githubusercontent.com/cilium/hubble/main/stable.txt)

HUBBLE_ARCH=amd64

if [ "$(uname -m)" = "aarch64" ]; then HUBBLE_ARCH=arm64; fi

curl -L --fail --remote-name-all https://github.com/cilium/hubble/releases/download/$HUBBLE_VERSION/hubble-linux-${HUBBLE_ARCH}.tar.gz{,.sha256sum}

sha256sum --check hubble-linux-${HUBBLE_ARCH}.tar.gz.sha256sum

sudo tar xzvfC hubble-linux-${HUBBLE_ARCH}.tar.gz /usr/local/bin

rm hubble-linux-${HUBBLE_ARCH}.tar.gz{,.sha256sum}
```

> Esse comando instala o binário `hubble` e deixa o cliente pronto para uso.

---

## 13. Laboratório de protótipo inicial

A parte de criação da infraestrutura do primeiro laboratório foi separada em uma pasta dedicada para manter o guia principal de instalação mais enxuto.

Consulte a pasta [lab-prototipo-inicial](lab-prototipo-inicial) e siga os passos documentados em [lab-prototipo-inicial/README.md](lab-prototipo-inicial/README.md).

Nessa pasta você encontrará os arquivos:

- [lab-prototipo-inicial/lab-app.yaml](lab-prototipo-inicial/lab-app.yaml)
- [lab-prototipo-inicial/lab-services.yaml](lab-prototipo-inicial/lab-services.yaml)
- [lab-prototipo-inicial/policy.yaml](lab-prototipo-inicial/policy.yaml)

Você pode validar a infraestrutura com os comandos abaixo:

```bash
kubectl get pods
kubectl get svc
kubectl get cnp
```

Se tudo estiver correto, a infraestrutura do protótipo já pode ser observada com Hubble e Cilium.
