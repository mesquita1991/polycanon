#!/usr/bin/env python3
"""Pinned acquisitions, license gates, longitudinal receipts and conservative collation."""
import argparse,csv,datetime,hashlib,json,os,pathlib,re,subprocess,tempfile,unicodedata,xml.etree.ElementTree as ET
from collections import Counter,defaultdict
import philology_v09 as ph
P=pathlib.Path(__file__).resolve().parents[1]
def load(p):return json.loads(p.read_text(encoding='utf-8'))
def save(p,x):
    p.parent.mkdir(parents=True,exist_ok=True)
    tmp=p.with_suffix(p.suffix+'.part')
    tmp.write_text(json.dumps(x,ensure_ascii=False,indent=2)+'\n',encoding='utf-8');tmp.replace(p)
def git(d,*a):return subprocess.check_output(['git','-C',str(d),*a],stderr=subprocess.PIPE,timeout=180)
def digest(b):return hashlib.sha256(b).hexdigest()
def blob(b):return hashlib.sha1(b'blob '+str(len(b)).encode()+b'\0'+b).hexdigest()
def verify(b,sha,size=None,sha256=None):
    if blob(b)!=sha or (size is not None and len(b)!=size) or (sha256 and digest(b)!=sha256):raise ValueError('integrity mismatch')
def fetch_tree(d,repo,rev):
    d.mkdir()
    git(d,'init','-q');git(d,'fetch','--depth=1','https://github.com/'+repo+'.git',rev)
    if git(d,'rev-parse','FETCH_HEAD').decode().strip()!=rev:raise ValueError('revision mismatch')
def read_tree(d,path):
    h=git(d,'rev-parse','FETCH_HEAD:'+path).decode().strip()
    b=git(d,'show','FETCH_HEAD:'+path);verify(b,h);return b,h
def receipt(path,b,h,storage):
    return {'path':path,'bytes':len(b),'git_blob_sha1':h,'sha256':digest(b),'storage':storage}
def history_projection(report):
    """Keep longitudinal summaries without the per-locus or link payloads."""
    hist={k:v for k,v in report.items() if k!='sample'}
    hist['sample']={k:v for k,v in report.get('sample',{}).items() if k!='rows'}
    if 'philology_v09' in hist:
        hist['philology_v09']={k:v for k,v in hist['philology_v09'].items() if k not in ('rows','candidates')}
    if 'external_v09' in hist:
        hist['external_v09']={k:{a:b for a,b in v.items() if a!='files'} for k,v in hist['external_v09'].items()}
    if 'external_v10' in hist:
        compact={}
        for k,v in hist['external_v10'].items():
            compact[k]=({a:b for a,b in v.items() if a!='links'} if isinstance(v,dict) else {'count':len(v)})
        hist['external_v10']=compact
    return hist
def archive(path,b):
    path.parent.mkdir(parents=True,exist_ok=True)
    if path.exists():
        existing=path.read_bytes()
        # Git may check out LF-authored public-domain text with CRLF on Windows.
        # Accept that working-tree transform without rewriting archived bytes.
        if existing!=b and existing.replace(b'\r\n',b'\n')!=b:raise ValueError('immutable archive mismatch')
    if not path.exists():
        q=path.with_suffix(path.suffix+'.part');q.write_bytes(b);q.replace(path)
def tag(e):return e.tag.rsplit('}',1)[-1]
def norm(t):return ''.join(c for c in unicodedata.normalize('NFD',t.casefold()) if not unicodedata.combining(c) and c.isalpha())
def index_tei(root):
    out=defaultdict(list)
    for e in root.iter():
        if tag(e)=='ab':
            k=e.get('n','')
            if re.fullmatch(r'B04K\d+V\d+',k):out[k].append(e)
    return out
