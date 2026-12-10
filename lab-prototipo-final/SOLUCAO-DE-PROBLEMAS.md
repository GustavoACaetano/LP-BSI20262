# Solução de problemas

Erros encontrados ao instalar e executar o laboratório em uma VM (VirtualBox, host
Pop!_OS 24.04, VM Ubuntu Server 26.04.1, catálogo `2026-10-14`), com causa e correção.
A seção [Previstos, não observados](#previstos-não-observados) reúne situações comuns
que ainda não ocorreram na validação.

**Onde rodar cada comando:** `host` é o computador com o VirtualBox; `VM` é a máquina
virtual. Comandos `make` rodam na VM, dentro de `lab-prototipo-final`.

| Fase | Sintoma |
| --- | --- |
| Host | [pacote do VirtualBox com dependências não atendidas](#virtualbox-dependências-não-atendidas-na-instalação-do-deb) |
| Instalação | [esqueci o usuário ou a senha da VM](#esqueci-o-usuário-ou-a-senha-da-vm) |
| Acesso | [Connection refused na porta 2222](#ssh-connect-to-host-127001-port-2222-connection-refused) · [VBoxManage: já bloqueada por uma sessão](#vboxmanage-startvm-the-vm-has-been-locked-by-a-session) |
| Sistema | [Release file is not valid yet](#apt-release-file-is-not-valid-yet-relógio-da-vm-atrasado) · [permission denied no docker.sock](#permission-denied-while-trying-to-connect-to-the-docker-api) |
| Make | [No rule to make target](#make-no-rule-to-make-target-experiment) · [`make tools, sudo -v`](#make-tools-sudo--v-imprime-a-versão-do-make) · [doctor-cluster acusa ferramentas ausentes](#make-doctor-cluster-acusa-kind-kubectl-ou-helm-ausentes) |
| Painéis | [painéis não abrem no host](#os-painéis-não-abrem-no-navegador-do-host) · [Address already in use](#bind-address-already-in-use-ao-abrir-o-túnel) · [Hubble UI vazia](#hubble-ui-sem-fluxos) · [make observe só mostra sondas](#make-observe-só-captura-kube-probe-e-prometheus) · [Grafana sem dados novos](#grafana-sem-dados-novos) |
| Dados | [fração de retorno abaixo de 100 %](#fração-de-retorno-abaixo-de-100-) |

---

## VirtualBox: dependências não atendidas na instalação do `.deb`

**Sintoma:** `apt install ./virtualbox-….deb` falha com *unmet dependencies*.

**Causa:** o pacote baixado é de uma base Ubuntu mais nova que a do host (por exemplo,
`resolute`, para um host baseado no Ubuntu 24.04 `noble`).

**Correção:** use o pacote que corresponde à base do host e remova o outro da pasta:

```bash
rm virtualbox-7.2_*resolute*.deb
sudo apt install ./virtualbox-7.2_*noble*.deb
lsmod | grep vbox          # vboxdrv, vboxnetflt, vboxnetadp
mokutil --sb-state         # Secure Boot ativo exige assinar os módulos (MOK)
```

---

## Esqueci o usuário ou a senha da VM

**Correção (recuperação pelo GRUB):**

1. Reinicie a VM e, durante o boot, mantenha pressionada a tecla **Shift** (BIOS) ou
   **Esc** (UEFI) para abrir o menu do GRUB.
2. Escolha *Advanced options for Ubuntu* e a entrada com *(recovery mode)*.
3. No menu de recuperação, abra *root — Drop to root shell prompt*.
4. No shell:

   ```bash
   mount -o remount,rw /
   ls /home                  # mostra os nomes de usuário existentes
   passwd <usuario>
   ```

5. Digite `exit` e escolha *resume* no menu, ou execute `reboot -f`.

O usuário e a senha devem ficar guardados fora do repositório.

---

## `ssh: connect to host 127.0.0.1 port 2222: Connection refused`

**Causa mais comum:** o comando foi executado **dentro da janela da VM**. Lá,
`127.0.0.1` é a própria VM, onde nada escuta na porta 2222. A regra de NAT existe
apenas no host.

**Correção:** execute `ssh -p 2222 <usuario>@127.0.0.1` em um terminal **do host**,
com o nome de usuário real da VM.

Se o erro persistir no host:

```bash
VBoxManage list runningvms        # cilium-lab deve estar listada
ss -ltn | grep 2222               # esperado: 127.0.0.1:2222 em LISTEN
```

Sem a linha de `LISTEN`, confira a regra *Settings → Network → Advanced → Port
Forwarding* (TCP, host `127.0.0.1:2222`, guest `22`). Logo após ligar a VM, aguarde
alguns segundos até o `sshd` iniciar; se ele não existir, instale o OpenSSH na VM
(`sudo apt install -y openssh-server`).

---

## `VBoxManage startvm`: "The VM has been locked by a session"

**Causa:** a VM **já está em execução**; não é uma falha. Confirme com
`VBoxManage list runningvms` e use a janela já aberta ou o SSH.

---

## `apt`: Release file is not valid yet (relógio da VM atrasado)

**Sintoma:** `apt update` recusa os repositórios com mensagens como
`Release file for … is not valid yet (invalid for another 11h …)`.

**Causa:** o relógio da VM ficou atrasado, por exemplo quando o host entrou em suspensão
com a VM ligada (no log do VirtualBox, `TM: Giving up catch-up attempt`). Ativar o NTP
(`timedatectl set-ntp true`) pode não resolver; na validação a VM continuou com
*System clock synchronized: no*.

**Correção:** compare `date -u` na VM com a hora UTC do host e acerte manualmente.
No host:

```bash
date -u '+%Y-%m-%d %H:%M:%S'
```

Na VM, com a data e a hora obtidas:

```bash
sudo date -u -s '2026-12-10 14:00:00'
sudo hwclock --systohc            # grava no relógio de hardware, antes de reiniciar
timedatectl                       # confira
sudo apt update
```

**Prevenção:** desligue a VM com `sudo poweroff` em vez de deixá-la ligada com o host
suspenso. Instalar os utilitários de convidado ajuda a sincronizar o relógio:

```bash
sudo apt install -y virtualbox-guest-utils
sudo reboot
```

---

## `permission denied while trying to connect to the Docker API`

**Sintoma:** `docker info` falha com `permission denied … /var/run/docker.sock`.

**Causa:** o usuário ainda não pertence ao grupo `docker` na sessão atual (a
associação só vale em um login novo).

**Correção:**

```bash
sudo usermod -aG docker $USER
newgrp docker                     # ou encerre a sessão e entre de novo
docker info
```

Se `docker info` já funcionar sem `sudo`, não é necessário alterar nada.

---

## `make`: No rule to make target 'experiment'

**Causa:** o comando foi executado na pasta inicial (`~`), e não em
`lab-prototipo-final`. O `Makefile` só existe nessa pasta.

**Correção:**

```bash
cd ~/LP-BSI20262-main/lab-prototipo-final
ls Makefile && make experiment
```

Vale para qualquer alvo (`make up`, `make observe`, `make verify`). Em cada terminal
novo da VM, entre na pasta antes.

---

## `make tools, sudo -v` imprime a versão do `make`

**Sintoma:** em vez de baixar as ferramentas, o `make` mostra a versão e depois o
`make doctor-cluster` acusa ferramentas ausentes.

**Causa:** em `make tools, sudo -v`, a vírgula faz o `make` interpretar `-v`
(*version*) como opção; o alvo `tools` não chega a executar.

**Correção:** use linhas separadas, ou `&&`:

```bash
make tools
sudo -v
# ou: make tools && sudo -v
```

---

## `make doctor-cluster` acusa kind, kubectl ou Helm ausentes

**Causa:** `make tools` não foi executado (ou foi interrompido). As CLIs ficam em
`.state/bin` e não são instaladas no sistema.

**Correção:** `make tools`, depois `sudo -v` e `make doctor-cluster` de novo. A saída
esperada inclui `OK: ferramentas e Docker disponíveis; cluster ainda não criado` e
`OK: containerlab disponível`. Se a mensagem sobre `sudo` aparecer, execute `sudo -v`
antes (o `doctor` exige `sudo -n true`, e a autorização expira com o tempo).

---

## Os painéis não abrem no navegador do host

**Causa:** os serviços escutam só no loopback **da VM**. O navegador do host precisa do
túnel SSH, que existe apenas enquanto o terminal que o abriu estiver aberto.

**Correção:** reabra o túnel no host (veja
[VM-192.168.122.131.md](VM-192.168.122.131.md#túnel-ssh-para-os-painéis)) e confirme na VM
que `make interfaces ACTION=status` mostra os quatro acessos ativos; se necessário,
`make interfaces`.

---

## `bind: Address already in use` ao abrir o túnel

**Causa:** um túnel anterior (ou outro programa) ainda usa uma das portas 18080, 13000,
19090 ou 18081 no host.

**Correção:**

```bash
ss -ltnp | grep -E ':(18080|13000|19090|18081)\b'
```

Encerre o processo `ssh` antigo (o PID aparece na saída) e abra o túnel de novo.

---

## Hubble UI sem fluxos

**Causa:** a tela inicial (*Welcome*) pede a escolha do namespace, e o mapa só mostra
comunicação recente.

**Correção:** selecione `agent-trap-lab` no seletor de namespaces e gere tráfego com
`make experiment`. O tráfego de fundo é `grafana → world` (porta 443), mais as sondas
do Kubernetes e as coletas do Prometheus.

---

## `make observe` só captura `kube-probe` e `Prometheus`

**Causa:** a captura ocorreu sem experimento em curso. O `observe` registra apenas o que
passa enquanto está executando.

**Correção:** em outro terminal da VM, rode `make experiment` **durante** a captura. O
`Error 130` ao final é apenas o Ctrl-C esperado.

---

## Grafana sem dados novos

**Causa:** as taxas precisam de dois *scrapes* (cerca de 30 s), e as séries de exposições
e retornos são cumulativas.

**Correção:** aguarde 30 s e recarregue. Se persistir, `make verify` valida alvos,
painéis e as 17 consultas por API (resultado esperado: `PASS`, 3 alvos ativos,
16 painéis). O painel *Hubble: descartes de rede* pode mostrar picos pequenos de
`UNSUPPORTED_L3_PROTOCOL`: são descartes de fundo e não indicam falha do experimento.

---

## Fração de retorno abaixo de 100 %

**Causa:** visitas manuais pelo navegador (por exemplo, abrir `/experiment/link`) geram
exposições do perfil `unknown` sem retorno de callback.

**Correção:** para coletas oficiais, use somente `make experiment` ou registre as
visitas manuais à parte. Os dois clientes são scripts: 100 % de retorno nas variantes
com callback valida a instrumentação e não mede comportamento de IA.

---

## Previstos, não observados

Situações comuns que **não ocorreram** na validação; os comandos são os usuais do
Ubuntu/OpenSSH e não foram testados aqui.

**`REMOTE HOST IDENTIFICATION HAS CHANGED` ao recriar a VM.** A nova VM usa o mesmo
`127.0.0.1:2222`, mas outra chave de servidor. Remova a entrada antiga no host:

```bash
ssh-keygen -R '[127.0.0.1]:2222'
```

**Disco raiz menor que o disco da VM.** O caminho validado é estender o volume lógico
na instalação (veja [install-vm.md](../install-vm.md#3-instalar-o-ubuntu-server)). Depois da
instalação, o procedimento usual do Ubuntu com LVM é:

```bash
df -h /
sudo lvextend -r -l +100%FREE /dev/ubuntu-vg/ubuntu-lv
```

**Estado do cluster depois de reiniciar a VM.** Confira com `make status`; se o cluster
não tiver voltado, `make down` seguido de `make up` recria o ambiente e preserva os
dados em `.state`.
