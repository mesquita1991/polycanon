# Polycanon v0.7 — portal experimental

Site estático de cinco páginas. Build: `python3 site/build.py` (Python 3, Git, sem dependências externas). Para rechecagem dos blobs licenciados em diretório temporário: `python3 site/build.py --audit`. Não publicar corpus ou imagens. O snapshot separa verificações históricas, rechecagem atual, persistência e revisão humana. O workflow executa a cada push em main, manualmente e diariamente às 10:17 UTC (07:17 BRT), sujeito à disponibilidade do GitHub Actions. Falha de rede aparece como status error; divergência de bytes como mismatch; não se promove evidência automaticamente. Alterações de encerramento exigem nova estrutura e validação de evidência. Não há certificado científico nem avaliação paleográfica automatizada.

Portal: https://mesquita1991.github.io/polycanon/

## v0.8 — incremental
`python3 site/incremental.py` checks pinned source revisions, archives the public-domain Stephens edition, and emits public metadata only. To retain CC BY-NC-SA manuscript transcriptions for permitted noncommercial use, execute locally with `python3 site/incremental.py --vault /absolute/private/path --noncommercial` (outside repository; user responsible for license compliance). No CI storage of restricted bytes. The sample extends the same deterministic draw from 60 to 240 only if the legacy prefix matches exactly. Automated normalized word comparison is not diplomatic or semantic adjudication. Complex markup is excluded, not interpreted as omission. History is append-only per run/attempt in Git; no raw source text in receipts. 
