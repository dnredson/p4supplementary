# Diagnóstico TCP após restauração da frequência

Base 50c0f7955e568be713557eb9c9159583d6bf19cc. Medições de diagnóstico separadas da reprodução. Os 72 arquivos do manifesto do piloto passaram novamente pela verificação SHA-256.

## Ambiente

A VM apresentou nas duas coletas 1 vCPU, Ryzen 9 9950X, 3,8 GiB de RAM, Linux 6.5.0-21-generic, sem quota adicional de CPU nos containers. A VM não expôs scaling_cur_freq. O limite anterior de 1,2 GHz foi informado como pretendido e o pesquisador liberou a etapa após a restauração. Não há leituras físicas das frequências. As coletas de ambiente ocorreram depois do piloto e antes dos novos envios.

Ociosidade nas três amostras de um segundo de vmstat de 92–95% inicialmente e 92–93% após liberação. Permaneceram ativos compiler, os quatro containers de cada grupo p4cr e p4fh, além dos quatro ntcp. Havia processos do desktop, Codex e simple_switch. Esses retratos não medem concorrência durante os envios. Identidades, imagens, início dos containers, tabelas, hashes do P4, JSON, gerador e receptor e implementações do Scapy coincidiram entre as coletas. O JSON corresponde ao hash do piloto.

## Comparação sem instrumentação

As taxas são mensagens por segundo. A média, o DP amostral e a semiamplitude do IC95 nominal estão em ms. Aplicou-se processar.py às 30 médias centrais de 32 fatias por contagem. comparacao.csv também contém o método temporal. fatias.csv inclui as extremidades descartadas. A taxa usa toda a duração do docker exec.

| Configuração | Nominal | s nominais | s reais | Enviadas | Recebidas | Efetiva | Média | DP | ± IC95 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Funcional anterior |100|10|30,379|995|995|32,75|16,562|0,305|0,109|
| Piloto anterior |100|64|182,383|6433|6433|35,27|16,244|0,616|0,220|
| Piloto anterior |400|64|793,444|25572|25572|32,23|17,251|0,175|0,063|
| Restaurada |100|10|24,464|1017|1017|41,57|12,943|0,294|0,105|
| Restaurada |400|10|95,065|3978|3978|41,84|12,994|0,428|0,153|

A 100, para a mesma duração nominal, a taxa subiu 26,9%. A 400, a referência anterior tem 64 lotes. Há uma execução por condição, com sorteios independentes de carga e sem telemetria física. A mudança observada não permite isolar o efeito causal da frequência.

## Sonda separada

Python 3.10.12 e Scapy 2.5.0 nos dois hosts, use_pcap=False. O gerador passa um único pacote sem socket para send. Em scapy.sendrecv, _send cria o socket via interface, chama __gen_send e fecha o socket. Em Linux o construtor herdado de L2Socket cria AF_PACKET/SOCK_RAW, configura opções, associa a interface e drena o descritor. L3PacketSocket.send resolve a rota, executa bind, serializa e chama sendto. O fechamento inclui a retirada do modo promíscuo quando habilitado e o fechamento do descritor. Não houve reutilização entre mensagens. O caminho padrão chama sleep(inter) com inter=0, que pode ceder a CPU. A espera de realtime está desativada. O gerador verifica sleep(0.001) somente para aguardar o fim do lote quando adiantado.

Na cópia instrumentada, 1010 pares a 100 nominais em 10 lotes. Uma inicialização, um envio L3 e um fechamento ativo por mensagem. Médias aritméticas sobre todos os pares, em tempo de parede por perf_counter_ns, incluindo o custo da sonda.

| Parcela | ms/mensagem |
|---|---:|
| Preparação e registro |0,006|
| Construção IP/TCP/payload |0,144|
| send completo |23,713|
| Demais operações externas, incluindo lotes e registro da sonda |0,004|
| Total interno |23,867|

Dentro de send, inicialização 11,661 ms, envio L3 1,310 ms, fechamento 10,619 ms e restante 0,123 ms. Inicialização e fechamento juntos ocupam 93,35% do total interno. Essa é a principal fonte observada de sobrecarga. O custo específico de bind, ajustes de interface, sincronização do kernel ou escalonamento permanece hipótese. Os tempos incluem esperas e não equivalem a tempo de CPU.

No receptor, o Scapy obtém o timestamp do kernel via SO_TIMESTAMPNS ou SIOCGSTAMP e o atribui a packet.time. A sonda registra também time.time() na entrada do callback e no cálculo original. A média do timestamp do payload à captura foi 12,605 ms, da captura à entrada 0,318 ms e da entrada ao cálculo 0,033 ms. O total de 12,956 ms inclui preparação no emissor. A captura é de software. Os intervalos do receptor se sobrepõem ao trabalho do emissor e não devem ser somados ao tempo do ciclo. O fechamento posterior ao sendto ajuda a explicar por que a duração por mensagem excede a latência registrada.

## Repetição e auditoria

Em uma cópia nova com os pré-requisitos de ../PREPARACAO.md e a topologia do piloto ativa, use este diretório como diretório de trabalho. Mova os CSVs publicados para uma pasta de referência na cópia antes de recalcular. A primeira coleta foi complementada com os métodos herdados. O inspecionar.py final já inclui esses métodos.

1. Execute bash ambiente.sh inicial e copie inicial/ntcp-host{1,2}.txt para os respectivos nomes ntcp-host1-full.txt e ntcp-host2-full.txt em inicial.
2. Aguarde a liberação do pesquisador após a restauração. Execute bash testar.sh e python3 metricas.py CAMINHO_DO_PACOTE_DO_PILOTO. O teste usa as funções originais de ../medir.sh, sem substituir o receptor.
3. Se persistir a limitação, use python3 instrumentar.py, bash sonda.sh e python3 decompor.py. A sonda exige nomes livres em /tmp e altera somente o processo das cópias. Não há socket persistente.
4. No pacote de diagnóstico, sha256sum -c raw.sha256 verifica as entradas. tcp contém os dois testes, sonda contém os dados instrumentados, inicial e restaurado guardam inventários, processos e fontes. Para recalcular em outra cópia, mantenha os logs, time.txt e ntcp-* e deixe livres os nomes de saída dos CSVs. O manifesto integral fica no compartilhamento.
