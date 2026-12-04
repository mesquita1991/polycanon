#!/usr/bin/env python3
"""Build a static, source-linked audit portal; never promote unreviewed evidence."""
import csv, json, hashlib, html, pathlib, shutil, subprocess, tempfile, os, datetime, argparse
from collections import Counter
P=pathlib.Path(__file__).resolve().parents[1]
O=P/'_site'
def read(p): return json.loads((P/p).read_text())
def esc(s): return html.escape(str(s),quote=True)
def check(ok,msg):
    if not ok: raise ValueError(msg)
def dump(p,x): p.write_text(json.dumps(x,ensure_ascii=False,indent=2)+'\n')
parser=argparse.ArgumentParser();parser.add_argument('--audit',action='store_true');args=parser.parse_args()
a=read('results/bezae_acquisition_v061.json');c=read('results/bezae_canvases_v061.json');m=read('results/john_sample_metadata_v061.json');inv=read('protocol/inventory.json');d=read('site/dossiers.json')
facsimiles=read('protocol/facsimile_mappings_v010.json');review_protocol=read('protocol/review_v010.json')
with (P/'results/john_probability_sample_v061.csv').open(newline='') as f: sample=list(csv.DictReader(f))
counts=Counter(x['marker_status'] for x in sample)
check(dict(counts)==m['counts'],'CSV counts inconsistent')
check(len({x['locus'] for x in sample})==len(sample)<=m['frame_n'],'Invalid sample frame')
check([int(x['draw_order']) for x in sample]==list(range(1,len(sample)+1)),'Draw order invalid')
check(len({x['canvas'] for x in c})==len(c),'Duplicate canvas')
check(len(d)==8 and len({x['id'] for x in d})==8,'Dossier registry invalid')
check(all(x['status']=='open' for x in d),'Closure requires a new evidence schema and validator')
verified=[x for x in a['files'] if x['git_blob_verified'] is True]
check(all(len(x['sha256'])==64 and len(x['git_blob_sha1'])==40 and x['bytes']>0 for x in verified),'Invalid hash record')
metrics={'dossiers':len(d),'closed':0,'witnesses_transient':int(len(verified)==len(a['files']) and bool(verified)),'files_verified_historical':len(verified),'bytes_historical':sum(x['bytes'] for x in verified),'persisted':sum(x['persisted'] is True for x in a['files']),'canvases':len(c),'visual_reviews':sum(x['visual_review'] is True for x in c),'independent_reviews':int(a['independent_review'] is True),'sample_n':len(sample),'frame_n':m['frame_n'],'sample_counts':dict(counts),'inventoried_books':sum(len(x.get('books','').split()) for x in inv.values())}
stamp=datetime.datetime.now(datetime.timezone.utc).isoformat()
audit={'at':stamp,'status':'not_run','files':[],'scope':'Transient upstream byte recheck; not persistence or paleographic review.'}
if args.audit:
    try:
        with tempfile.TemporaryDirectory() as tmp:
            subprocess.run(['git','clone','--no-checkout',a['repository']+'.git',tmp],check=True,timeout=180,capture_output=True)
            for r in a['files']:
                b=subprocess.check_output(['git','-C',tmp,'cat-file','blob',r['git_blob_sha1']],timeout=60)
                h=hashlib.sha256(b).hexdigest(); g=hashlib.sha1(b'blob '+str(len(b)).encode()+b'\0'+b).hexdigest()
                ok=h==r['sha256'] and g==r['git_blob_sha1'] and len(b)==r['bytes']
                audit['files'].append({'path':r['path'],'bytes':len(b),'sha256':h,'git_blob_sha1':g,'match':ok})
            audit['status']='verified' if all(x['match'] for x in audit['files']) and len(audit['files'])==len(a['files']) else 'mismatch'
    except Exception as e:
        audit['status']='error';audit['error_type']=type(e).__name__
