"""Polycanon v0.9: provenance-preserving first-hand collation and external acquisitions."""
import hashlib,re,unicodedata,json,urllib.request,urllib.parse,xml.etree.ElementTree as ET,pathlib,concurrent.futures
from collections import Counter,defaultdict
XMLID='{http://www.w3.org/XML/1998/namespace}id'
DSS_REV='0b7774a72b6d0e91712aa2156d2a1d354f1f5e6d'
VATICAN_API='https://ntvmr.uni-muenster.de/community/api/transcript/get/'
VATICAN_IIIF='https://digi.vatlib.it/iiif/MSS_Vat.gr.1209/manifest.json'
def tag(e):return e.tag.rsplit('}',1)[-1]
def nrm(s):return ''.join(c for c in unicodedata.normalize('NFD',s.casefold().replace('ϲ','σ')) if c.isalpha() and not unicodedata.combining(c))
def sinai_index(root):
    out=defaultdict(list)
    for e in root.iter():
        if tag(e)=='ab':
            m=re.fullmatch(r'V-B36K(\d+)V(\d+)-36-JOHN',e.get(XMLID,''))
            if m:out[m[1]+':'+m[2]].append(e)
    return out
def surface(w):
    """Preserve encoded spelling; allow explicit expansions separately, no norm attribute substitution."""
    s=w.text or ''; flags=[]
    for c in w:
        t=tag(c)
        if t=='lb' and c.get('break')=='no' or t=='note' and c.get('type')=='hyphen':pass
        elif t=='seg' and c.get('type')=='margin' and not any(tag(x) in {'gap','unclear','damage','supplied'} for x in c.iter()):flags.append('word_margin_excluded')
        elif t=='ex' and not len(c) and c.text:
            s+=c.text;flags.append('explicit_expansion')
        else:return None,['unresolved_word_markup:'+t]
        # Newline indentation after inline physical milestones is XML formatting,
        # not a space within the inscribed word. Reject genuine ambiguous content.
        tail=c.tail or ''
        if t=='lb' and c.get('break')=='no' or t=='note' and c.get('type')=='hyphen':
            s+=tail.strip()
        elif tail.strip():s+=tail
        
    s=s.strip()
    if not s or s=='⸆':return '',flags+['encoded_empty']
    if not all(c.isalpha() or unicodedata.combining(c) or c in '’ʼ᾿' for c in s):return None,['nonletter_word']
    return s,flags
def layer(blocks,kind):
    result={'status':'not_comparable','flags':[],'words':None,'anchors':[],'correction_sites':0}
    if len(blocks)!=1:result['flags']=['missing_or_multiple'];return result
    b=blocks[0]
    if b.get('type') or b.get('part'):result['flags']=['fragment_or_special_layer'];return result
    words=[]; flags=[]; anchors=[]; corrections=0
    def walk(e,selected=False):
        nonlocal corrections
        t=tag(e)
        if t=='w':
            s,fs=surface(e);flags.extend(fs)
            if s is None:raise ValueError('word')
            if s:words.append(s)
            elif not selected:raise ValueError('unexplained_empty')
            return
        if t=='app':
            corrections+=1
            allowed={'firsthand'} if kind=='sinai' else {'p.m.','firsthand'}
            orig=[c for c in e if tag(c)=='rdg' and c.get('type')=='orig' and c.get('hand') in allowed]
            if len(orig)!=1:raise ValueError('ambiguous_original')
            for c in orig[0]:walk(c,True)
            if (orig[0].text or '').strip():raise ValueError('unencoded_reading_text')
            return
        if t in {'pb','cb','lb'}:
            if e.get(XMLID):anchors.append(e.get(XMLID))
            return
        if t=='pc':return
        if t=='seg' and e.get('type')=='margin':
            if any(tag(c) in {'gap','damage','supplied','unclear'} or tag(c)=='note' and c.get('type')=='library' for c in e.iter()):raise ValueError('margin_warning')
            flags.append('margin_excluded');return
        if t=='note' and e.get('type')=='hyphen':return
        if t=='ab' or t=='rdg':
            if (e.text or '').strip():raise ValueError('unencoded_text')
            for c in e:
                walk(c,selected)
                if (c.tail or '').strip():raise ValueError('unencoded_tail')
            return
        raise ValueError('unresolved:'+t)
    try:
        walk(b)
        if not words:raise ValueError('empty')
        result.update(status='eligible',words=words)
    except ValueError as e:flags.append(str(e))
    result.update(flags=sorted(set(flags)),anchors=anchors,correction_sites=corrections)
    return result
