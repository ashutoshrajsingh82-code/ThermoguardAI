"""Audit raw dataset files from both legacy and manual locations; ZIP CSVs are read in memory."""
import argparse,csv,hashlib,json,zipfile,io
from datetime import datetime,timezone
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
ALIASES={'zenodo_ies':'zenodo_ies','boiler_2025':'scidata_boiler','openml_boiler':'openml_41170','slide':'slide','lbl_boiler':'lbnl_boiler','hotmaps':'hotmaps','uci_steel':'uci_steel'}
TABLE={'.csv','.tsv','.txt','.xlsx','.xls'}
def audit_frame(df):
 import pandas as pd
 o={'rows':len(df),'columns':len(df.columns),'column_names':[str(c) for c in df.columns],'dtypes':{str(c):str(df[c].dtype) for c in df.columns},'missing_values':{str(c):int(df[c].isna().sum()) for c in df.columns},'missing_pct':{str(c):float(df[c].isna().mean()*100) for c in df.columns},'duplicate_records':int(df.duplicated().sum()),'unique_values':{str(c):int(df[c].nunique(dropna=True)) for c in df.columns},'sample_rows':json.loads(df.head(5).to_json(orient='records',date_format='iso')),'statistics':{},'timestamp_fields':[]}
 for c in df.columns:
  s=df[c]
  if pd.api.types.is_numeric_dtype(s):
   q1=s.quantile(.25);q3=s.quantile(.75);iqr=q3-q1;o['statistics'][str(c)]={'min':float(s.min()) if s.notna().any() else None,'mean':float(s.mean()) if s.notna().any() else None,'median':float(s.median()) if s.notna().any() else None,'max':float(s.max()) if s.notna().any() else None,'outlier_iqr_count':int(((s<q1-1.5*iqr)|(s>q3+1.5*iqr)).sum())}
  else:o['statistics'][str(c)]={'top_values':s.astype(str).value_counts().head(20).to_dict()}
  if any(k in str(c).lower() for k in ('time','date','timestamp')):
   # Parse each value without utc=True: naive source timestamps must stay naive.
   parsed=[]
   for value in s:
    try: parsed.append(pd.Timestamp(value) if pd.notna(value) else None)
    except (TypeError,ValueError,OverflowError): parsed.append(None)
   valid=[v for v in parsed if v is not None and not pd.isna(v)]
   tz_keys={str(v.tz) for v in valid if v.tz is not None}
   has_naive=any(v.tz is None for v in valid)
   timezone_status=('NAIVE_UNSPECIFIED' if not tz_keys else 'MIXED_AWARE_AND_NAIVE' if has_naive else 'MIXED_TIMEZONES' if len(tz_keys)>1 else 'SOURCE_TIMEZONE_AWARE')
   def coordinate(value): return value.timestamp() if value.tz is not None else value.value/1_000_000_000
   coords=[coordinate(v) for v in valid]
   diffs=sorted(coords)[1:]
   intervals=[round(b-a,9) for a,b in zip(sorted(coords),sorted(coords)[1:])]
   counts={str(k):int(v) for k,v in pd.Series(intervals,dtype='float64').value_counts().head(20).items()}
   ordered=[coordinate(v) for v in parsed if v is not None and not pd.isna(v)]
   chronological=all(b>=a for a,b in zip(ordered,ordered[1:]))
   start=min(valid,key=coordinate) if valid else None;end=max(valid,key=coordinate) if valid else None
   o['timestamp_fields'].append({'column':str(c),'start':start.isoformat() if start is not None else None,'end':end.isoformat() if end is not None else None,'valid_count':len(valid),'invalid_count':len(parsed)-len(valid),'duplicate_timestamps':len(coords)-len(set(coords)),'source_order_monotonic':chronological,'timezone_status':timezone_status,'source_timezone':next(iter(tz_keys)) if len(tz_keys)==1 and not has_naive else None,'median_sampling_seconds':float(pd.Series(intervals,dtype='float64').median()) if intervals else None,'sampling_interval_counts':counts})
 return o
def read_csv_bytes(data,name):
 import pandas as pd
 return audit_frame(pd.read_csv(io.BytesIO(data),sep='\t' if name.lower().endswith('.tsv') else None,engine='python'))