commit=os.environ.get('GITHUB_SHA') or subprocess.check_output(['git','rev-parse','HEAD'],cwd=P,text=True).strip()
run=os.environ.get('GITHUB_RUN_ID','')
if O.exists(): shutil.rmtree(O)
O.mkdir(); (O/'data').mkdir()
sources=['results/bezae_acquisition_v061.json','results/bezae_canvases_v061.json','results/bezae_findings_v061.md','results/john_probability_sample_v061.csv','results/john_sample_metadata_v061.json','protocol/inventory.json','protocol/validation.md','protocol/facsimile_mappings_v010.json','protocol/review_v010.json','site/dossiers.json']
manifest={p:hashlib.sha256((P/p).read_bytes()).hexdigest() for p in sources}
for p in sources: shutil.copyfile(P/p,O/'data'/pathlib.Path(p).name)
dump(O/'data/snapshot.json',{'version':'0.10-experimental','generated_at':stamp,'commit':commit,'run_id':run,'metrics':metrics,'upstream_audit':audit,'source_sha256':manifest})
repo='https://github.com/mesquita1991/polycanon'
nav=[('index.html','Visão geral'),('dossiers.html','Dossiês'),('sample.html','Amostra'),('evidence.html','Evidências'),('method.html','Método'),('incremental.html','Aquisição e histórico'),('philology.html','Colação filológica')]
def link(url,label):return '<a href="'+esc(url)+'">'+esc(label)+'</a>'
def table(headers,rows):
    return '<div class="scroll"><table><thead><tr>'+''.join('<th scope="col">'+esc(h)+'</th>' for h in headers)+'</tr></thead><tbody>'+''.join('<tr>'+''.join('<td>'+v+'</td>' for v in row)+'</tr>' for row in rows)+'</tbody></table></div>'
def page(name,title,body):
    n=''.join('<a '+('aria-current="page" ' if href==name else '')+'href="'+href+'">'+label+'</a>' for href,label in nav)
    s='<!doctype html><html lang="pt-BR"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>'+esc(title)+' | Polycanon</title><link rel="stylesheet" href="style.css"><script defer src="filter.js"></script></head><body><a class="skip" href="#main">Ir ao conteúdo</a><header><div class="brand">POLYCANON <small>v0.10 experimental</small></div><nav aria-label="Navegação">'+n+'</nav></header><main id="main"><p class="eyebrow">CRÍTICA TEXTUAL / PROVENIÊNCIA</p><h1>'+esc(title)+'</h1>'+body+'</main><footer>Experimental · '+link(repo+'/commit/'+commit,commit[:12])+' · '+esc(stamp)+' · '+link('data/snapshot.json','Snapshot JSON')+' · '+link(repo,'GitHub')+'</footer></body></html>'
    (O/name).write_text(s,encoding='utf-8')
def cards(items):return '<div class="cards">'+''.join('<article><strong>'+esc(v)+'</strong><span>'+esc(k)+'</span></article>' for k,v in items)+'</div>'
page('index.html','Observatório de evidências','<p class="lead">A integridade histórica das Escrituras exige preservar sua diversidade textual, não suprimi-la em favor de uma uniformidade retrospectiva.</p><p class="notice">Não certificado. Recuperação em transcrição não equivale a conferência visual. Nenhum dossiê encerrado.</p>'+cards([('Dossiês fechados',str(metrics['closed'])+'/'+str(metrics['dossiers'])),('Testemunhos em transcrição transitória',metrics['witnesses_transient']),('Arquivos com hash histórico verificado',metrics['files_verified_historical']),('Bytes historicamente processados',metrics['bytes_historical']),('Canvases IIIF vinculados',metrics['canvases']),('Originais persistidos',metrics['persisted']),('Conferências visuais',metrics['visual_reviews']),('Revisões independentes',metrics['independent_reviews']),('Unidades sorteadas',metrics['sample_n']),('Livros inventariados (não adquiridos)',metrics['inventoried_books'])])+'<h2>Auditoria automatizada</h2><p>Rechecagem dos blobs de origem nesta execução: <strong>'+esc(audit['status'])+'</strong>. Não altera os indicadores de validação humana. '+link('data/snapshot.json','Ver recibo e hashes')+'. '+(link(repo+'/actions/runs/'+run,'Execução CI') if run else 'Build local')+'</p><h2>Trilhas</h2><div class="cards">'+''.join('<article>'+link(href,label)+'</article>' for href,label in nav[1:])+'</div>')
body='<p>Oito loci selecionados intencionalmente. Não constituem uma amostra representativa.</p><label for="filter">Pesquisar passagem ou tema</label><input id="filter" type="search" placeholder="Ex.: Marcos" aria-controls="registry"><p id="filter-count" aria-live="polite"></p><div id="registry">'
for x in d:
    body+='<article class="record" data-search id="'+esc(x['id'])+'"><h2>'+esc(x['label'])+'</h2><p><b>'+esc(x['topic'])+'</b> · Aberto</p><p>'+esc(x['finding'])+'</p><p>Conferência visual: pendente. Revisão independente: pendente.</p>'
    for y in c:
        if y['dossier']==x.get('key'):body+='<p>'+link(y['viewer'],'Cambridge · f. '+y['folio'])+' · '+link(y['canvas'],'Canvas IIIF')+' · não conferido</p>'
    body+='</article>'