def bezae_canvas_audit():
    """Check CUDL manifest identity and the catalogue's folio-to-canvas pairs."""
    manifest='https://cudl.lib.cam.ac.uk/iiif/MS-NN-00002-00041'
    rows=load(P/'results/bezae_canvases_v061.json')
    result={'manifest':manifest,'status':'not_verified','witness_identity':None,'expected':len(rows),
        'verified':0,'links':[],'image_retrieved':False,'visual_review':False}
    try:
        raw=ph.download(manifest,5_000_000);j=json.loads(raw)
        label=j.get('label','')
        if 'Codex Bezae' not in label or 'MS Nn.2.41' not in label:raise ValueError('manifest_identity')
        canvases={str(c.get('@id')):str(c.get('label')) for s in j.get('sequences',[]) for c in s.get('canvases',[])}
        for row in rows:
            uri=row['canvas']
            observed=canvases.get(uri)
            ok=observed==row['folio']
            service_info=False
            info_url=row.get('image_service','').rstrip('/')+'/info.json'
            try:
                info=json.loads(ph.download(info_url,1_000_000))
                service_info=(info.get('@id') or info.get('id','')).rstrip('/')==row['image_service'].rstrip('/')
            except Exception:pass
            result['links'].append({'locus':row['dossier'],'folio':row['folio'],'canvas':uri,
                'manifest_folio':observed,'mapping_status':'linked_verified' if ok else 'folio_or_canvas_mismatch',
                'link_identity_checked':ok,'image_service_info_url':info_url,
                'image_service_info_verified':service_info,'image_retrieved':False,'visual_review':False})
        result.update(witness_identity=label,verified=sum(x['mapping_status']=='linked_verified' for x in result['links']))
        result['status']='verified' if result['verified']==len(rows) else 'partial_or_mismatch'
        result['manifest_bytes']=len(raw);result['manifest_sha256']=digest(raw)
    except Exception as e:result.update(status='error',error_type=type(e).__name__)
    return result
def safe_words(blocks):
    if len(blocks)!=1:return None,'missing_or_multiple'
    b=blocks[0]
    if b.get('type') or b.get('part'):return None,'layer_or_fragment'
    # Only compare straightforward word nodes, not corrections, gaps or expansions.
    risky={'app','rdg','corr','sic','add','del','gap','unclear','supplied','choice','abbr','ex','damage','subst','seg','note','fw','space','foreign','surplus','milestone'}
    if any(tag(e) in risky for e in b.iter()):return None,'complex_markup'
    ws=[]
    for e in b.iter():
        if tag(e)=='w':
            if len(e) or not e.text or e.tail and e.tail.strip():return None,'complex_word'
            ws.append(e.text)
    return (ws,'eligible') if ws else (None,'empty')
def shuffle(frame,seed):
    f=list(frame);state=seed
    for i in range(len(f)-1,0,-1):
        n=i+1;lim=2**32-2**32%n
        while True:
            state=(1664525*state+1013904223)%2**32
            if state<lim:break
        j=state%n;f[i],f[j]=f[j],f[i]
    return f
def distance(a,b):
    row=list(range(len(b)+1))
    for i,x in enumerate(a,1):
        nxt=[i]
        for j,y in enumerate(b,1):nxt.append(min(row[j]+1,nxt[-1]+1,row[j-1]+(x!=y)))
        row=nxt
    return row[-1]
def compare(a,b):
    if a is None or b is None:return {'status':'not_comparable','semantic':'unreviewed','diplomatic':'unreviewed'}
    x,y=[norm(t) for t in a],[norm(t) for t in b]
    if not all(x+y):return {'status':'not_comparable','semantic':'unreviewed','diplomatic':'unreviewed'}
    return {'status':'normalized_equal' if x==y else 'normalized_difference','encoded_word_equal':a==b,'token_edit_distance':distance(x,y),'tokens_a':len(x),'tokens_b':len(y),'semantic':'unreviewed','diplomatic':'unreviewed'}