def inspect(path):
 ext=path.suffix.lower()
 if ext in ('.csv','.txt','.tsv'):
  import pandas as pd
  return [audit_frame(pd.read_csv(path,sep='\t' if ext=='.tsv' else None,engine='python'))]
 if ext in ('.xlsx','.xls'):
  if ext=='.xlsx':
   # Minimal OOXML reader keeps XLSX auditing available when openpyxl cannot be installed.
   import xml.etree.ElementTree as ET
   ns={'m':'http://schemas.openxmlformats.org/spreadsheetml/2006/main','r':'http://schemas.openxmlformats.org/officeDocument/2006/relationships'}
   with zipfile.ZipFile(path) as z:
    shared=[]
    if 'xl/sharedStrings.xml' in z.namelist():
     root=ET.fromstring(z.read('xl/sharedStrings.xml'));shared=[''.join(t.text or '' for t in si.findall('.//m:t',ns)) for si in root.findall('m:si',ns)]
    wb=ET.fromstring(z.read('xl/workbook.xml'));rels=ET.fromstring(z.read('xl/_rels/workbook.xml.rels'));relmap={x.attrib['Id']:x.attrib['Target'] for x in rels};result=[]
    for sh in wb.findall('m:sheets/m:sheet',ns):
     target=relmap[sh.attrib['{'+ns['r']+'}id']].lstrip('/');target=target if target.startswith('xl/') else 'xl/'+target
     sheet=ET.fromstring(z.read(target));rows=[]
     for row in sheet.findall('.//m:sheetData/m:row',ns):
      vals=[]
      for c in row.findall('m:c',ns):
       letters=''.join(x for x in c.attrib.get('r','') if x.isalpha());col=0
       for ch in letters:col=col*26+ord(ch.upper())-64
       while len(vals)<col:vals.append(None)
       v=c.find('m:v',ns);typ=c.attrib.get('t');value=v.text if v is not None else None
       if typ=='s' and value is not None:value=shared[int(value)]
       elif typ=='inlineStr':value=''.join(t.text or '' for t in c.findall('.//m:t',ns))
       elif value is not None and typ not in ('str','e'):
        try:value=float(value);value=int(value) if value.is_integer() else value
        except ValueError:pass
       vals[col-1]=value
      rows.append(vals)
     if rows:
      width=max(map(len,rows));rows=[r+[None]*(width-len(r)) for r in rows];header=[str(x) if x is not None else f'unnamed_{i+1}' for i,x in enumerate(rows[0])]
      import pandas as pd
      result.append({'sheet':sh.attrib.get('name'),**audit_frame(pd.DataFrame(rows[1:],columns=header))})
     else:result.append({'sheet':sh.attrib.get('name'),'rows':0,'columns':0,'column_names':[]})
    return result
  import pandas as pd
  return [audit_frame(pd.read_excel(path))]
 if ext=='.zip':
  out=[]
  with zipfile.ZipFile(path) as z:
   for i in z.infolist():
    item={'name':i.filename,'size_bytes':i.file_size,'crc':f'{i.CRC:08x}'}
    if i.is_dir():item['status']='directory'
    elif Path(i.filename).suffix.lower() in ('.csv','.tsv','.txt'):
     try:item['table']=read_csv_bytes(z.read(i),i.filename)
     except Exception as e:item['audit_error']=f'{type(e).__name__}: {e}'
    else:item['status']='integrity_entry_only'
    out.append(item)
  return out
def main():
 p=argparse.ArgumentParser();p.add_argument('--dataset',default='all');a=p.parse_args();roots=[ROOT/'datasets'/'raw',ROOT/'data'/'raw'];selected=[]
 for root in roots:
  if root.exists():selected += [(ALIASES.get(f.name,f.name),f) for f in root.iterdir() if f.is_dir()]
 if a.dataset!='all':selected=[x for x in selected if x[0]==a.dataset or x[1].name==a.dataset]
 reports=[]
 for ds,folder in selected:
  files=[]
  for f in folder.rglob('*'):
   if not f.is_file() or f.name in ('provenance.json','manual_import_manifest.json'):continue
   item={'file':str(f.relative_to(ROOT)),'name':f.name,'format':f.suffix.lower() or 'unknown','size_bytes':f.stat().st_size,'sha256':hashlib.sha256(f.read_bytes()).hexdigest()}
   if f.suffix.lower() in TABLE or f.suffix.lower()=='.zip':
    try:
     if f.suffix.lower()=='.zip':item['archive_entries']=inspect(f)
     else:item['tables']=inspect(f)
    except Exception as e:item['audit_error']=f'{type(e).__name__}: {e}'
   files.append(item)
  r={'dataset_id':ds,'raw_directory':str(folder.relative_to(ROOT)),'audited_at':datetime.now(timezone.utc).isoformat(),'file_count':len(files),'files':files,'status':'audited' if files else 'pending_no_files'};reports.append(r)
  out=ROOT/'datasets'/'audits'/f'{ds}.json';out.parent.mkdir(parents=True,exist_ok=True);out.write_text(json.dumps(r,indent=2,default=str),encoding='utf-8');print(ds,r['status'],len(files))
 (ROOT/'datasets'/'audits'/'dataset_inventory.json').write_text(json.dumps({'generated_at':datetime.now(timezone.utc).isoformat(),'datasets':reports},indent=2,default=str),encoding='utf-8')
if __name__=='__main__':main()
