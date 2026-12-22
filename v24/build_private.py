"""Generate local internal preview only from caller-provided data; never publish output. No DB/network."""
import argparse,json,re,hashlib,base64,datetime,calendar
from pathlib import Path
from collections import Counter
import openpyxl
ROOT=Path(__file__).parent
def number(x):
    return x if type(x) in (int,float) and x>=0 else None
def extract(private,base):
    pre=json.loads((base/'data.json').read_text())
    p=private/'utilities_1216.xlsx'
    w=openpyxl.load_workbook(p,read_only=False,data_only=True);s=w.worksheets[0]
    rows=pre['monthly']
    diff=[]
    for r in rows:
        c=2+3*(r['year']-2018)
        for key,start in [('electric',16),('gas',33),('water',50)]:
            a,q=(number(s.cell(start+r['month']-1,c+i).value) for i in [0,1])
            old=r[key];v={'amount':a,'quantity':q,'effective_rate':a/q if a is not None and q is not None and q>0 else None}
            if a!=old['amount'] or q!=old['quantity']:diff.append({'year':r['year'],'month':r['month'],'kind':key,'before':old['amount'],'after':a})
            r[key]=v
    for col,k in [(3,'electric'),(4,'gas'),(5,'water')]:
        assert sum((r[k]['amount'] or 0) for r in rows if r['year']==2026)==s.cell(col,26).value
    h=openpyxl.load_workbook(private/'hvac.xlsx',data_only=True,read_only=False)
    assets=[]
    def get(sheet,c,header,first,id,group=False):
        vals=[sheet.cell(header+i,c).value for i in range(7)]
        logs=[]
        for r in range(first,sheet.max_row+1):
            d,desc=sheet.cell(r,1).value,sheet.cell(r,c).value
            if desc is None:continue
            logs.append({'date':str(d or '일자 미확인'),'text':str(desc),'source':f'{sheet.title}!{sheet.cell(r,c).coordinate}'})
        return dict(id=id,model=str(vals[0]),floor=str(vals[1]),connections=str(vals[2]),spaces=str(vals[3]),hours=number(vals[4]),oil=number(vals[5]),status=str(vals[6] or ''),logs=logs,group=group)
    for i in range(1,11):assets.append(get(h['GHP'],i+1,2,9,f'GHP-{i}' if i<=9 else 'EHP-10'))
    assets.append(get(h['GHP'],12,2,9,'체육관 통합기록',True))
    for i in [1,2]:assets.append(get(h['체육관'],i+1,1,8,f'체육관 EHP-{i}'))
    # Duplicate amounts on same date may refer to a joint contract. No automatic apportionment or aggregate cost.
    pattern=re.compile(r'(?<![\d,])(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?(?=천원)')
    candidates=[]
    for a in assets:
        for l in a['logs']:
            match=pattern.findall(l['text'])
            if len(match)==1:
                l['candidate_cost']=int(round(float(match[0].replace(',',''))*1000));candidates.append((l['date'],l['candidate_cost']))
            else:l['candidate_cost']=None
    count=Counter(candidates)
    for a in assets:
        for l in a['logs']:
            l['shared_cost_possible']=l['candidate_cost'] is not None and count[(l['date'],l['candidate_cost'])]>1
    solar=json.loads((private/'solar_2026_source_extract.json').read_text())
    validate_solar(solar)
    return {'mode':'private','plan_url':(private/'plan_url.txt').read_text().strip(),'rows':rows,'assets':assets,'solar':solar,'changes':diff,'source_hash':hashlib.sha256(p.read_bytes()).hexdigest(),'source_files':json.loads((private/'source_files.json').read_text())}
def validate_solar(rows):
    dates=set()
    for r in rows:
        date=datetime.date.fromisoformat(r['date']);assert date not in dates;dates.add(date)
        assert type(r['measured']) is bool and len(r['inverters'])==3 and all(number(v) is not None for v in r['inverters'])
        assert number(r['value']) is not None and abs(sum(r['inverters'])-r['value'])<.01
def fixture():
    # Explicitly synthetic; never references the private source.
    return {'mode':'synthetic','rows':[{'year':2026,'month':1,'electric':{'amount':100000,'quantity':500},'gas':{'amount':20000,'quantity':None},'water':{'amount':None,'quantity':None},'visits':50}], 'assets':[{'id':'EX-1','model':'가상','floor':'예시','connections':'예시','spaces':'예시','hours':10,'oil':None,'status':'','logs':[],'group':False}], 'solar':[{'date':'2026-01-01','inverters':[1,2,3],'value':6,'measured':True,'status':'실제값'},{'date':'2026-01-02','inverters':[2,2,2],'value':6,'measured':False,'status':'추정치'}],'changes':[],'source_hash':'synthetic','source_files':['가상 테스트']}
def build(d):
    t=(ROOT/'private.template.html').read_text()
    enc=json.dumps(d,ensure_ascii=False,allow_nan=False).replace('<','\\u003c').replace('>','\\u003e').replace('&','\\u0026')
    html=t.replace('__PAYLOAD__',enc)
    script=re.search(r'<script>(.*?)</script>',html,re.S)[1]
    return html.replace('__HASH__',base64.b64encode(hashlib.sha256(script.encode()).digest()).decode())
if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('out',type=Path);ap.add_argument('--private',type=Path);ap.add_argument('--base',type=Path);a=ap.parse_args()
    d=extract(a.private,a.base) if a.private and a.base else fixture()
    a.out.write_text(build(d))
    print('built',d['mode'],len(d['rows']),len(d['assets']),len(d['solar']),len(d['changes']))
