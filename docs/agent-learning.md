# Aprendizados confirmados do laboratório

Registro consolidado em 28/10/2026. Implementação e instruções atuais prevalecem
sobre registros de instalações anteriores. Nenhum item amplia autorização para
VM, rede pública, storage, Git remoto ou credenciais.

## 2026-10-28 — Reformulação sem compatibilidade

- Decisão: usuário autorizou recomeçar em desenvolvimento, sem schema/banco/API
  anteriores como restrição. Não manter adaptadores ou rascunhos duplicados.
- Incorporação: Flask-SQLAlchemy por contexto, modelos Challenge/Event normalizados,
  ExperimentService e schema novo; removidos repositório standalone e eventos JSON.
- Evidência: testes HTTP/SQL de TTL, concorrência, rollback, snapshot e isolamento.
  Não se afirma compatibilidade com dados anteriores.

## 2026-10-28 — Atomicidade e agregação

- Callback usa BEGIN IMMEDIATE antes de ler; transição e Event têm um único commit
  por requisição. Falha no evento reverte o retorno e responde 503. Isso não garante
  entrega HTTP exatamente uma vez.
- Métricas usam snapshot explícito e agregações SQL, com memória proporcional aos
  grupos, não ao histórico bruto em Python. Encoder/parser oficiais do Prometheus
  substituem formatação manual; ordem textual não é contrato.
- Evidência: pytest cobre escrita concorrente durante scrape, primeiro retorno
  único, rollback e SQL sem materializar eventos; benchmark reproduzível com banco
  temporário. Labels limitados; métodos desconhecidos viram OTHER.

## 2026-10-28 — Containerlab no ciclo principal

- Decisão: clientes containerlab integram up/experiment/status/down; kind mantém o
  Kubernetes. Não oferecer outro caminho sintético Docker como fluxo concorrente.
- Evidência: instalação local das cinco CLIs com checksums; usuário executou up e
  experiment com sudo; repetição real confirmou dois smokes PASS e clientes ativos.
  Hubble observou HTTP L7 e os UAs sintéticos; APIs validaram os 16 painéis.
- Operação: use kubeconfig isolado, espere Cilium/CRDs e verifique propriedade antes
  de adotar/remover recursos. Não dependa de ripgrep para comparar nomes de cluster.
  Falha operacional não justifica contornar permissão ou elevar modelo.

## 2026-10-28 — Processos e acesso local

- Aplicação usa NodePort loopback18080; port-forward direto desviaria do caminho
  observado. Desenvolvimento local também usa loopback; container declara seu bind.
- Encaminhamentos gerenciados precisam sobreviver ao launcher: setsid+nohup, flock e
  identidade PID/starttime/digest. Nunca mate processos alheios para liberar portas.
- Evidência: teste reproduziu término pelo grupo anterior e validou isolamento;
  parada/reabertura e persistência entre execuções foram verificadas em ambiente
  real. Leitura de /proc tolera processo encerrando durante a verificação.

## 2026-10-28 — Fronteiras das evidências

- UA é declaração; callback é reação ao conteúdo, sem comprovar IA ou legitimidade.
  Contagens Hubble e aplicação não são somadas. O smoke containerlab é determinístico,
  inclusive quando usa GPTBot/1.0. Modelo real permanece opcional/execução explícita.
- Testes locais usam pytest, banco temporário, MockTransport e SDK simulado;
  make check inclui Ruff e Bash. Dependências/extras têm fonte única pyproject.toml.
- A instalação local não atualiza a VM. Caminho remoto/IP/serviços antigos devem ser
  conferidos, sem deduzir rename ou exposição. O fluxo atual usa loopback/túneis SSH.
- Sem validação atual de provedor, VM, reboot, storage físico ou detecção científica.
  Detalhes/limites em lab-prototipo-final/VALIDACAO.md. Instruções atualizadas nas
  skills de operações/experimentos e AGENTS.md, com verificador aprovado.
