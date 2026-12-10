"""Scheduled public-data snapshot collector. Never erases last valid observations."""
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
import io, json, requests, pandas as pd, yaml

ROOT=Path(__file__).resolve().parent
DATA=ROOT/'data'
SNAP=DATA/'public_data.csv'
PORT=DATA/'port_trade.csv'
STATUS=DATA/'refresh_status.json'
FRED='https://fred.stlouisfed.org/graph/fredgraph.csv?id={}'
BASE_SERIES=['USINFO','USFIRE','USPBS','CPIAUCSL','CPILFESL','M2SL']

def read_csv(path,cols):
    if not path.exists():return pd.DataFrame(columns=cols)
    try:return pd.read_csv(path)
    except Exception:return pd.DataFrame(columns=cols)

def fetch_fred(series):
    response=requests.get(FRED.format(series),timeout=22)
    response.raise_for_status()
    x=pd.read_csv(io.StringIO(response.text))
    if len(x.columns)!=2:raise ValueError(f'Unexpected FRED response: {series}')
    x.columns=['date','value']
    x['date']=pd.to_datetime(x.date,errors='coerce')
    x['value']=pd.to_numeric(x.value,errors='coerce')
    x=x.dropna().sort_values('date')
    if x.empty:raise ValueError(f'Empty FRED series: {series}')
    x=x[x.date>=pd.Timestamp('2017-01-01')]
    x['series']=series
    return x[['series','date','value']]

def collect_fred():
    metrics=yaml.safe_load((ROOT/'config/metrics.yml').read_text())['metrics']
    series=sorted(set(BASE_SERIES+[m['series'] for m in metrics if m['source']=='fred']))
    prior=read_csv(SNAP,['series','date','value'])
    frames=[prior]; errors={}; success=[]
    with ThreadPoolExecutor(max_workers=8) as pool:
        jobs={pool.submit(fetch_fred,s):s for s in series}
        for future in as_completed(jobs):
            s=jobs[future]
            try:frames.append(future.result());success.append(s)
            except Exception as e:errors[s]=str(e)[:200]
    combined=pd.concat(frames,ignore_index=True)
    combined['date']=pd.to_datetime(combined.date,errors='coerce')
    combined['value']=pd.to_numeric(combined.value,errors='coerce')
    combined=combined.dropna(subset=['series','date','value'])
    combined=combined.drop_duplicates(['series','date'],keep='last').sort_values(['series','date'])
    DATA.mkdir(parents=True,exist_ok=True)
    combined.assign(date=combined.date.dt.strftime('%Y-%m-%d')).to_csv(SNAP,index=False,columns=['series','date','value'])
    return {'success':len(success),'requested':len(series),'errors':errors,'rows':len(combined)}

def collect_ports():
    # Reuse existing connector, run only in GitHub Actions (never during Streamlit startup).
    from connectors.bts import monthly_port_trade
    import os
    key=os.environ.get('CENSUS_API_KEY','')
    if not key:return {'status':'skipped','reason':'CENSUS_API_KEY secret not set'}
    try:
        x=monthly_port_trade(api_key=key,months=15)
        required={'date','port','container_value','container_weight','vessel_weight','general_import_value'}
        if x.empty or not required.issubset(x.columns):raise ValueError('Invalid port data schema')
        x['date']=pd.to_datetime(x.date).dt.strftime('%Y-%m-%d')
        x.to_csv(PORT,index=False,columns=['date','port','container_value','container_weight','vessel_weight','general_import_value'])
        return {'status':'ok','rows':len(x)}
    except Exception as e:return {'status':'failed, retained prior data','error':str(e)[:250]}

if __name__=='__main__':
    results={'utc':datetime.now(timezone.utc).isoformat()}
    results['fred']=collect_fred()
    results['ports']=collect_ports()
    STATUS.write_text(json.dumps(results,indent=2))
    print(json.dumps(results,indent=2))
    if results['fred']['success']==0 and results['fred']['rows']==0:raise SystemExit('No usable public data available')
