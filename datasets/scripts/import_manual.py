"""Import manually downloaded originals into canonical data/raw folders without replacement."""
import argparse,hashlib,json,shutil
from datetime import datetime,timezone
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
ALIASES={'zenodo_ies':'zenodo_ies','scidata_boiler':'boiler_2025','openml_41170':'openml_boiler','slide':'slide','lbnl_boiler':'lbl_boiler','hotmaps':'hotmaps','uci_steel':'uci_steel'}
def sha(p):
 h=hashlib.sha256()
 with p.open('rb') as f:
  for block in iter(lambda:f.read(1024*1024),b''):h.update(block)
 return h.hexdigest()
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--dataset',required=True,choices=sorted(ALIASES));p.add_argument('--source-dir',required=True,help='Folder containing manually downloaded original files');a=p.parse_args()
 src=Path(a.source_dir).resolve();dest=ROOT/'data'/'raw'/ALIASES[a.dataset];dest.mkdir(parents=True,exist_ok=True)
 files=[x for x in src.rglob('*') if x.is_file() and x.name!='manual_import_manifest.json']
 if not files:p.error(f'No files found under {src}')
 manifest=[]
 for f in files:
  target=dest/f.name
  if target.exists():
   if sha(target)==sha(f):status='already_present_identical'
   else:status='conflict_not_overwritten'
  else:shutil.copy2(f,target);status='imported'
  manifest.append({'source_path':str(f),'target_path':str(target.relative_to(ROOT)),'status':status,'size_bytes':f.stat().st_size,'sha256':sha(f),'imported_at':datetime.now(timezone.utc).isoformat()})
 mp=dest/'manual_import_manifest.json'
 if mp.exists():
  old=json.loads(mp.read_text(encoding='utf-8'));manifest=old.get('files',[])+manifest
 mp.write_text(json.dumps({'dataset_id':a.dataset,'canonical_raw_directory':str(dest.relative_to(ROOT)),'files':manifest},indent=2),encoding='utf-8')
 for x in manifest[-len(files):]:print(x['status'],x['target_path'],x['sha256'])
if __name__=='__main__':main()
