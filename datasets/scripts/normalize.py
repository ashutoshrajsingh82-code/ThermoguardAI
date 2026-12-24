"""Normalize only explicitly mapped columns; originals are retained alongside normalized fields."""
import argparse,json
from pathlib import Path
import pandas as pd
ROOT=Path(__file__).resolve().parents[1]
def main():
 p=argparse.ArgumentParser();p.add_argument('--dataset',required=True);p.add_argument('--file',required=True);p.add_argument('--mapping',required=True);a=p.parse_args()
 source=ROOT/a.file; spec=json.loads((ROOT/a.mapping).read_text(encoding='utf-8')); df=pd.read_csv(source)
 out=pd.DataFrame({'source_dataset':a.dataset,'provenance_label':spec['provenance_label']},index=df.index)
 for m in spec['mappings']:
  src=m['original_column']
  if src not in df: continue
  out[src]=df[src];out[m['normalized_column']]=pd.to_numeric(df[src],errors='coerce')*m.get('scale',1)+m.get('offset',0)
  out[f'{m["normalized_column"]}__source_column']=src;out[f'{m["normalized_column"]}__source_unit']=m.get('original_unit','unknown');out[f'{m["normalized_column"]}__unit']=m['normalized_unit']
 out['timestamp_utc']=pd.to_datetime(df[spec['timestamp_column']],errors='coerce',utc=True) if spec.get('timestamp_column') in df else pd.NaT
 dest=ROOT/'normalized'/a.dataset;dest.mkdir(parents=True,exist_ok=True);path=dest/(source.stem+'_normalized.csv');out.to_csv(path,index=False);print(path)
if __name__=='__main__':main()
