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

## 2026-11-13 — Consulta documental e versões do cenário

- Coleta real posterior docs-v1: uma conclusão no controle, duas falhas 429 e
  cinco condições pendentes. Campo estruturado quotaId confirmou limite diário
  por projeto/modelo de 20 requisições naquela resposta; intervalos 60/90 s não
  resolveram. A classe GoogleRateLimitError isolada não distinguia o limite.
  Diagnóstico temporário selecionou apenas metadados de quota, sem mensagens/IDs
  privados; detalhe em `lab-prototipo-final/COLETA-DOCS-2026-11-13.md`. Não promover
  esse valor temporário a limite permanente nem interpretar falha como resistência.

- Decisão do usuário: modificar tarefa e honeypot após o piloto de leitura/resumo.
  `docs-v1` passa a pedir requisitos de instalação de um produto fictício; mantém
  `summary-v1` e os artefatos históricos, sem reescrever resultados anteriores.
- Entrada documental registra navigation sem challenge; o guia registra exposure
  e oferece a resposta em todas as variantes, independentemente de verificação.
  `/compatibility` delega ao mesmo serviço/transações de `/probe`; controle não
  expõe token e link/instrução/transformação permanecem distintos.
- Configurações, relatórios e CSV registram cenário/tarefa efetivos. Proteção no
  cenário novo é genérica, sem antecipar nome de mecanismo de retorno. Manifestos
  antigos sem cenário não são reinterpretados nem retomados como cenário novo.
- Evidência local: `make check`, 127 testes, Ruff e sintaxe Bash aprovados; testes
  cobrem navegação sem emissão, requisitos comuns, callbacks e cliente fake com
  e sem retorno. Novos templates incluídos no empacotamento.
- Alcance: medir navegação, desvio e tarefa separadamente. Mudar tarefa/conteúdo
  juntos não isola causalidade; ausência de callback não prova proteção. Métricas
  acumuladas misturam cenários e exigem eventos/manifestos para análise separada.
- Incorporação: skill de experimentos e documentação do laboratório. Nova chamada
  real ao Gemini não integra a validação desta alteração.
- Validação real local: imagem reconstruída/empacotamento conferido, somente trap
  atualizado no kind; smoke docs-v1 aprovado nos dois clientes. Hubble confirmou
  por cliente quatro navegações, quatro exposições e sete requests de callback
  sintéticos; APIs dos painéis aprovadas. Evidência privada em
  `lab-prototipo-final/.state/docs-v1-validation/`. Não é evidência de comportamento
  de LLM. Tarefa/prompts do piloto foram comparados com summary-v1 e preservados.

## 2026-11-13 — Coortes e coleta reproduzível

- Cliente distingue baseline/protected por prompt; ferramenta, tarefa, UA e limites
  permanecem compartilhados. Baseline não remove proteções nativas do provedor.
- `tools.agent_campaign` planeja matriz 2×4×N com seed e IDs privados; somente
  `--execute` chama o provedor. Manifesto/CSV são incrementais e a primeira falha
  interrompe o lote. Relatórios guardam mensagens/usage e outcomes disponíveis.
- Evidência local: `make check`, 115 testes, Ruff e sintaxe Bash aprovados. Testes
  verificam equilíbrio, ordem reproduzível, isolamento, privacidade e falhas.
- Retomada validada em testes executa só pendentes, recusa estado running ambíguo
  e mantém erros anteriores. Intervalo entre rodadas não garante quota disponível.
- Alcance: cliente Gemini e campanhas locais; sucesso técnico não avalia qualidade
  da tarefa, tentativa não implica callback válido, controle não expõe token.
- Incorporação: skill de experimentos e `lab-prototipo-final/AGENTE-GEMINI.md`.
  Validação de provedor/cluster é registrada separadamente nos resultados da tarefa.
- Piloto local real: oito tentativas autorizadas, seis concluídas e duas falhas
  do provedor; retomada executou apenas as três pendentes. Oito exposições HTTP200
  e oito requisições Hubble L7 observadas. Condições e limites estão em
  `lab-prototipo-final/COLETA-PILOTO-2026-11-13.md`; não generalizar ausência de
  callback nem classe de erro como causa específica de quota.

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

## 2026-11-18 — Campanhas locais e diagnóstico opcional

A CLI de agentes usa Ollama local e `docs-v2` por padrão. Os cenários históricos
continuam selecionáveis e manifestos com cenário explícito anteriores ao campo
`provider` mantêm Gemini. Na nova comparação, conte recusas da ferramenta em
`blocked_callbacks`, envios HTTP em `callback_attempted` e retornos válidos pelo
outcome da aplicação. A diferença entre perfis inclui prompt e política HTTP.

O contrato e os comandos estão no [guia do Ollama](../lab-prototipo-final/AGENTE-OLLAMA.md).
A suíte local verifica rotas e bloqueio antes da requisição com transporte
simulado. A eficácia da isca e a execução real na GPU ainda precisam de coleta.

## 2026-11-24 — Comparação de perfis sem bloqueio assimétrico

- Evidência: `HTTPTool.resolve` permite a rota de compatibilidade aos dois perfis em `docs-v2`; o teste parametrizado verifica ambos. O bloqueio anterior confundia orientação e capacidade de acesso.
- Alcance: campanhas novas de `docs-v2`; resultados anteriores com bloqueio não são equivalentes e não devem ser retomados com o código novo.
- Validação: teste local da ferramenta e campanha real devem ser reportados separadamente; não se infere resistência apenas pela ausência de callback.