page('dossiers.html','Registro dos dossiês',body+'</div>')
labels={'one_block_layer_unreviewed':'Bloco único, camada não revisada','supplement':'Suplemento','no_exact_marker':'Sem marcador exato'}
page('sample.html','Amostragem de João','<p>Quadro: '+esc(m['frame_n'])+' identificadores do SBLGNT. Semente: '+esc(m['seed'])+'. Sorteio pseudorrandômico sem reposição. Não mede concordância semântica ou identidade diplomática.</p>'+cards([(labels.get(k,k),f'{v}/{len(sample)}') for k,v in counts.items()])+'<p>'+link('data/john_probability_sample_v061.csv','Baixar CSV')+' · '+link('data/john_sample_metadata_v061.json','Metadados e algoritmo')+'</p><label for="filter">Filtrar amostra</label><input id="filter" type="search" aria-controls="registry"><p id="filter-count" aria-live="polite"></p><div id="registry">'+table(['Ordem','Locus','Marcador','Semântica','Diplomática'],[[esc(x['draw_order']),esc(x['locus']),esc(labels.get(x['marker_status'],x['marker_status'])),esc(x['semantic_status']),esc(x['diplomatic_status'])] for x in sample])+'</div>')
page('evidence.html','Cadeia documental','<p>Codex Bezae · GA 05. Um manuscrito bilíngue, não dois testemunhos independentes. '+esc(a['attribution'])+' · '+esc(a['license'])+'. '+link(a['repository'],'Fonte institucional')+' · '+link(a['manifest'],'Manifesto IIIF')+'</p>'+table(['Arquivo','Bytes','SHA-256','Persistido'],[[esc(x['path']),esc(x['bytes']),'<code>'+esc(x['sha256'])+'</code>','Sim' if x['persisted'] else 'Não'] for x in a['files']])+'<h2>Auditoria de origem</h2><p>'+esc(audit['status'])+' · '+link('data/snapshot.json','Recibo estruturado')+'</p><h2>Canvases</h2>'+table(['Passagem','Fólio','Fonte','Visual'],[[esc(y['dossier']),esc(y['folio']),link(y['viewer'],'Abrir Cambridge')+' · '+link(y['canvas'],'IIIF'),'Conferido' if y['visual_review'] else 'Pendente'] for y in c])+'<h2>Arquivos de evidência e hashes do build</h2>'+table(['Arquivo','SHA-256'],[[link('data/'+pathlib.Path(p).name,p),'<code>'+h+'</code>'] for p,h in manifest.items()]))
page('method.html','Método e critérios','<p>Não confundir quantidade de variantes com relevância semântica, nem concordância normalizada com identidade diplomática.</p><h2>Critérios cumulativos de encerramento</h2><ol><li>Aquisição integral licenciada e hashes.</li><li>Identificação de testemunho, mão e camada.</li><li>Vínculo IIIF e conferência visual.</li><li>Colação sensível à grafia, elisão, segmentação e correções.</li><li>Segundo leitor real independente e adjudicação.</li></ol><p>Lacuna material, ausência de marcador e omissão textual são categorias distintas. Amostras dirigidas e probabilísticas não devem ser misturadas. Sem generalização além do quadro.</p><p>'+link('data/validation.md','Protocolo original')+' · '+link('data/inventory.json','Inventário')+' · '+link('data/bezae_findings_v061.md','Resultados e limites')+'</p><h2>Automação</h2><p>Build por push, execução manual e programação diária. A rechecagem transitória não arquiva nem redistribui XML ou imagens. O snapshot contém a revisão Git, hashes das fontes e estado da execução. Nenhuma revisão humana é simulada.</p><p>'+link(repo+'/actions','Histórico de execuções')+'</p>')
inc_path=P/'results/incremental_latest.json'
if inc_path.exists():
    inc=load_inc=json.loads(inc_path.read_text())
    shutil.copyfile(inc_path,O/'data/incremental_latest.json')
    history=[json.loads(p.read_text()) for p in sorted((P/'results/history').glob('*.json'))]
    history.sort(key=lambda x:x['at'])
    dump(O/'data/history.json',history)
    body='<p>Auditoria por revisão fixada. Edições não contam como manuscritos. Nenhum XML licenciado é publicado.</p>'+cards([(k,v) for k,v in inc['metrics'].items()])+'<p>'+link('data/incremental_latest.json','Recibo integral')+' · '+link('data/history.json','Série longitudinal JSON')+'</p>'
    body+='<h2>Fontes nesta execução</h2>'+table(['Fonte','Estado','Arquivos','Licença'],[[esc(k),esc(v['status']),esc(len(v['files'])),esc(v.get('license',''))] for k,v in inc['sources'].items()])
    sp=inc['sample']
    body+='<h2>Ampliação da amostra</h2><p>'+esc(sp.get('status'))+' · '+esc(sp.get('n',0))+' unidades. Identidade diplomática e relevância semântica permanecem não revisadas.</p>'
    body+=table(['Par','Categorias computacionais'],[[esc(k),esc(json.dumps(v,ensure_ascii=False))] for k,v in sp.get('counts',{}).items()])
    body+='<h2>Histórico de execuções</h2>'+table(['UTC','Execução','Manuscritos','Arquivos','Amostra'],[[esc(x['at']),link(repo+'/actions/runs/'+x['run_id'],x['run_id']),esc(x['metrics']['manuscripts_acquired_this_run']),esc(x['metrics']['verified_files_this_run']),esc(x['metrics']['sample_n'])] for x in history])
    page('incremental.html','Aquisição, comparação e histórico',body)