def main():
    p=argparse.ArgumentParser();p.add_argument('--vault',type=pathlib.Path);p.add_argument('--noncommercial',action='store_true');p.add_argument('--self-test',action='store_true');args=p.parse_args()
    if args.self_test:
        assert norm('Ἰησοῦς')=='ιησουσ'
        assert compare(['Ἰησοῦς'],['ΙΗΣΟΥΣ'])['status']=='normalized_equal'
        assert not compare(['Ἰησοῦς'],['ΙΗΣΟΥΣ'])['encoded_word_equal']
        assert compare(['α'],['β'])['semantic']=='unreviewed'
        assert distance(['a','b'],['a','c'])==1
        assert len(set(shuffle(range(878),20261202)[:240]))==240
        assert safe_words([ET.fromstring('<ab><app><w>x</w></app></ab>')])[0] is None
        assert safe_words([ET.fromstring('<ab><w>α</w><lb/><w>β</w></ab>')])[0]==['α','β']
        print('8 self-tests passed');ph.self_test()
        assert history_projection({'sample':{'rows':[1],'n':2},'external_v10':{'sinaiticus_loci':[1,2],'facsimile_state':{'all_visual_reviews':False}}})['external_v10']['sinaiticus_loci']=={'count':2}
        print('history projection self-test passed');return
    if args.vault and not args.noncommercial:p.error('vault requires explicit --noncommercial confirmation')
    if args.vault and args.vault.resolve().is_relative_to(P):p.error('vault must be outside public repository')
    inv=load(P/'protocol/inventory.json');a=load(P/'results/bezae_acquisition_v061.json')
    run=os.getenv('GITHUB_RUN_ID','');attempt=os.getenv('GITHUB_RUN_ATTEMPT','1')
    now=datetime.datetime.now(datetime.timezone.utc).isoformat()
    report={'schema':1,'at':now,'commit':os.getenv('GITHUB_SHA') or git(P,'rev-parse','HEAD').decode().strip(),'run_id':run,'attempt':attempt,'sources':{},'sample':{'status':'not_run'},'human':{'visual_reviews':0,'independent_reviews':0,'closed_dossiers':0},'scope':'Pinned source bytes and encoded-word comparisons only; no paleographic or semantic certification.'}
    contents={}
    with tempfile.TemporaryDirectory() as t:
        t=pathlib.Path(t)
        def source(key,fn):
            r={'status':'error','files':[]};report['sources'][key]=r
            try:fn(r);r['status']='verified'
            except Exception as e:r['error_type']=type(e).__name__
        def stephens(r):
            s=inv['stephens'];r.update({'kind':'edition','license':'Public Domain (upstream README)','revision':s['revision'],'repository':s['repository']})
            d=t/'stephens';fetch_tree(d,s['repository'],s['revision'])
            readme,h=read_tree(d,'README.md')
            if b'licensed to the Public Domain' not in readme:raise ValueError('license not verified')
            dest=P/'archive/stephens'/s['revision'];data=[]
            for book in s['books'].split():
                path=s['directory']+'/'+book+s['extension'];b,h=read_tree(d,path)
                data.append((path,b,h))
            for path,b,h in data:
                archive(dest/path,b);r['files'].append(receipt(path,b,h,'public_archive'))
            archive(dest/'SOURCE_README.md',readme)
            contents['stephens']=next(b for path,b,h in data if path.endswith('/JOH.txt'))
        def bezae(r):
            r.update({'kind':'manuscript','license':'CC BY-NC-SA 3.0','repository':a['repository']})
            d=t/'bezae';git(t,'clone','--no-checkout',a['repository']+'.git',str(d))
            license=git(d,'cat-file','blob','33d89a7115f0029a136a70a49757e292078ef08f')
            readme=git(d,'cat-file','blob','63b1bcbd43cb31771bfb7103bb4582371835ddf1')
            for f in a['files']:
                b=git(d,'cat-file','blob',f['git_blob_sha1']);verify(b,f['git_blob_sha1'],f['bytes'],f['sha256'])
                loc='transient'
                if args.vault:
                    target=args.vault/'bezae'/f['git_blob_sha1']
                    archive(target/f['path'],b);archive(target/'license.md',license);archive(target/'README.md',readme);loc='local_vault'
                r['files'].append(receipt(f['path'],b,f['git_blob_sha1'],loc))
                if f['path']=='Bezae-Greek.xml':contents['bezae']=b
        def sinai(r):
            s=inv['sinaiticus_v195'];r.update({'kind':'manuscript','license':s['license'],'revision':s['revision'],'repository':s['repository'],'version_note':s['note']})
            d=t/'sinai';fetch_tree(d,s['repository'],s['revision'])
            license,_=read_tree(d,'license.md');readme,_=read_tree(d,'README.md')
            if b'Attribution-NonCommercial-ShareAlike 3.0' not in license:raise ValueError('license not verified')
            b,h=read_tree(d,s['file']);verify(b,s['git_blob_sha1'],s['size'])
            loc='transient'
            if args.vault:
                dest=args.vault/'sinaiticus'/s['revision'];archive(dest/s['file'],b);archive(dest/'license.md',license);archive(dest/'README.md',readme);loc='local_vault'
            r['files'].append(receipt(s['file'],b,h,loc));contents['sinai']=b
        def sbl(r):
            s=inv['sblgnt'];r.update({'kind':'edition','revision':s['revision'],'repository':s['repository'],'license':'Upstream terms; no redistribution in this workflow'})
            d=t/'sbl';fetch_tree(d,s['repository'],s['revision'])
            path=s['directory']+'/John.xml';b,h=read_tree(d,path)
            verify(b,'11e232c7ab1b4955b6a982e9c2e7087ac7962083')
            r['files'].append(receipt(path,b,h,'transient'));contents['sbl']=b
        for k,f in [('stephens',stephens),('bezae',bezae),('sinaiticus',sinai),('sblgnt_john',sbl)]:source(k,f)
        report['external_v09']={'vatican':ph.vatican(),'qumran':ph.qumran(t,fetch_tree,git,read_tree,receipt)}
        vatican_map=report['external_v09']['vatican'].get('iiif',{}).get('mappings',[])
        report['external_v10']={'bezae_canvases':bezae_canvas_audit(),
            'sinaiticus_loci':report.get('philology_v09',{}).get('candidates',[]),
            'facsimile_state':{'sinaiticus':'transcription_anchors_identified_image_not_retrieved',
                'vatican':{'linked_verified':sum(x.get('mapping_status')=='linked_verified_manifest_canvas' for x in vatican_map),
                    'unresolved':sum(x.get('mapping_status')!='linked_verified_manifest_canvas' for x in vatican_map),
                    'status':'partial_manifest_canvas_mapping'},
                'qumran':'scroll_fragment_line_anchors_catalogue_image_join_pending',
                'all_visual_reviews':False}}
    if 'sbl' in contents and 'bezae' in contents:
        try:
            root=ET.fromstring(contents['sbl']);frame=[];ed={};key=None
            for e in root.iter():
                if tag(e)=='verse-number':
                    key=e.get('id','').removeprefix('John ')
                    if not re.fullmatch(r'\d+:\d+',key):key=None;continue
                    if key not in ed:frame.append(key);ed[key]=[]
                elif tag(e)=='w' and key:ed[key].append(''.join(e.itertext()))
            assert len(frame)==878
            draw=shuffle(frame,20261202)[:240]
            with (P/'results/john_probability_sample_v061.csv').open() as f:old=[x['locus'].removeprefix('John ') for x in csv.DictReader(f)]
            assert draw[:len(old)]==old
            idx=index_tei(ET.fromstring(contents['bezae']))
            si=None;si_status='not_acquired'
            if 'sinai' in contents:
                try:si=index_tei(ET.fromstring(contents['sinai']));si_status='exact_ab_schema' if si else 'unsupported_schema'
                except ET.ParseError:si_status='xml_parse_error'
            tr={}
            if 'stephens' in contents:
                for line in contents['stephens'].decode('utf-8-sig').splitlines():
                    m=re.match(r'^(\d+:\d+)\s+(.+)$',line)
                    if m:tr[m[1]]=m[2].split()
            rows=[]
            for i,k in enumerate(draw,1):
                ch,v=k.split(':');id='B04K'+ch+'V'+v
                a1,reason=safe_words(idx.get(id,[]));b1,reason2=safe_words(si.get(id,[])) if si else (None,si_status)
                rows.append({'order':i,'locus':'John '+k,'bezae_eligibility':reason,'sinai_eligibility':reason2,'bezae_vs_sbl':compare(a1,ed[k]),'bezae_vs_sinai':compare(a1,b1),'stephens_vs_sbl':compare(tr.get(k),ed[k])})
            pairs=['bezae_vs_sbl','bezae_vs_sinai','stephens_vs_sbl']
            report['philology_v09']=ph.analyse(contents,draw,ed,idx)
            if 'external_v10' in report:report['external_v10']['sinaiticus_loci']=report['philology_v09'].get('candidates',[])
            report['sample']={'status':'verified_prefix','frame_n':len(frame),'n':len(rows),'seed':20261202,'legacy_prefix_n':len(old),'sinai_schema':si_status,'sinai_exact_markers':len(si or {}),'counts':{p:dict(Counter(x[p]['status'] for x in rows)) for p in pairs},'rows':rows,'scope':'Conservative encoded-word comparison, not diplomatic identity or semantic significance. No source text redistributed.'}
        except Exception as e:report['sample']={'status':'error','error_type':type(e).__name__}
    report['metrics']={'manuscripts_acquired_this_run':sum(r.get('kind')=='manuscript' and r['status']=='verified' for r in report['sources'].values()),'verified_files_this_run':sum(len(r['files']) for r in report['sources'].values() if r['status']=='verified'),'public_archive_files':sum(f['storage']=='public_archive' for r in report['sources'].values() if r['status']=='verified' for f in r['files']),'local_vault_files':sum(f['storage']=='local_vault' for r in report['sources'].values() if r['status']=='verified' for f in r['files']),'sample_n':report['sample'].get('n',0)}
    # Never publish local-vault receipts automatically; only CI metadata goes into public history.
    if args.vault:save(args.vault/'receipt.json',report)
    else:
        save(P/'results/incremental_latest.json',report)
        if run and run.isdigit() and attempt.isdigit():
            hist=history_projection(report)
            save(P/'results/history'/f'{run}-{attempt}.json',hist)
    print(json.dumps({'metrics':report['metrics'],'sources':{k:v['status'] for k,v in report['sources'].items()},'sample':{k:v for k,v in report['sample'].items() if k!='rows'}},ensure_ascii=False))
if __name__=='__main__':main()
