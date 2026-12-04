# Polycanon — plataforma experimental v0.10

## Versão cumulativa v0.10 (em validação)

A v0.10 mantém a forma codificada dos *nomina sacra* e adiciona expansões lexicais controladas em camada separada. A comparação é pareada nos mesmos 240 loci da v0.9.1; abreviaturas sem marca explícita, lema e correspondência concordantes ficam excluídas. O mapa de imagens distingue âncora de transcrição, canvas vinculado, bytes de imagem recuperados e conferência visual. O protocolo de revisão está publicado, mas ainda não há segundo leitor humano registrado.

Consulte [o recibo mais recente](results/incremental_latest.json), o [mapa de fac-símiles](protocol/facsimile_mappings_v010.json) e a [ficha de revisão independente](protocol/review_v010.json). A v0.10 só será considerada publicada após CI e GitHub Pages confirmados.

Infraestrutura de crítica textual, proveniência documental e auditoria reproduzível das Escrituras. **Não certificada.**

> A integridade histórica das Escrituras exige preservar sua diversidade textual, não suprimi-la em favor de uma uniformidade retrospectiva.

## Estado em 2 de dezembro de 2026

- 8 dossiês prioritários; 0 fechados.
- 1 testemunho material recuperado integralmente em transcrição institucional (Codex Bezae, GA 05), em memória; 2 arquivos XML, 5.535.378 bytes, SHA-1 Git confirmado e SHA-256 calculado.
- 7 canvases IIIF individualizados; 0 fac-símiles visualmente conferidos; 0 revisões independentes.
- 60 identificadores de João sorteados sem reposição; 48 blocos únicos sem revisão de camada, 3 suplementos, 9 sem marcador exato. Não são taxas de concordância.
- Inventário remoto de 93 livros de três edições; aquisição persistente ainda pendente.

## Evidências e reprodução

- [Resultados e limites](results/bezae_findings_v061.md)
- [Manifesto de aquisição e hashes](results/bezae_acquisition_v061.json)
- [Amostra de João](results/john_probability_sample_v061.csv) e [metadados](results/john_sample_metadata_v061.json)
- [Canvases](results/bezae_canvases_v061.json)
- [Inventário de fontes](protocol/inventory.json)
- [Critérios de validação](protocol/validation.md)

Para recuperar os dois XML do Bezae em um ambiente com Git, Python 3 e rede: `python3 acquire_bezae_v061.py`. O script verifica ambos os hashes e preserva a licença. Execute apenas em contexto compatível com a licença; arquivos recuperados ficam locais, excluídos do Git. Não houve execução remota confirmada.

## Licenças e escopo

Os XML do Bezae (IGNTP / Cambridge University Digital Library) são CC BY-NC-SA 3.0. Este repositório não redistribui os XML nem as imagens institucionais. Direitos das fontes permanecem com seus titulares. Não foi atribuída licença geral ao código sem autorização expressa do proprietário.

Esta publicação inicial é um recorte documental do pacote local v0.6.1, não um espelho integral do ZIP legado. Não constitui uma edição bíblica certificada nem uma revisão independente.

## Plataforma científica

[Portal GitHub Pages](https://mesquita1991.github.io/polycanon/) · [Automação e reprodução](site/README.md) · [Execuções](https://github.com/mesquita1991/polycanon/actions). A v0.7 preserva os resultados científicos da v0.6.1 e acrescenta interface, auditoria automática e snapshot verificável; não encerra dossiês.
