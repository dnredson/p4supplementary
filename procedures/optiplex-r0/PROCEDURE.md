**Procedimentos de reprodução no OptiPlex — TCP nativo e Custom histórico corrigido**

Este procedimento parte do checkpoint `05d908a1efc67b030093333adeb14be89ea72859`. Ele preserva os fontes históricos e identifica separadamente a reconstrução Custom necessária para exercitar o parser P4. Não constitui demonstração de equivalência ao artigo. Dados brutos, resultados novos e informações de acesso não fazem parte desta publicação.

A máquina controladora executa SSH, SCP e análise. Todos os geradores, receptores, switches, compilação e medições executam na VM, em armazenamento local do hóspede. Não executar Codex no hóspede. Não atualizar kernel, Python, Docker, Scapy, compilador, imagens ou recursos da VM. Não ajustar chegadas para alcançar a taxa nominal. Nunca usar socket persistente de transmissão neste procedimento.

Fixar e registrar as imagens históricas: P4FlowForge `sha256:9f3f0f2902d10f6bc8e9848537899c453e7632c909995d440c85e5ec0c65ee44`; P4Docker `sha256:77e99e004c7d3c92ef5a4f398445be385323ed4df292b1308eafe28cf61c26ad`; compilador `sha256:f5ad2b88b4032ff7f3bfc790455ac661ed432dbb54a8706b2051f217e5953ad6`, p4c-bm2-ss 1.2.4.6, volume `shared` em `/codes`, Docker API 1.43. Conferir o manifesto do pacote previamente instalado e recuperar os bytes do JSON e dos fontes da imagem, sem alterar o seu conteúdo.

**Conferência do Custom e adaptações**

O JSON histórico tem `field1: IntField=123`, `field2: StrField` vazio e `timestamp: IntField=0`. Seu SHA-256 é `fee03350d67e6feea157a60a6cb7e1d3e0e4324deeb18963d392dfa6895a7580`. O gerador original produz IP/Custom, enquanto o parser P4 escolhe Custom por EtherType 0x1234. O campo variável conflita com os 64 bits de field2 no P4. Timestamp inteiro em segundos e dupla subtração no receptor impedem interpretar a saída original como atraso preciso em milissegundos. Não substituir isso por resultados inventados ou tratar a versão corrigida como reprodução byte a byte.

O diretório `custom-adapter` fornece uma cópia explícita. `prepare.py` verifica os hashes dos fontes originais e escreve somente em `build/` da cópia. As diferenças completas são geradas em `build/*.diff`. A definição do cabeçalho fica em 32+64+32 bits; field2 usa 8 bytes fixos e preenchimento zero. O timestamp passa a microssegundos de época módulo 2^32, reconstruído perto do instante de recepção, válido se o atraso for menor que metade do período de wrap. O encapsulamento Custom usa EtherType 0x1234 com `sendp` por pacote, indispensável ao parser. Isso difere do caminho L3 do TCP nativo.

O P4 adaptado restaura a tabela Custom, inclui o cabeçalho no deparser e usa emissões incondicionais aceitas pelo compilador histórico. Falhas de consulta são descartadas. A compilação deve ocorrer no compilador original em um novo diretório do volume compartilhado, sem sobrescrever artefatos anteriores. Guardar também as tentativas de compilação das variantes históricas, seus códigos de saída e mensagens.

A função Poisson é mantida textualmente/por AST. O Custom conserva seu laço original com prazo por lote. O único tratamento da espera negativa é `sleep(max(0, restante))`, evitando a exceção quando o envio excede o intervalo; não compensa atrasos, não reutiliza sockets e não impõe a taxa alvo. Há semente explícita `42 + taxa` no adaptador; o TCP nativo conserva seu RNG original sem introduzir semente. Registrar essa diferença.

O receptor mantém seus callbacks históricos com correção explícita do cálculo e unidades. A observação de campos é realizada depois do callback em `custom_observer.py`, sem acrescentar trabalho antes do timestamp de recepção. O TXT preserva inclusive o rótulo legado `seconds` impresso pelo receptor adaptado após receber um valor já em ms; o CSV calcula `(rx_ns - tx_ns)/1e6` e é a fonte de unidade válida. Duas linhas de atraso no TXT não significam dois pacotes: duplicatas são verificadas por identidade de timestamp.

Registrar as opções de logging de cada switch e protocolo. O caminho TCP nativo usa `--log-console`; o setup Custom preservado não usa essa opção. A diferença de logging, assim como os caminhos L3 e L2, é um fator de confusão para atribuir diferenças ao protocolo. Não normalizar esse fator silenciosamente durante uma reprodução; qualquer investigação comparativa adicional precisa ser identificada separadamente.

