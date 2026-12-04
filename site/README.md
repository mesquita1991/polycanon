# Polycanon v0.10 — portal experimental

## v0.10

O portal apresenta comparação pareada de nomina sacra na amostra fixa de 240 loci, inventário de formas e contexto, estados de ligação de fac-símile e ficha para revisão independente. A forma diplomática permanece separada da expansão e da normalização. Nenhuma revisão independente está confirmada até que um segundo leitor humano conclua e assine uma ficha distinta. O workflow valida a identidade do manifesto e os pares fólio/canvas do Bezae, além de mapear marcadores de página TEI do Vaticano para canvases do manifesto.

Site estático de cinco páginas. Build: `python3 site/build.py` (Python 3, Git, sem dependências externas). Para rechecagem dos blobs licenciados em diretório temporário: `python3 site/build.py --audit`. Não publicar corpus ou imagens. O snapshot separa verificações históricas, rechecagem atual, persistência e revisão humana. O workflow executa a cada push em main, manualmente e diariamente às 10:17 UTC (07:17 BRT), sujeito à disponibilidade do GitHub Actions. Falha de rede aparece como status error; divergência de bytes como mismatch; não se promove evidência automaticamente. Alterações de encerramento exigem nova estrutura e validação de evidência. Não há certificado científico nem avaliação paleográfica automatizada.

Portal: https://mesquita1991.github.io/polycanon/

## v0.8 — incremental
`python3 site/incremental.py` checks pinned source revisions, archives the public-domain Stephens edition, and emits public metadata only. To retain CC BY-NC-SA manuscript transcriptions for permitted noncommercial use, execute locally with `python3 site/incremental.py --vault /absolute/private/path --noncommercial` (outside repository; user responsible for license compliance). No CI storage of restricted bytes. The sample extends the same deterministic draw from 60 to 240 only if the legacy prefix matches exactly. Automated normalized word comparison is not diplomatic or semantic adjudication. Complex markup is excluded, not interpreted as omission. History is append-only per run/attempt in Git; no raw source text in receipts. 

## v0.9 — adaptadores e adjudicação
Perfil adicional de primeira mão (não substitui as contagens v0.8): seleciona orig/firsthand, conserva indicadores de correções, reconhece quebras de palavra e expansões explícitas, exclui ambiguidades. Não utiliza norm editorial. GA 01 usa identificadores V-B36K…-36-JOHN. NTVMR GA 03 é consultado por loci e manifesto IIIF, sem espelhar imagens ou transcrições. Qumran: ETCBC/Abegg em revisão fixada, features verificadas e localização pelo Text-Fabric; sinais reconstruídos/incertos são discriminados. Sem conclusão semântica automática, nem substituição de revisão independente. Dados licenciados permanecem transitórios; somente metadados, contagens e âncoras são públicos. A versão do Text-Fabric efetivamente usada é registrada.

### v0.9.1 — correções verificadas no primeiro processamento
O código Isa do Text-Fabric é Is. O tratamento de quebras internas agora descarta apenas espaços de formatação adjacentes a marcadores explícitos. Mantém exclusão de abreviaturas e lacunas não resolvidas. A comparação v2 é identificada separadamente da v1. Registro inicial de João 1:18 em protocol/adjudication_v091.json, não independente; o copyright vazio do INTF não resolve a licença. Text-Fabric fixado em 13.1.2.