else:page('incremental.html','Aquisição, comparação e histórico','<p>Recibo incremental ainda não disponível.</p>')
if inc_path.exists():
    ph=inc.get('philology_v09',{});ext=inc.get('external_v09',{});ext10=inc.get('external_v10',{})
    body='<p class="notice">v0.10 mantém a grafia diplomática e a expansão lexical em camadas distintas. Concordância normalizada, identidade diplomática e interpretação semântica continuam separadas.</p><p>'+link('data/incremental_latest.json','Recibo e registros por locus')+'</p>'
    body+=cards([('Marcadores exatos de João no Sinaítico',ph.get('exact_john_markers',0)),('Amostra',ph.get('sample_n',0)),('Estado',ph.get('status','pendente'))])
    body+=table(['Par','Contagens'],[[esc(k),esc(json.dumps(v,ensure_ascii=False))] for k,v in ph.get('counts',{}).items()])
    body+='<h2>Adjudicação filológica: fila documentada</h2><p>Identificação de loci e camadas na transcrição institucional; segunda leitura real e fac-símile pendentes.</p>'+table(['Testemunho','XML ID','Linhas','Correções'],[[esc(x['witness']),esc(x['xml_id']),esc(', '.join(x['anchors'])),esc(x['correction_sites'])] for x in ph.get('candidates',[])])
    va=ext.get('vatican',{});qu=ext.get('qumran',{})
    body+='<h2>Vaticano</h2><p>'+esc(va.get('status','pendente'))+' · '+link('https://digi.vatlib.it/','Biblioteca Vaticana')+'</p>'+table(['Locus solicitado','Estado','Blocos'],[[link(x['url'],x['requested_locus']),esc(x['status']),esc(x.get('verse_blocks',''))] for x in va.get('targets',[])])
    body+='<h2>Qumran</h2><p>'+esc(qu.get('status','pendente'))+' · '+esc(qu.get('locus_status',''))+' · '+link('https://github.com/ETCBC/dss','ETCBC/Abegg')+'</p>'+table(['Passagem','Testemunho','Palavras não marcadas','Sinais de reconstrução/incerteza'],[[esc(x['locus']),esc(x['scroll']),esc(x['unflagged_nonempty_words']),esc(x['flagged_words'])] for x in qu.get('loci',[])])
    adjudication=json.loads((P/'protocol/adjudication_v091.json').read_text())
    shutil.copyfile(P/'protocol/adjudication_v091.json',O/'data/adjudication_v091.json')
    body+='<h2>Primeira análise filológica documentada</h2><p>'+esc(adjudication['passage'])+' · '+esc(adjudication['witness'])+' · '+esc(adjudication['status'])+' · '+link(adjudication['source'],'XML fixado')+' · '+link(adjudication['viewer'],'Visualizador institucional')+' · '+link('data/adjudication_v091.json','Registro estruturado')+'</p>'
    body+=table(['Unidade','Camada','Interpretação provisória','Limite'],[[esc(x['unit']),esc(x['layer']),esc(x['finding']),esc(x['limit'])] for x in adjudication['findings']])
    ns=ph.get('nomina_sacra',{})
    body+='<h2>Nomina sacra: grafia e expansão em camadas separadas</h2><p>Comparação pareada nos mesmos '+esc(ns.get('sample_n',0))+' loci: v0.9.1 com abreviaturas excluídas versus v0.10 com expansão conservadora apenas quando a marca explícita, o lema e a correspondência do TEI coincidem. Nenhuma expansão altera a forma diplomática. Casos ambíguos permanecem excluídos.</p>'+cards([('Comparação v0.9.1',json.dumps(ns.get('baseline_counts',{}),ensure_ascii=False)),('Comparação v0.10',json.dumps(ns.get('v10_counts',{}),ensure_ascii=False)),('Revisão semântica',ns.get('semantic','unreviewed')),('Identidade diplomática',ns.get('diplomatic','unreviewed'))])
    body+=table(['Testemunho','Forma diplomática','Decisão','Ocorrências','Loci da amostra'],[[esc(x['witness']),'<code>'+esc(x['diplomatic_form'])+'</code>',esc(x['decision']),esc(x['occurrences']),esc(', '.join(x['sample_loci']))] for x in ns.get('inventory',[])])
    bmap=ext10.get('bezae_canvases',{})
    body+='<h2>Fac-símiles e canvases: estado da ligação</h2><p>Ligação a registro não equivale a imagem recuperada nem a conferência visual. Manifesto Cambridge: '+esc(bmap.get('status','pendente'))+' ('+esc(bmap.get('verified',0))+'/'+esc(bmap.get('expected',0))+' canvases com identidade e fólio conferidos no manifesto).</p>'+table(['Locus','Fólio','Canvas','Rótulo no manifesto','Estado'],[[esc(x.get('locus')),esc(x.get('folio')),link(x.get('canvas',''),x.get('canvas','')),esc(x.get('manifest_folio')),esc(x.get('mapping_status'))] for x in bmap.get('links',[])])
    vmap=va.get('iiif',{}).get('mappings',[])
    body+='<h3>Vaticano: marcadores TEI e manifesto IIIF</h3>'+table(['Locus','Marcador TEI','Canvas IIIF','Fólio do manifesto','Ligação'],[[esc(x.get('locus')),esc(x.get('transcription_page_marker')),link(x.get('canvas_id',''),x.get('canvas_id','')),esc(x.get('folio_label')),esc(x.get('mapping_status'))] for x in vmap])
    sinai=next((x for x in facsimiles['links'] if 'Sinaiticus' in x['witness']),{})
    body+='<h3>Sinaítico: âncoras da transcrição</h3><p>Os loci identificados não implicam recuperação da imagem. '+link(sinai.get('viewer',''), 'Abrir visualizador institucional')+' · '+link('data/facsimile_mappings_v010.json','Mapa completo e limites')+'.</p>'+table(['XML ID','Âncoras de fólio/linha','Link','Imagem recuperada','Conferência visual'],[[esc(x['xml_id']),esc(', '.join(x['anchors'])),link(sinai.get('viewer',''),'Visualizador'), 'Não','Não'] for x in ph.get('candidates',[])])
    ql=qu.get('loci',[]);qrows=[]
    for x in ql:
        scroll=x['scroll'];viewer='https://www.deadseascrolls.org.il/explore-the-archive/manuscript/4Q37-1?locale=en_US' if scroll=='4Q37' else ('https://dss.collections.imj.org.il/isaiah' if scroll.lower()=='1qisaa' else 'https://www.deadseascrolls.org.il/explore-the-archive')
        folio=sorted({str(a['fragment']) for a in x.get('anchors',[])})
        lines=sorted({str(a['line']) for a in x.get('anchors',[])})
        qrows.append([esc(x['locus']),esc(scroll),esc(', '.join(folio)),esc(', '.join(lines)),link(viewer,'Catálogo institucional'), 'Não','Não'])
    body+='<h3>Qumran: rolo, fragmento e linha no corpus</h3><p>Os vínculos ao corpus ETCBC são identificados; o vínculo de cada fragmento do corpus à imagem institucional ainda não foi confirmado.</p>'+table(['Locus','Rolo','Fragmento','Linha(s)','Catálogo','Imagem recuperada','Conferência visual'],qrows)
    body+='<h2>Revisão independente</h2><p>Estado: '+esc(review_protocol['current_state'])+' · revisões independentes confirmadas: '+esc(review_protocol['independent_review_count'])+'. Não há segundo leitor humano registrado; nenhuma análise é declarada independente.</p><p>'+link('data/review_v010.json','Baixar ficha, critérios, estados e proteção contra autoatribuição')+'</p>'
    page('philology.html','Colação filológica e novos testemunhos',body)
else:page('philology.html','Colação filológica e novos testemunhos','<p>Recibo v0.9 ainda não disponível.</p>')
for name in ('style.css','filter.js'):shutil.copyfile(P/'site'/name,O/name)
(O/'.nojekyll').touch()
check(all((O/x).is_file() for x,_ in nav),'Missing pages')
print(json.dumps({'metrics':metrics,'audit':audit['status'],'pages':len(nav)},ensure_ascii=False))
