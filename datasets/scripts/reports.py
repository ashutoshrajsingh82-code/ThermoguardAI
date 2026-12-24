"""Generate evidence-bounded compatibility and mapping reports from registry and audits."""
import json
from datetime import datetime,timezone
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
TASKS=['steam_demand_forecasting','boiler_temperature_prediction','steam_pressure_prediction','anomaly_detection','fault_classification','sensor_drift_detection','heat_recovery_modelling']
# direct / supplementary / none are explicitly evidence based; no detected local artifact is assumed.
MATRIX={
 'zenodo_ies':['direct','none','direct','supplementary','none','none','none'],
 'scidata_boiler':['supplementary','direct','direct','direct','supplementary','supplementary','none'],
 'openml_41170':['direct','direct','direct','supplementary','none','none','none'],
 'slide':['none','supplementary','direct','direct','direct','direct','none'],
 'lbnl_boiler':['supplementary','supplementary','supplementary','direct','direct','direct','none'],
 'uci_steel':['supplementary','none','none','none','none','none','none'],
 'hotmaps':['supplementary','none','none','none','none','none','supplementary']}
def main():
 registry=json.loads((ROOT/'datasets/registry/datasets.json').read_text(encoding='utf-8'))['datasets']; audits={}
 for f in (ROOT/'datasets/audits').glob('*.json'):
  try:
   o=json.loads(f.read_text(encoding='utf-8'))
   if 'dataset_id' in o:audits[o['dataset_id']]=o
  except:pass
 compat={'generated_at':datetime.now(timezone.utc).isoformat(),'tasks':TASKS,'classification':{'direct':'source includes compatible measurement/labels in principle; verify local audit and semantics','supplementary':'context or partial variables only; not standalone target evidence','none':'no substantiated support'},'datasets':[]}
 for d in registry:
  ident={'scidata_boiler':'scidata_boiler'}.get(d['id'],d['id']);a=audits.get(ident,{});status='audited' if a.get('file_count',0)>0 else 'pending_no_local_files'
  compat['datasets'].append({'id':d['id'],'name':d['name'],'origin':d['origin'],'local_status':status,'support':dict(zip(TASKS,MATRIX.get(d['id'],['none']*7))),'limitations':d['notes']})
 out=ROOT/'datasets'/'audits'/'compatibility_matrix.json';out.write_text(json.dumps(compat,indent=2),encoding='utf-8')
 mappings=[]
 for d in registry:
  mappings.append({'dataset_id':d['id'],'status':'pending_source_files_and_unit_documentation','verified_mappings':[],'reason':'No source measurement and/or authoritative unit documentation available locally; no units inferred from column names.'})
 (ROOT/'datasets'/'mappings'/'mapping_report.json').write_text(json.dumps({'generated_at':datetime.now(timezone.utc).isoformat(),'datasets':mappings},indent=2),encoding='utf-8')
 print(out)
if __name__=='__main__':main()
