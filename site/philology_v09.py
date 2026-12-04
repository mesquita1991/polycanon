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

# Editorial expansion is kept in a separate layer from the recorded spelling.
# The whitelist is intentionally small: each form is keyed to a lemma recorded
# by the Sinaiticus TEI, and unrecognized or conflicting forms stay excluded.
NOMINA_SACRA = {
    'θϲ': ('θεός', 'G2316'), 'θν': ('θεός', 'G2316'),
    'θυ': ('θεός', 'G2316'), 'θω': ('θεός', 'G2316'), 'θε': ('θεός', 'G2316'),
    'κϲ': ('κύριος', 'G2962'), 'κυ': ('κύριος', 'G2962'),
    'κν': ('κύριος', 'G2962'), 'κω': ('κύριος', 'G2962'), 'κε': ('κύριος', 'G2962'),
    'χϲ': ('χριστός', 'G5547'), 'χυ': ('χριστός', 'G5547'),
    'χν': ('χριστός', 'G5547'), 'χω': ('χριστός', 'G5547'), 'χε': ('χριστός', 'G5547'),
    'ιϲ': ('Ἰησοῦς', 'G2424'), 'ιυ': ('Ἰησοῦς', 'G2424'),
    'ιν': ('Ἰησοῦς', 'G2424'), 'ιω': ('Ἰησοῦς', 'G2424'), 'ιε': ('Ἰησοῦς', 'G2424'),
    'πνα': ('πνεῦμα', 'G4151'), 'πνϲ': ('πνεῦμα', 'G4151'),
    'πνι': ('πνεῦμα', 'G4151'), 'πνατος': ('πνεῦμα', 'G4151'),
}
NOMINA_SACRA_NORM = {nrm(k):v for k,v in NOMINA_SACRA.items()}
def ns_surface(w):
    """Return an allowed lexical expansion while retaining the diplomatic siglum."""
    abbr=[x for x in w if tag(x)=='abbr']
    if len(abbr)!=1 or len(list(w))!=1 or abbr[0].get('type')!='nomSac':
        return None, {'status':'excluded_ambiguous_markup'}
    a=abbr[0]
    if len(list(a))!=1 or tag(a[0])!='hi' or a[0].get('rend')!='overline':
        return None, {'status':'excluded_no_explicit_overline'}
    form=''.join(a[0].itertext()).strip()
    candidate=NOMINA_SACRA_NORM.get(nrm(form))
    if not candidate:
        return None, {'status':'excluded_unmapped_form','diplomatic_form':form}
    expansion,strong=candidate
    lemma=w.get('lemma','')
    corresp=w.get('corresp','')
    if ('strong:'+strong not in lemma and 'strong:'+strong not in corresp) or not corresp:
        return None, {'status':'excluded_expansion_not_crosschecked','diplomatic_form':form}
    if nrm(corresp)!=nrm(expansion):
        return None, {'status':'excluded_conflicting_corresp','diplomatic_form':form}
    return expansion, {'status':'expanded_controlled','diplomatic_form':form,
        'expansion':expansion,'lemma_id':'strong:'+strong,'corresp_checked':True}

def nomina_layer(blocks,kind):
    """v0.10 paired lexical layer; v0.9.1 word eligibility remains untouched."""
    result=layer(blocks,kind)
    if result['status']=='eligible':return result['words'],[]
    if not set(result.get('flags',[])) <= {'unresolved_word_markup:abbr'}:return None,[]
    if len(blocks)!=1:return None,[]
    # Re-read only blocks that failed solely because the word contains a
    # whitelisted, explicitly marked and metadata-crosschecked nomen sacrum.
    words=[];inventory=[];b=blocks[0]
    if b.get('type') or b.get('part'):return None,[]
    def walk(e,selected=False):
        t=tag(e)
        if t=='w':
            expanded,detail=ns_surface(e)
            if expanded is not None:
                words.append(expanded);inventory.append(detail);return
            s,flags=surface(e)
            if s is None or any(x.startswith('unresolved_word_markup:abbr') for x in flags):
                raise ValueError('unresolved_word')
            if s:words.append(s)
            elif not selected:raise ValueError('unexplained_empty')
            return
        if t=='app':
            allowed={'firsthand'} if kind=='sinai' else {'p.m.','firsthand'}
            orig=[c for c in e if tag(c)=='rdg' and c.get('type')=='orig' and c.get('hand') in allowed]
            if len(orig)!=1:raise ValueError('ambiguous_original')
            for c in orig[0]:walk(c,True)
            return
        if t in {'pb','cb','lb','pc'}:return
        if t=='note' and e.get('type')=='hyphen':return
        if t=='seg' and e.get('type')=='margin':return
        if t in {'ab','rdg'}:
            if (e.text or '').strip():raise ValueError('unencoded_text')
            for c in e:
                walk(c,selected)
                if (c.tail or '').strip():raise ValueError('unencoded_tail')
            return
        raise ValueError('unresolved:'+t)
    try:
        walk(b)
        if not words:raise ValueError('empty')
        return words,inventory
    except ValueError:return None,inventory

