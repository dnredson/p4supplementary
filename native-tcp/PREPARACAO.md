# Reprodução do piloto TCP nativo

Base em dnredson/p4supplementary, branch reproduction/native-tcp, commit 6af541c.
O script deriva de tutorials/Tutorial2/tutorial2Config.sh do P4Docker d11e9d93981e2b33d55cb5de421804b1b0e665b4.
Use a VM de laboratório isolada. O Docker precisa permitir containers privilegiados e acesso ao namespace de PIDs da VM para o auxiliar ntcp-net. Ele cria os pares veth em sua própria rede, transfere as pontas aos quatro novos containers e para ao sair. O script mantém os containers e o diretório de compilação para auditoria e recusa colisões. Use ambiente novo para repetir.

## Entradas

Em uma cópia de trabalho nova de native-tcp, coloque standard.p4, generator.py e receiver.py de dnredson/P4FlowForge em original/. Confira os identificadores de blob em blobs.txt com git hash-object. Os originais não precisam ser instalados nos hosts. Use a imagem local dnredson/p4flowforge com ID sha256:9f3f0f2902d10f6bc8e9848537899c453e7632c909995d440c85e5ec0c65ee44, dnredson/p4d, volume shared e compiler ativo com p4c-bm2-ss 1.2.4.6. A API usada é 1.43.

    patch -o receiver_tcp.py original/receiver.py < receiver.diff
    bash conferir.sh
    bash -x script.sh >setup.log 2>setup.trace

Confira duas entradas por switch, rotas, vizinhos permanentes, mesmo namespace de tempo e três respostas ICMP com TTL 62. Confira também a carga concorrente antes das medições.

    bash medir.sh functional

Revise functional/ antes de prosseguir. Verifique correspondência dos timestamps de envio e recepção, stderr, contadores antes e depois e ausência de descartes. O script exige o socket de captura na interface do destino e aguarda três segundos para drenagem. O receptor em /tmp registra timestamps e converte segundos em milissegundos sem arredondar. A comparação com o gerador da imagem ignora CRLF e não grava alterações no arquivo.

    bash medir.sh pilot >pilot.log 2>&1

## Leitura dos resultados

O gerador Scapy original envia segmentos TCP com timestamp no payload. A latência inclui o processamento entre a criação do timestamp e a execução do callback no receptor. A taxa efetiva divide o número de registros Sending pelo tempo de parede do comando docker exec, incluindo inicialização. A duração nominal de 64 segundos define o número de lotes. Se o envio demora mais, o gerador conclui os lotes restantes. Não se impõe semente.

processar.py valida os pares e ordena por recepção. A análise principal distribui as observações em 32 fatias, dando uma observação extra às primeiras N mod 32. A secundária usa 32 janelas iguais entre primeira e última recepção, incluindo o último extremo. Uma janela central vazia impede o resumo temporal. Em ambos os casos excluem-se as fatias 1 e 32. O resumo usa média simples das 30 médias, DP amostral e semiamplitude nominal de 95% igual a 1,96 DP / √30. A independência das fatias não foi demonstrada.

Para reprocessar, copie os logs e time.txt de cada condição para pastas homônimas novas e execute python3 processar.py functional e python3 processar.py pilot. O processamento recusa sobrescrever arquivos.
