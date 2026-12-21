"""Offline XLSX/CSV to V0.13 new-month staging payload; no network or DB writes."""
import base64
import calendar
import json
from pathlib import Path
from server import rows_from_upload, KINDS

def stage(name, raw):
    rows=rows_from_upload(name,base64.b64encode(raw).decode('ascii'))
    if len(rows)>12:
        raise ValueError('1~12개월씩 입력하세요.')
    out=[]
    for r in rows:
        y,m=r['year'],r['month']
        v,young,scheduled,actual=(r[x] for x in ('visits','youth','scheduled_days','actual_days'))
        if v is not None and young is not None and young>v:
            raise ValueError(f'{y}-{m}: 청소년 인원 초과')
        if any(x is not None and x>calendar.monthrange(y,m)[1] for x in (scheduled,actual)):
            raise ValueError(f'{y}-{m}: 운영일 초과')
        utility={}
        for k in KINDS:
            u=r[k]
            if u['quantity'] is not None and u['amount'] is None:
                raise ValueError(f'{y}-{m}: 사용량 기록에는 고지금액 필요 ({k})')
            utility[k]={a:u[b] for a,b in [('amount','amount'),('quantity','quantity'),('tariff','official_tariff')]}
        out.append({'payload':{'year':y,'month':m,'visits':v,'youth':young,'scheduled_days':scheduled,'actual_days':actual,'utility':utility},'expected_revision':None})
    return out

if __name__=='__main__':
    import argparse
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('input',type=Path);a=p.parse_args()
    print(json.dumps(stage(a.input.name,a.input.read_bytes()),ensure_ascii=False,indent=2))
