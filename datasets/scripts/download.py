"""Download registry artifacts; preserves existing originals and writes retrieval metadata/checksums."""
import argparse, hashlib, json, urllib.request, urllib.error
from datetime import datetime, timezone
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
def main():
 p=argparse.ArgumentParser();p.add_argument('--dataset',default='all');p.add_argument('--force',action='store_true');a=p.parse_args()
 reg=json.loads((ROOT/'registry/datasets.json').read_text(encoding='utf-8'))['datasets']; ids={d['id'] for d in reg}
 if a.dataset!='all' and a.dataset not in ids: p.error(f'unknown dataset {a.dataset}; available: {sorted(ids)}')
 for d in reg:
  if a.dataset!='all' and d['id']!=a.dataset: continue
  folder=ROOT/'raw'/d['id'];folder.mkdir(parents=True,exist_ok=True); results=[]
  for f in d.get('files',[]):
   item={**f,'retrieved_at':datetime.now(timezone.utc).isoformat(),'status':'pending'}
   if f.get('kind') in ('manual_portal','figshare_lookup','openml_metadata'):
    item['status']='metadata_only' if f.get('kind')!='manual_portal' else 'manual_action_required'
    item['message']='Resolve metadata/portal flow explicitly; no substituted data.';results.append(item);continue
   dest=folder/f['name']
   if dest.exists() and not a.force:
    item['status']='already_present';item['sha256']=hashlib.sha256(dest.read_bytes()).hexdigest();item['size_bytes']=dest.stat().st_size;results.append(item);continue
   try:
    req=urllib.request.Request(f['url'],headers={'User-Agent':'ThermoGuardDatasetPipeline/1.0 contact=dataset-maintainer'})
    with urllib.request.urlopen(req,timeout=60) as r:
     data=r.read(); dest.write_bytes(data);item['status']='downloaded';item['http_status']=r.status;item['content_type']=r.headers.get('Content-Type');item['size_bytes']=len(data);item['sha256']=hashlib.sha256(data).hexdigest()
   except Exception as e:item['status']='failed';item['message']=f'{type(e).__name__}: {e}'
   results.append(item)
  (folder/'provenance.json').write_text(json.dumps({'dataset_id':d['id'],'source_url':d['source_url'],'license':d['license'],'publication':d['publication'],'origin':d['origin'],'retrieval_date':datetime.now(timezone.utc).isoformat(),'files':results},indent=2),encoding='utf-8')
  print(d['id'],':',', '.join(x['name']+'='+x['status'] for x in results) or 'no direct artifacts registered')
if __name__=='__main__':main()