def selected_reading_words(blocks,kind):
    """Yield word elements from the same conservative first-hand layer as layer()."""
    if len(blocks)!=1:return []
    out=[]
    def walk(e):
        t=tag(e)
        if t=='w':out.append(e);return
        if t=='app':
            allowed={'firsthand'} if kind=='sinai' else {'p.m.','firsthand'}
            orig=[c for c in e if tag(c)=='rdg' and c.get('type')=='orig' and c.get('hand') in allowed]
            if len(orig)!=1:raise ValueError('ambiguous_original')
            for c in orig[0]:walk(c)
            return
        if t in {'pb','cb','lb','pc'} or (t=='note' and e.get('type')=='hyphen'):return
        if t=='seg' and e.get('type')=='margin':return
        if t in {'ab','rdg'}:
            for c in e:walk(c)
            return
        raise ValueError('unresolved:'+t)
    try:walk(blocks[0])
    except ValueError:return []
    return out

def paired_nomina_report(root,idx,edition,draw):
    sidx=sinai_index(root);rows=[];inventory=Counter();contexts=defaultdict(set)
    for order,k in enumerate(draw,1):
        ch,v=k.split(':')
        for witness,blocks,kind in [('bezae',idx.get('B04K'+ch+'V'+v,[]),'bezae'),('sinai',sidx.get(k,[]),'sinai')]:
            # Inventory is from the same 240 sampled loci, independent of
            # pairwise eligibility, and includes only explicit nomSac tags.
            for w in selected_reading_words(blocks,kind):
                exp,meta=ns_surface(w)
                abbr=next((a for a in w if tag(a)=='abbr' and a.get('type')=='nomSac'),None)
                if abbr is not None:
                    form=''.join(abbr.itertext()).strip();key=(witness,form,meta['status'])
                    inventory[key]+=1;contexts[key].add(k)
        b0=layer(idx.get('B04K'+ch+'V'+v,[]),'bezae')
        s0=layer(sidx.get(k,[]),'sinai')
        b1,bi=nomina_layer(idx.get('B04K'+ch+'V'+v,[]),'bezae')
        s1,si=nomina_layer(sidx.get(k,[]),'sinai')
        rows.append({'order':order,'locus':'John '+k,
          'v091':compare(b0['words'],s0['words']),
          'v10_nomina':compare(b1,s1),
          'controlled_expansions':len(bi)+len(si)})
    counts=lambda key:dict(Counter(r[key]['status'] for r in rows))
    return {'status':'paired_same_sample','sample_n':len(draw),'profile':'v0.9.1_exclusions_vs_v0.10_controlled_nomina',
      'baseline_counts':counts('v091'),'v10_counts':counts('v10_nomina'),
      'inventory':[{'witness':k[0],'diplomatic_form':k[1],'decision':k[2],'occurrences':n,'sample_loci':sorted(contexts[k])} for k,n in sorted(inventory.items())],
      'rows':rows,'semantic':'unreviewed','diplomatic':'unreviewed',
      'note':'Controlled expansions affect lexical comparison only; encoded forms and v0.9.1 diplomatic eligibility are retained separately.'}