Se a VM reiniciar depois das coletas, recuperar os arquivos e inspecionar os containers parados por leitura/`docker cp`. Não iniciar containers apenas para exportar resultados: veth e namespaces podem precisar de reconstrução. Registrar o novo boot e conferir novamente fontes, P4 e manifestos, preservando os brutos anteriores.

**Ordem e execução dos pilotos**

Antes de qualquer piloto, inventariar processos, verificar ausência de Codex e de outros geradores, conferir pipeline, imagens, fontes e contadores. Para TCP, usar o `native-tcp/script.sh` e `native-tcp/medir.sh` históricos do pacote validado, com dois hosts e dois switches. Não modificar o generator.py dentro da imagem. O receptor TCP usa somente a correção de timestamp/unidade já registrada no checkpoint. Validar três ICMP com TTL 62 e executar um funcional separado.

Congelar a ordem TCP 100, 200, 300, 400, depois Custom 100, 200, 300, 400; 64 segundos **nominais** por condição. O TCP conclui todos os lotes e pode levar muito mais. Não encerrar um piloto TCP prematuramente nem chamar sua duração de 64 segundos reais. Uma taxa inferior à nominal é resultado e limitação, não motivo para otimizar ou selecionar outra tentativa. Prosseguir pelos níveis autorizados quando apenas a carga nominal falhar; interromper em falha de encaminhamento, integridade ou execução, preservando a tentativa.

Usar `tcp-pilot.sh` com `P4D_ROOT` apontando para o pacote verificado e `P4D_STAGE` para diretório novo. O pacote precisa conter `rodar_tcp.sh`, o manifesto e os fontes do checkpoint. O controlador registra a conclusão em `audit/tcp-controller.exit`. Não apagar containers, volumes, logs ou resultados anteriores. Antes de preparar Custom, arquivar logs dos switches e parar somente os quatro containers nativos revisados. Não reiniciá-los com docker start: uma retomada precisa reconstruir e auditar a conectividade em uma cópia isolada.

Copiar `custom-adapter` para o diretório de estágio, preservar os originais, executar prepare.py e setup.sh --accept-adapter na cópia. O setup exige privilégio para veth/nsenter; não alterar permissões de docker.sock ou sudo. Validar a sonda positiva/negativa antes de medir: chave Custom 123 encaminhada, 124 descartada; campos TEST1234 e timestamp intactos; TCP ao destino válido com TTL 62 e destino inválido descartado. O transmissor da sonda é `probe_per_packet.py`, que usa um sendp por pacote. Não usar o probe_tx legado de endpoint.py ou o probe padrão de campaign.py, que possuem caminhos de transmissão persistente fora deste procedimento.

`custom-controller.py` aguarda o término do TCP, preserva e para sua topologia, prepara a topologia Custom, executa a sonda por pacote e quatro pilotos. `P4D_STAGE` é obrigatório. Executá-lo via SSH na VM, com privilégio somente para as operações necessárias. Copiar `custom_observer.py` e `probe_per_packet.py` para a raiz da cópia do adaptador, montada em /experiment. O envio dos pilotos usa explicitamente `--socket-mode per-packet`. Os originais na imagem não são sobrescritos.

Exemplo de preparação na VM, depois da revisão da topologia TCP já ativa. Definir PROCEDURE_DIR e P4D_ROOT para os caminhos reais do material publicado e do pacote verificado. Não colocar credenciais nesses arquivos.

```bash
export DOCKER_API_VERSION=1.43
export P4D_STAGE=$(mktemp -d "$P4D_ROOT/runs/optiplex-stage-XXXXXXXX")
mkdir "$P4D_STAGE/audit" "$P4D_STAGE/pilot-tcp"
cp "$PROCEDURE_DIR/pilot-plan.json" "$P4D_STAGE/plan.json"
cp -a "$PROCEDURE_DIR/custom-adapter" "$P4D_STAGE/custom-adapter"
cp "$PROCEDURE_DIR/custom_observer.py" "$PROCEDURE_DIR/probe_per_packet.py" "$P4D_STAGE/custom-adapter/"
(cd "$P4D_STAGE/custom-adapter" && python3 prepare.py)
bash "$PROCEDURE_DIR/tcp-pilot.sh"
sudo env DOCKER_API_VERSION=1.43 P4D_STAGE="$P4D_STAGE" python3 "$PROCEDURE_DIR/custom-controller.py"
```

O arquivo pilot-plan.json congela o plano local antes da execução. O controlador Custom copia P4D_STAGE/plan.json para suas evidências; a cópia contém duração nominal 64, ordem TCP/Custom crescente, semente Custom 42+taxa e bloqueio da campanha definitiva. Não confundir esse plano de piloto com definitive-plan.json.

