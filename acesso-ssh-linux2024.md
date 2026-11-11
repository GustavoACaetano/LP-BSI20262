# Acesso SSH à VM linux2024

## VM recriada: endereço atualizado em 09/10/2026

A VM `linux2024` foi recriada. O libvirt confirmou que está ligada, com IP `192.168.122.131/24`, MAC `52:54:00:57:35:8a`, interface `vnet3` e hostname DHCP `vm-lab-pesq`. Os testes e a impressão digital abaixo pertencem à VM anterior; o SSH da nova instalação ainda precisa ser verificado.

## Diagnóstico da VM anterior em 09/10/2026

- Hipervisor: libvirt, conexão `qemu:///system`.
- VM `linux2024`: ligada.
- Rede: `default`, interface VirtIO, MAC `52:54:00:a9:61:61`.
- Endereço observado por DHCP: `192.168.122.206/24` (pode mudar).
- O servidor SSH responde na porta padrão 22.
- O teste com o usuário `aluno-labpesq-cilium`, indicado em `install-vm.md`, recusou autenticação por chave: `Permission denied (publickey,password)`.
- O usuário real foi confirmado como `gabriel`. O teste com esse usuário também recusou a chave; a autorização no console está pendente.
- O agente QEMU não está conectado; não foi possível executar comandos dentro da VM por esse mecanismo.

Nenhuma configuração da VM foi alterada até este ponto. A chave apresentada pelo servidor foi registrada apenas em `/tmp/linux2024-known-hosts` para o teste, sem modificar o arquivo habitual de hosts conhecidos.

## Etapa pendente: autorizar a chave do computador hospedeiro

No console da VM, entre com o usuário que será usado no SSH. Execute como esse usuário, sem `sudo`:

```bash
mkdir -p ~/.ssh
chmod 700 ~/.ssh
touch ~/.ssh/authorized_keys
chmod 600 ~/.ssh/authorized_keys
chave='ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIIx+mt5YvynFRltk+h3NFBatFZEnClaA7CHTZPllhlcN'
grep -qF "$chave" ~/.ssh/authorized_keys || printf '%s\n' "$chave" >> ~/.ssh/authorized_keys
```

Essa operação preserva as chaves existentes e adiciona somente a chave pública do hospedeiro. A chave privada permanece no hospedeiro.

## Verificação e acesso

No hospedeiro, use o login confirmado `gabriel`:

```bash
virsh -c qemu:///system domifaddr linux2024
ssh gabriel@192.168.122.131
```

Antes de aceitar a chave do servidor na primeira conexão, confira sua impressão digital no console da VM:

```bash
sudo ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub
```

Impressão digital da VM anterior, inválida como referência para a VM recriada:

```text
SHA256:Y0BY6BT+6TZLfJL7uc1V9KbJMTO6g3m8K7ChpxVhwpI
```

A autenticação completa e a configuração de inicialização do serviço ainda precisam ser verificadas dentro da VM. A rede NAT permite acesso a partir do hospedeiro; acesso de outros computadores depende de configuração adicional de rede.
