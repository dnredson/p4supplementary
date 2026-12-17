# Piloto TCP nativo de 17 de dezembro de 2026

O teste funcional com --time 10 e --mean 100 registrou 995 envios e 995 recepções em 30,379 s. Nos quatro ensaios de 64 lotes cada, todos os 64.066 timestamps de envio tiveram uma recepção correspondente. Os contadores das seis interfaces não registraram erros ou descartes. O gerador permaneceu intacto e o receptor usou receiver.diff. Nenhum protocolo customizado foi executado.

| Nominal (msg/s) | Efetiva (msg/s) | Tempo real (s) | Pares | Média ± semiamplitude nominal de 95% (ms) |
|---:|---:|---:|---:|---:|
|100|35,27|182,38|6.433|16,244 ± 0,220|
|200|34,11|375,30|12.803|16,600 ± 0,041|
|300|33,07|582,38|19.258|17,005 ± 0,138|
|400|32,23|793,44|25.572|17,251 ± 0,063|

As taxas nominais não foram atingidas. A série caracteriza execuções sequenciais do gerador original, com uma execução por condição. Não permite atribuir o aumento da latência a um aumento da carga efetiva. A frequência do hospedeiro não foi confirmada. A latência inclui o processamento nos hosts.

O gráfico e a tabela usam fatias por contagem. summary.csv inclui DP amostral e análise temporal. slices.csv inclui as fatias descartadas. Consulte PREPARACAO.md na pasta native-tcp para o método. Os logs, tempos e CSVs individuais estão no pacote de auditoria do compartilhamento, com hashes em raw.sha256. Execute python3 auditar.py na raiz desse pacote para conferir as correspondências, os contadores e os dois cálculos.