Preservar stdout e stderr de ambos os hosts, TXT original do receptor, timestamps individuais, CSVs, contadores antes/depois, tabelas, hashes, fontes, duração real do docker exec e duração interna do gerador quando disponível. No Custom, verificar field1, os oito bytes de field2 e o timestamp de cada pacote recebido, além da sonda. Contabilizar enviados, recebidos, ausências, duplicatas e desconhecidos por identidade, não por número de linhas do TXT. Confrontar o total recebido pela interface com o total registrado pelo receptor: ausência no log não prova descarte no caminho de encaminhamento. Preservar as limitações quando o receptor histórico não coleta estatísticas do socket AF_PACKET.

**Análise e gráficos do piloto no controlador**

`analyze_pilot.py EVIDENCE_ROOT --out NOVO_DIRETORIO` usa somente os dados medidos. NumPy, SciPy e Matplotlib devem estar previamente disponíveis no ambiente de análise; não instalar ou atualizar dependências na VM para analisar. A árvore esperada contém `pilot-tcp/native-tcp-*/{100,200,300,400}` e `custom-adapter/results/authorized-pilot/custom_*`, criada pelos controladores. Os logs originais não são sobrescritos.

A tabela individual usa todos os pacotes: média, DP amostral, mediana, P95, P99, P99.9 e máximo. A taxa efetiva usa o total enviado dividido pela duração real do docker exec, não a duração nominal. Para os gráficos temporais do piloto, dividir o intervalo real do driver em 32 janelas iguais e descartar as duas extremas, registrando explicitamente a largura variável. Essa análise é separada das fatias históricas por contagem e das 30 janelas de 2 segundos nominais do adaptador. Não misturar métodos.

Calcular média simples das 30 médias, DP entre fatias e IC95/IC99 t de Student com 29 graus de liberdade; calcular autocorrelação com lags 1 a 10. Esses ICs são nominais sob independência e não corrigem dependência temporal. As fatias não são 30 execuções independentes. Quantis usam interpolação linear no índice (n-1)p; a resolução de P99.9 depende da quantidade observada. Os gráficos incluem média com IC95 e IC99, ECDF e CCDF empíricas; a CCDF logarítmica omite os pontos de probabilidade zero, sem inventar observações na cauda.

**Preparação da campanha definitiva — execução bloqueada até revisão**

`definitive-plan.json` define oito condições, cada uma com 1.920 segundos reais, 32 janelas de 60 segundos e análise das fatias 2 a 31. O parâmetro time do gerador nativo conta lotes; por isso não estabelece o prazo real. `collect_real_window.py` usa uma janela externa baseada em relógio monotônico, registra o mapeamento para o relógio dos timestamps e a deriva, solicita término explícito do processo no fim e preserva os lotes parciais. A captura continua por drenagem; dados externos à janela permanecem nos brutos e são classificados separadamente.

A observação de saída em `source_observer.py` registra pacotes realmente transmitidos para distinguir a última linha Sending de um pacote que poderia ser interrompido antes de sair. Essa captura não envia pacotes nem reutiliza socket de transmissão, mas acrescenta observação e potencial overhead, que precisa ser revisado antes da campanha. Perdas usam o conjunto de pacotes emitidos na janela e a correspondência inclusive na drenagem, evitando classificar atraso de fronteira como perda. Estatísticas de atraso e fatias usam o timestamp de recepção dentro da janela de 32 minutos e excluem os primeiros/últimos 60 segundos.

O coletor exige uma topologia ativa previamente revisada, a outra topologia parada, diretório novo, o hash exato do plano e `--authorize-definitive`. Nenhuma configuração de topologia é alterada automaticamente para alcançar a taxa nominal. TCP exige `--tcp-receiver` para o receptor corrigido revisado; Custom exige `--adapter`. O roteiro é preparação, ainda não validação de uma coleta definitiva. Não executar os comandos de autorização durante os pilotos.

Depois de uma coleta real autorizada, `analyze_real_window.py RUN --out RUN/analysis` calcula as métricas; `plot_real_campaign.py CAMPAIGN_ROOT --out NOVO_DIRETORIO` exige todas as oito condições medidas. Não preencher condições ausentes, simular amostras nem substituir falta de dados por projeções. Distinguir resultado experimental de qualquer diagnóstico de sockets ou sonda de validação.

Guardar um manifesto SHA-256 de todos os brutos, compactar em arquivo novo e transferir via SCP ao controlador. Conferir o hash do arquivo transferido e de cada entrada do manifesto. Publicar apenas procedimentos e fontes autorizados; manter os novos resultados e arquivos de acesso fora deste repositório público até autorização específica.