def edit(a,b):
    d=list(range(len(b)+1))
    for i,x in enumerate(a,1):
        row=[i]
        for j,y in enumerate(b,1):row.append(min(row[-1]+1,d[j]+1,d[j-1]+(x!=y)))
        d=row
    return d[-1]
def compare(a,b):
    if not a or not b:return {'status':'not_comparable','semantic':'pending','diplomatic':'pending'}
    x,y=[nrm(w) for w in a],[nrm(w) for w in b]
    if not all(x+y):return {'status':'not_comparable','semantic':'pending','diplomatic':'pending'}
    return {'status':'normalized_equal' if x==y else 'normalized_difference','encoded_word_equal':a==b,'edit_distance':edit(x,y),'tokens_a':len(x),'tokens_b':len(y),'semantic':'pending','diplomatic':'pending'}
def receipt(b,url,kind):
    return {'url':url,'kind':kind,'bytes':len(b),'sha256':hashlib.sha256(b).hexdigest(),'storage':'transient'}
def download(url,limit=60_000_000):
    req=urllib.request.Request(url,headers={'User-Agent':'Polycanon academic audit/0.9'})
    with urllib.request.urlopen(req,timeout=35) as r:
        b=r.read(limit+1)
        if len(b)>limit:raise ValueError('response_limit')
        return b
def vatican():
    r={'status':'not_verified','source':'INTF NTVMR docID 20003; Vatican Library Vat.gr.1209','files':[],'targets':[]}
    queries=['Matt.6.13','Mark.16','John.1.18','John.7-John.8','Acts.8','1John.5']
    def acquire(q):
        url=VATICAN_API+'?'+urllib.parse.urlencode({'docID':'20003','indexContent':q,'format':'tei','joinParts':'true','userName':'PUBLISHED'})
        try:
            b=download(url);root=ET.fromstring(b)
            identity=' '.join(' '.join(e.itertext()) for e in root.iter() if tag(e) in {'teiHeader','msIdentifier','idno','title'})
            has_id=bool(re.search(r'(?<!\d)20003(?!\d)|Vatican|Vat\.?\s*gr\.?\s*1209',identity,re.I))
            verses=[e for e in root.iter() if tag(e)=='ab'];words=sum(tag(e)=='w' for e in root.iter())
            out=receipt(b,url,'targeted_tei_response')
            out.update(identity_confirmed=has_id,verse_blocks=len(verses),words=words,verse_markers=[{'n':e.get('n'),'xml_id':e.get(XMLID)} for e in verses],page_markers=[{'n':e.get('n'),'xml_id':e.get(XMLID),'facs':e.get('facs')} for e in root.iter() if tag(e)=='pb'],requested_locus=q,status='identified_transcription_response' if has_id and verses and words else 'unverified_response')
            return out
        except Exception as e:return {'requested_locus':q,'url':url,'status':'error','error_type':type(e).__name__}
    with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:r['targets']=list(pool.map(acquire,queries))
    r['files']=[x for x in r['targets'] if x.get('status')=='identified_transcription_response']
    r['status']='partial_targeted_transcriptions' if r['files'] else 'not_verified'
    try:
        url=VATICAN_API+'?docID=20003&getCopyright=true';b=download(url,1_000_000)
        r['copyright_response']={**receipt(b,url,'copyright_metadata'),'status':'received_unassessed' if b.strip() else 'empty_response_license_unresolved'}
    except Exception as e:r['copyright_response']={'status':'error','error_type':type(e).__name__}
    try:
        b=download(VATICAN_IIIF,20_000_000);j=json.loads(b)
        canvases=[c for s in j.get('sequences',[]) for c in s.get('canvases',[])]+j.get('items',[])
        if not canvases:raise ValueError('no_canvases')
        r['iiif']={**receipt(b,VATICAN_IIIF,'manifest'),'canvas_count':len(canvases),'status':'manifest_retrieved','locus_mapping':'pending'}
    except Exception as e:r['iiif']={'status':'error','url':VATICAN_IIIF,'error_type':type(e).__name__}
    return r