def review_record_is_valid(record):
    """Reject self-assignment and unsupported independent-review claims."""
    a=record.get('reader_1',{});b=record.get('reader_2',{});adj=record.get('adjudication',{})
    if record.get('independent_review_confirmed'):
        if not a.get('reviewer_id_private') or not b.get('reviewer_id_private'):return False
        if a['reviewer_id_private']==b['reviewer_id_private']:return False
        if b['reviewer_id_private'] in {record.get('author_id_private'),record.get('primary_reader_id_private')}:return False
        if b.get('human_attestation') is not True or not b.get('reviewed_at_utc'):return False
        if not re.fullmatch(r'[0-9a-f]{64}',b.get('signature_sha256','')):return False
        if adj.get('status') not in {'adjudication_pending','adjudicated','closed'}:return False
    return True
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
        by_id={}
        for c in canvases:
            cid=str(c.get('@id') or c.get('id'));existing=by_id.get(cid)
            if existing is None or (not existing.get('label') and c.get('label')):by_id[cid]=c
        mapped=[]
        for target in r['targets']:
            for marker in target.get('verse_markers',[]):
                xml_id=marker.get('xml_id') or ''
                m=re.search(r'\.P(\d+)\.',xml_id)
                if not m:continue
                canvas_id='https://digi.vatlib.it/iiif/MSS_Vat.gr.1209/canvas/p'+m[1].zfill(4)
                canvas=by_id.get(canvas_id)
                mapped.append({'locus':marker.get('n'),'transcription_xml_id':xml_id,
                    'transcription_page_marker':'P'+m[1],'canvas_id':canvas_id,
                    'folio_label':canvas.get('label') if canvas else None,
                    'mapping_status':'linked_verified_manifest_canvas' if canvas else 'unresolved_canvas_id'})
        r['iiif']={**receipt(b,VATICAN_IIIF,'manifest'),'identity_label':j.get('label'),'canvas_count':len(canvases),'status':'manifest_retrieved','locus_mapping':'partial' if mapped else 'pending','mappings':mapped,'link_identity_checked':j.get('label')=='Vat.gr.1209','image_retrieved':False,'visual_review':False}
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
    good=ET.fromstring('<w lemma="strong:G2316" corresp="θεός"><abbr type="nomSac"><hi rend="overline">θϲ</hi></abbr></w>')
    assert ns_surface(good)==('θεός',{'status':'expanded_controlled','diplomatic_form':'θϲ','expansion':'θεός','lemma_id':'strong:G2316','corresp_checked':True})
    assert ns_surface(ET.fromstring('<w norm="θεός"><abbr type="nomSac"><hi rend="overline">θϲ</hi></abbr></w>'))[0] is None
    assert ns_surface(ET.fromstring('<w lemma="strong:G2316" corresp="θεός"><abbr type="nomSac">θϲ</abbr></w>'))[0] is None
    assert ns_surface(ET.fromstring('<w lemma="strong:G2316" corresp="θεός"><abbr type="num"><hi rend="overline">θϲ</hi></abbr></w>'))[0] is None
    assert ns_surface(ET.fromstring('<w lemma="strong:G2316" corresp="κύριος"><abbr type="nomSac"><hi rend="overline">θϲ</hi></abbr></w>'))[0] is None
    assert nomina_layer([ET.fromstring('<ab><w>⸆</w></ab>')],'sinai')[0] is None
    assert nomina_layer([ET.fromstring('<ab><w>α</w><gap/></ab>')],'sinai')[0] is None
    assert review_record_is_valid({'reader_1':{},'reader_2':{},'independent_review_confirmed':False})
    assert not review_record_is_valid({'primary_reader_id_private':'r1','author_id_private':'r1','reader_1':{'reviewer_id_private':'r1'},'reader_2':{'reviewer_id_private':'r1','human_attestation':True,'reviewed_at_utc':'2026-12-04','signature_sha256':'0'*64},'adjudication':{'status':'adjudicated'},'independent_review_confirmed':True})
    print('14 v0.10 philology self-tests passed')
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
    report['nomina_sacra']=paired_nomina_report(root,idx,ed,draw)
    return report
