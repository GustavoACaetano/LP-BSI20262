# Cilium Lab — Criação da máquina virtual

Este guia cria a VM Ubuntu Server que executa o laboratório final
([lab-prototipo-final](lab-prototipo-final/README.md)). O caminho **validado** usa
**VirtualBox** em um host Linux (Pop!_OS 24.04); o procedimento original com
**virt-manager (KVM)** foi preservado na [última seção](#alternativa-virt-manager-kvm).

Depois da instalação, continue em [setup-vm.md](setup-vm.md). Em caso de erro, consulte
[lab-prototipo-final/SOLUCAO-DE-PROBLEMAS.md](lab-prototipo-final/SOLUCAO-DE-PROBLEMAS.md).

> **Última validação:** 10/12/2026 — host Pop!_OS 24.04, VirtualBox 7.2.22,
> Ubuntu Server 26.04.1, catálogo do laboratório `2026-10-14`.

## Requisitos

| Item | Valor |
| --- | --- |
| Host | Linux x86_64 com virtualização (AMD-V/VT-x) habilitada na BIOS/UEFI |
| RAM da VM | 8192 MiB (8 GB); o host precisa ter essa memória livre |
| CPUs da VM | 4 |
| Disco da VM | 40 GB ou mais (validado com cerca de 48 GB) |
| ISO | Ubuntu Server 24.04 LTS (documentada no repositório) ou 26.04 LTS (validada) |

ISO: <https://ubuntu.com/download/server>. O arquivo é semelhante a
`ubuntu-24.04.x-live-server-amd64.iso`.

---

## 1. Instalar o VirtualBox no host

Baixe o pacote `.deb` em <https://www.virtualbox.org/wiki/Linux_Downloads> **da base
Ubuntu do seu sistema**. O Pop!_OS 24.04 é baseado no Ubuntu 24.04 (`noble`): use o
pacote `noble`. O pacote de uma versão mais nova do Ubuntu (por exemplo, `resolute`)
falha por dependências não atendidas; se ele estiver na mesma pasta, remova-o antes.

```bash
sudo apt install ./virtualbox-7.2_*noble*.deb
```

Verifique a instalação e os módulos do kernel:

```bash
VBoxManage --version
lsmod | grep vbox          # esperado: vboxdrv, vboxnetflt, vboxnetadp
mokutil --sb-state         # na validação: SecureBoot disabled
```

Se o Secure Boot estiver ativo, os módulos do VirtualBox precisam ser assinados
(MOK); esse caso não foi testado.

---

## 2. Criar a máquina virtual (VirtualBox)

1. **Machine → New**.
2. Preencha:

   | Campo | Valor |
   | --- | --- |
   | Name | `cilium-lab` |
   | ISO Image | o arquivo `ubuntu-…-live-server-amd64.iso` |
   | Type / Version | Linux / Ubuntu (64-bit) |
   | **Proceed with Unattended Installation** | **desmarcado** |

   Desmarcar a instalação desatendida permite escolher usuário e senha no instalador
   do Ubuntu, como descrito abaixo.

3. Em **Hardware**: Base Memory `8192 MB` e `4` CPUs.
4. Em **Hard Disk**: crie um disco virtual novo de `48 GB` (mínimo recomendado: 40 GB).
5. Clique em **Finish**, mas **não inicie** a VM ainda.
6. Abra **Settings → Network → Adapter 1**: *Attached to* **NAT**.
7. Em **Advanced → Port Forwarding**, adicione uma regra:

   | Name | Protocol | Host IP | Host Port | Guest IP | Guest Port |
   | --- | --- | --- | --- | --- | --- |
   | `ssh` | TCP | `127.0.0.1` | `2222` | *(vazio)* | `22` |

   O host passa a acessar o SSH da VM em `127.0.0.1:2222`.

8. Se **Settings → System → Processor** mostrar 4 CPUs, nada mais é necessário.
   A opção *Enable PAE/NX* pode não aparecer na interface; ela não foi necessária.

---

## 3. Instalar o Ubuntu Server

Inicie a VM e, no menu de boot, escolha *Try or Install Ubuntu Server*.

| Tela | Escolha |
| --- | --- |
| Language | English |
| Keyboard | Portuguese (Brazil) |
| Installation type | Ubuntu Server |
| Network | automática (DHCP) |
| Mirror | padrão |
| Storage | *Use an entire disk*, **mantendo LVM** (ver abaixo) |
| Profile | ver tabela abaixo |
| SSH | marque **Install OpenSSH server** |
| Featured Server Snaps | **não marque nenhuma opção** |

**Armazenamento.** Na tela de resumo (*Storage configuration*), edite o volume lógico
raiz (`ubuntu-lv`, montado em `/`) e use **todo o espaço disponível**. Por padrão o
instalador cria um volume menor que o disco, e o laboratório precisa de espaço para
imagens Docker e para o kind. Confirme a ação destrutiva (*Confirm destructive
action*) apenas depois de revisar o resumo.

**Perfil:**

| Campo | Valor |
| --- | --- |
| Your name | à sua escolha |
| Server name | `cilium-lab` |
| Username | `<usuario>` (use o mesmo nome nos comandos seguintes) |
| Password | `<senha-da-vm>` |

**Anote usuário e senha em local seguro** (nunca no repositório). Se esquecer a senha,
veja a [recuperação pelo GRUB](lab-prototipo-final/SOLUCAO-DE-PROBLEMAS.md#esqueci-o-usuário-ou-a-senha-da-vm).

Ao final, escolha *Reboot Now*; quando o instalador pedir, remova a mídia de
instalação e pressione Enter.

---

## 4. Primeiro acesso por SSH

Com a VM ligada, abra um terminal **no host** (não dentro da janela da VM):

```bash
ssh -p 2222 <usuario>@127.0.0.1
```

Na primeira conexão, confirme a impressão digital da chave (`yes`). Dentro da janela da
VM esse mesmo comando falha com `Connection refused`: cada máquina tem o seu próprio
`127.0.0.1` e a regra de redirecionamento existe apenas no host.

Continue em [setup-vm.md](setup-vm.md).

---

## Alternativa: virt-manager (KVM)

Procedimento original do repositório, **não revalidado** nesta revisão. Os passos de
instalação do Ubuntu (seção 3) são os mesmos; use `<usuario>` no lugar de um nome fixo.

1. **File → New Virtual Machine → Local install media (ISO image or CDROM)** e
   selecione a ISO. Se o sistema não for detectado, escolha manualmente
   *Ubuntu 24.04 LTS*.
2. Memória `8192 MiB` e `4` CPUs; disco de `40 GB`.
3. Nome da VM `cilium-lab`; rede `Virtual network 'default': NAT`; marque
   *Customize configuration before install* e clique em **Finish**.
4. Confira o hardware: Disk 1 com *Bus: VirtIO*; rede com *Device model: virtio*;
   *Display: SPICE* e *Video: Virtio*. Clique em **Begin Installation**.
5. O endereço da VM é dado por DHCP e pode mudar:

   ```bash
   virsh -c qemu:///system domifaddr cilium-lab
   ssh <usuario>@<endereco-da-vm>
   ```

   Nesse caso, o acesso SSH é `<usuario>@<endereco-da-vm>` (porta 22), e não
   `-p 2222 … 127.0.0.1`; adapte o túnel de [VM-192.168.122.131.md](lab-prototipo-final/VM-192.168.122.131.md).