def qumran(t,fetch_tree,git,read_tree,receipt_fn):
    """Acquire pinned ETCBC feature files, then use TF's official loader for locus anchors."""
    r={'status':'error','revision':DSS_REV,'source':'ETCBC/dss, Martin Abegg; CC BY-NC 4.0','files':[],'loci':[],'catalogue':{'4Q37':'https://www.deadseascrolls.org.il/explore-the-archive/manuscript/4Q37-1?locale=en_US','1QIsa-a':'https://dss.collections.imj.org.il/isaiah'}}
    d=t/'dss'
    try:
        fetch_tree(d,'ETCBC/dss',DSS_REV)
        readme,_=read_tree(d,'README.md')
        if b'Attribution-NonCommercial 4.0' not in readme:raise ValueError('license')
        paths=git(d,'ls-tree','-r','--name-only','FETCH_HEAD','tf').decode().splitlines()
        groups=defaultdict(list)
        for p in paths:
            if p.endswith('.tf'):groups[str(pathlib.PurePosixPath(p).parent)].append(p)
        required={'otype.tf','oslots.tf','book.tf','chapter.tf','verse.tf','scroll.tf','glyph.tf','type.tf','rec.tf','unc.tf','cor.tf','rem.tf','alt.tf'}
        options=[(k,v) for k,v in groups.items() if required <= {pathlib.PurePosixPath(p).name for p in v}]
        if not options:raise ValueError('feature_directory')
        # Prefer most recent numeric dataset directory, not an arbitrary matching file.
        folder,ps=sorted(options,key=lambda z:tuple(int(x) for x in re.findall(r'\d+',z[0])))[-1]
        out=t/'tf_dss';out.mkdir()
        for p in ps:
            b,h=read_tree(d,p);(out/pathlib.PurePosixPath(p).name).write_bytes(b);r['files'].append(receipt_fn(p,b,h,'transient'))
        r.update(status='dataset_verified',feature_directory=folder)
        try:
            from tf.fabric import Fabric
            import importlib.metadata
            r['text_fabric_version']=importlib.metadata.version('text-fabric')
            tf=Fabric(locations=str(out),silent='deep')
            api=tf.load('book chapter verse scroll fragment line glyph type rec unc cor rem alt',silent='deep')
            if api is None:raise ValueError('tf_load')
            F,L=api.F,api.L
            matches=defaultdict(list)
            for w in F.otype.s('word'):
                ref=(str(F.book.v(w)),str(F.chapter.v(w)),str(F.verse.v(w)))
                if ref not in {('Is','53','11'),('Deut','32','8')}:continue
                if ref[0]=='Is':ref=('Isa',ref[1],ref[2])
                parents=L.u(w,otype='scroll')
                if len(parents)!=1:continue
                sc=str(F.scroll.v(parents[0])); lines=L.u(w,otype='line')
                slots=L.d(w,otype='sign')
                glyph=''.join(F.glyph.v(n) or '' for n in slots)
                flagged=any(F.type.v(n) in {'missing','unc'} or any(getattr(F,k).v(n) for k in ('rec','unc','cor','rem','alt')) for n in slots)
                anchors=[{'node':n,'fragment':F.fragment.v(n),'line':F.line.v(n)} for n in lines]
                matches[(ref,sc)].append((w,glyph,flagged,anchors))
            for (ref,sc),rows in sorted(matches.items()):
                words=[x for x in rows if x[1]]
                # Evidence flag only: do not redistribute licensed transcriptions.
                clean=[x for x in words if not x[2]]
                norm=[nrm(x[1]) for x in clean]
                all_norm=[nrm(x[1]) for x in words]
                flags={'unflagged_light_token': 'אור' in norm,'light_token_including_flagged':'אור' in all_norm} if ref[0]=='Isa' else {'unflagged_israel_token':'ישראל' in norm,'unflagged_elohim_token':any(k in norm for k in ('אלהים','אלוהים')),'unflagged_el_token':'אל' in norm,'elohim_token_including_flagged':any(k in all_norm for k in ('אלהים','אלוהים')),'el_token_including_flagged':'אל' in all_norm}
                r['loci'].append({'locus':':'.join(ref),'scroll':sc,'word_nodes':len(rows),'unflagged_nonempty_words':len(clean),'flagged_words':sum(x[2] for x in rows),'anchors':list({json.dumps(a,ensure_ascii=False,sort_keys=True):a for x in rows for a in x[3]}.values()),'candidate_flags':flags,'visual_review':False,'independent_review':False})
            r['locus_status']='mapped' if r['loci'] else 'no_exact_locus'
        except Exception as e:r['locus_status']='error';r['locus_error']=type(e).__name__
    except Exception as e:r['error_type']=type(e).__name__
    return r
