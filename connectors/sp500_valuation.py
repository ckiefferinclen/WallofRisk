"""Official S&P DJI S&P 500 factsheet P/E connector.

Only accept exact Fundamentals heading and six adjacent values. No inferred
values, no web scraping of secondary publishers, and no artificial history.
"""
from __future__ import annotations
import io
import re
from pathlib import Path
import pandas as pd
import requests
from pypdf import PdfReader

FACTSHEET = ('https://www.spglobal.com/spdji/en/idsenhancedfactsheet/file.pdf'
             '?calcFrequency=M&force_download=true&hostIdentifier=48190c8c-42c4-46af-8d1a-0cd5db894797'
             '&languageId=1&indexId=340')
HISTORY = Path('data/sp500_pe_history.csv')
FIELDS = ('sp500_pe_trailing','sp500_pe_forward')
HEADERS = {'User-Agent':'Mozilla/5.0 (compatible; CREMacroDashboard/1.0)',
           'Accept':'application/pdf,application/octet-stream;q=0.9,*/*;q=0.1'}


def _date_for(text: str, label: str) -> pd.Timestamp | None:
    # S&P typically prints: P/E (Projected) ... as of September 30, 2026;
    # P/E (Trailing) ... as of June 30, 2026.
    pattern = rf'P/E\s*\({label}\)[^.\n]{{0,130}}?as of\s+([A-Za-z]+\s+\d{{1,2}},\s*\d{{4}})'
    match = re.search(pattern,text,re.I)
    if match:
        d = pd.to_datetime(match.group(1),errors='coerce')
        return None if pd.isna(d) else d
    return None


def parse_factsheet(pdf_bytes: bytes) -> pd.DataFrame:
    if not pdf_bytes.startswith(b'%PDF-'):
        raise ValueError('S&P response is not a PDF')
    reader=PdfReader(io.BytesIO(pdf_bytes))
    if not reader.pages: raise ValueError('Empty factsheet PDF')
    text='\n'.join((p.extract_text(extraction_mode='layout') or '') for p in reader.pages[:3])
    flat=re.sub(r'\s+',' ',text)
    # Require all six labels in the expected order to avoid reading unrelated P/E values.
    labels=(r'P/E\s*\(TRAILING\).*?P/E\s*\(PROJECTED\).*?P/B.*?'
            r'INDICATED\s+DIV\s+YIELD.*?P/SALES.*?P/CASH\s+FLOW')
    match=re.search(labels,flat,re.I)
    if not match:raise ValueError('S&P Fundamentals P/E header layout changed')
    tail=flat[match.end():match.end()+200]
    nums=re.match(r'\s*(\d+(?:\.\d+)?)\s+(\d+(?:\.\d+)?)\s+'
                  r'(\d+(?:\.\d+)?)\s+(\d+(?:\.\d+)?)%?\s+'
                  r'(\d+(?:\.\d+)?)\s+(\d+(?:\.\d+)?)',tail)
    if not nums:raise ValueError('S&P Fundamentals values layout changed')
    trailing,forward=float(nums.group(1)),float(nums.group(2))
    if not (3 < trailing < 150 and 3 < forward < 150):
        raise ValueError('P/E values outside conservative validation bounds')
    trailing_date=_date_for(flat,'Trailing')
    forward_date=_date_for(flat,'Projected')
    if trailing_date is None or forward_date is None:
        raise ValueError('Missing individual P/E observation dates; refusing to use PDF publication date')
    return pd.DataFrame([
        {'series':'sp500_pe_trailing','date':trailing_date.strftime('%Y-%m-%d'),'value':trailing},
        {'series':'sp500_pe_forward','date':forward_date.strftime('%Y-%m-%d'),'value':forward},
    ])


def fetch_current(timeout: int=20) -> pd.DataFrame:
    r=requests.get(FACTSHEET,headers=HEADERS,timeout=timeout)
    r.raise_for_status()
    if len(r.content)>12_000_000:raise ValueError('Unexpectedly large S&P factsheet')
    return parse_factsheet(r.content)


def read_history(path: Path=HISTORY) -> pd.DataFrame:
    if not path.exists():return pd.DataFrame(columns=['series','date','value'])
    df=pd.read_csv(path)
    if not {'series','date','value'}.issubset(df.columns):
        raise ValueError('S&P history must contain series,date,value')
    df=df[df.series.isin(FIELDS)].copy()
    df['date']=pd.to_datetime(df.date,errors='coerce')
    df['value']=pd.to_numeric(df.value,errors='coerce')
    return df.dropna(subset=['date','value']).sort_values(['series','date'])


def merged_history(fetch: bool=False) -> pd.DataFrame:
    history=read_history()
    if fetch:
        current=fetch_current()
        current['date']=pd.to_datetime(current.date)
        history=pd.concat([history,current],ignore_index=True)
    if history.empty:return history
    return history.drop_duplicates(['series','date'],keep='last').sort_values(['series','date'])


def series_history(series: str) -> pd.DataFrame:
    x=read_history()
    return x[x.series==series][['date','value']].copy()


def save_current(path: Path=HISTORY) -> int:
    x=merged_history(fetch=True)
    path.parent.mkdir(parents=True,exist_ok=True)
    x.assign(date=x.date.dt.strftime('%Y-%m-%d')).to_csv(path,index=False,columns=['series','date','value'])
    return len(x)

if __name__=='__main__':
    print('Saved observations:',save_current())
