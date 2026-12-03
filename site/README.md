# Polycanon v0.7 — portal experimental

Site estático de cinco páginas. Build: `python3 site/build.py` (Python 3, Git, sem dependências externas). Para rechecagem dos blobs licenciados em diretório temporário: `python3 site/build.py --audit`. Não publicar corpus ou imagens. O snapshot separa verificações históricas, rechecagem atual, persistência e revisão humana. O workflow executa a cada push em main, manualmente e diariamente às 10:17 UTC (07:17 BRT), sujeito à disponibilidade do GitHub Actions. Falha de rede aparece como status error; divergência de bytes como mismatch; não se promove evidência automaticamente. Alterações de encerramento exigem nova estrutura e validação de evidência. Não há certificado científico nem avaliação paleográfica automatizada.

Portal: https://mesquita1991.github.io/polycanon/
