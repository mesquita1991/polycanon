#!/usr/bin/env python3
"""Persist previously verified Bezae bytes; never replace a mismatching revision."""
import hashlib,json,pathlib,subprocess,tempfile
root=pathlib.Path(__file__).resolve().parent
m=json.loads((root/'results/bezae_acquisition_v061.json').read_text())
dest=root/'corpora/originals/bezae'; dest.mkdir(parents=True,exist_ok=True)
with tempfile.TemporaryDirectory() as d:
 subprocess.run(['git','clone','--no-checkout',m['repository']+'.git',d],check=True)
 def git(*a):return subprocess.check_output(['git','-C',d,*a])
 data={}
 for r in m['files']:
  b=git('cat-file','blob',r['git_blob_sha1'])
  if len(b)!=r['bytes'] or hashlib.sha256(b).hexdigest()!=r['sha256']:
   raise ValueError('SHA-256 or length mismatch: '+r['path'])
  if hashlib.sha1(b'blob '+str(len(b)).encode()+b'\0'+b).hexdigest()!=r['git_blob_sha1']:
   raise ValueError('Git SHA-1 mismatch: '+r['path'])
  data[r['path']]=b
 for name,sha in [('README.md','63b1bcbd43cb31771bfb7103bb4582371835ddf1'),('license.md','33d89a7115f0029a136a70a49757e292078ef08f')]:
  data[name]=git('cat-file','blob',sha)
 for name,b in data.items(): (dest/name).write_bytes(b)
 report={'persisted':True,'files':[{'name':n,'bytes':len(b),'sha256':hashlib.sha256(b).hexdigest()} for n,b in data.items()]}
 (root/'results/bezae_persistence.json').write_text(json.dumps(report,indent=2)+'\n')