def self_test():
    assert nrm('ϲου')==nrm('ΣΟΥ')
    root=ET.fromstring('<TEI><ab xml:id="V-B36K1V18-36-JOHN"><w>α</w><app><rdg type="orig" hand="firsthand"><w>β</w></rdg><rdg type="corr" hand="ca"><w>γ</w></rdg></app><w>δε<note type="hyphen"/><lb break="no"/>κα</w></ab></TEI>')
    result=layer(sinai_index(root)['1:18'],'sinai')
    assert result['words']==['α','β','δεκα'] and result['correction_sites']==1
    assert layer([ET.fromstring('<ab><w><abbr>κς</abbr></w></ab>')],'sinai')['status']=='not_comparable'
    assert layer([ET.fromstring('<ab><app><rdg type="corr" hand="ca"><w>α</w></rdg></app></ab>')],'sinai')['status']=='not_comparable'
    assert compare(['ϲου'],['σου'])['status']=='normalized_equal' and not compare(['ϲου'],['σου'])['encoded_word_equal']
    assert compare(['α'],['β'])['semantic']=='pending'
    assert surface(ET.fromstring('<w>δε<note type="hyphen"/>\n<lb break="no"/>κα</w>'))[0]=='δεκα'
    assert surface(ET.fromstring('<w>δε<lb break="no"/>\n  κα</w>'))[0]=='δεκα'
    assert surface(ET.fromstring('<w>δε κα</w>'))[0] is None
    print('9 v0.9.1 self-tests passed')
def analyse(contents,draw,ed,idx):
    report={'status':'not_run','profile':'firsthand-explicit-expansion-v2','sample_n':len(draw),'semantic':'unreviewed','diplomatic':'unreviewed','rows':[]}
    if 'sinai' not in contents:return report
    root=ET.fromstring(contents['sinai']);sidx=sinai_index(root)
    edition=[e.get('n') for e in root.iter() if tag(e)=='edition']
    report.update(edition=edition,exact_john_markers=len(sidx))
    if '1.95' not in edition or len(sidx)<800:report['status']='schema_validation_failed';return report
    for i,k in enumerate(draw,1):
        ch,v=k.split(':');ba=layer(idx.get('B04K'+ch+'V'+v,[]),'bezae');sa=layer(sidx.get(k,[]),'sinai')
        row={'order':i,'locus':'John '+k,'bezae':{k:v for k,v in ba.items() if k!='words'},'sinai':{k:v for k,v in sa.items() if k!='words'},'bezae_vs_sinai':compare(ba['words'],sa['words']),'sinai_vs_sbl':compare(sa['words'],ed[k]),'bezae_vs_sbl':compare(ba['words'],ed[k])}
        report['rows'].append(row)
    pairs=['bezae_vs_sinai','sinai_vs_sbl','bezae_vs_sbl']
    report['counts']={p:dict(Counter(x[p]['status'] for x in report['rows'])) for p in pairs}
    # Anchor selected disputed passages, never infer physical omission from absent XML.
    candidates=[]
    pattern=re.compile(r'V-B\d+K(\d+)V(\d+)-\d+-(MATT|MARK|JOHN|ACTS|1JOHN)')
    wanted={'MATT':{(6,13)},'MARK':{(16,8),(16,9),(16,20)},'JOHN':{(1,18),(7,52),(7,53),(8,1),(8,11),(8,12)},'ACTS':{(8,36),(8,37),(8,38)},'1JOHN':{(5,7),(5,8)}}
    for e in root.iter():
        if tag(e)!='ab':continue
        mid=e.get(XMLID,'');m=pattern.fullmatch(mid)
        if not m or (int(m[1]),int(m[2])) not in wanted[m[3]]:continue
        # Keep original and correction layers distinguishable, do not publish text.
        app=[x for x in e.iter() if tag(x)=='app']
        hands=Counter(x.get('hand','unknown') for a in app for x in a if tag(x)=='rdg')
        anchors=[x.get(XMLID) for x in e.iter() if tag(x) in {'pb','lb'} and x.get(XMLID)]
        candidates.append({'witness':'GA 01','xml_id':mid,'source_sha256':hashlib.sha256(contents['sinai']).hexdigest(),'anchors':anchors,'correction_sites':len(app),'hands':dict(hands),'status':'transcription_locus_identified','visual_review':False,'independent_review':False})
    report['candidates']=candidates;report['status']='computed'
    return report
