"""Local-only monthly entry / Excel preview. No network or database integration."""
import base64, calendar, csv, hashlib, io, json, zipfile
from pathlib import Path
from server import FIELDS, KINDS, normalize
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font, PatternFill, Alignment
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation

LIMIT=2_000_000
LABEL={'electric':'전기','gas':'도시가스','water':'수도'}

def check_rows(records):
    if not 1<=len(records)<=12: raise ValueError('1~12개월씩 입력하세요.')
    result=[]; seen=set()
    for i, record in records:
        try:
            r=normalize(record); y,m=r['year'],r['month']; key=(y,m)
            if key in seen: raise ValueError('중복 월')
            seen.add(key)
            if r['youth'] is not None and r['visits'] is not None and r['youth']>r['visits']: raise ValueError('청소년 이용 인원이 총 이용 인원을 초과합니다.')
            if any(r[x] is not None and r[x]>calendar.monthrange(y,m)[1] for x in ('scheduled_days','actual_days')): raise ValueError('해당 월의 달력 일수를 초과합니다.')
            warnings=[]; utility={}
            for k in KINDS:
                u=r[k]; a,q,t=u['amount'],u['quantity'],u['official_tariff']
                if q is not None and a is None: raise ValueError(f'{LABEL[k]} 사용량에는 고지금액이 필요합니다.')
                if a is None: warnings.append(f'{LABEL[k]} 고지금액 미입력')
                elif q is None: warnings.append(f'{LABEL[k]} 사용량 미입력')
                elif q==0 and a>0: warnings.append(f'{LABEL[k]} 사용량 0 / 요금 발생: 기본요금 등 확인')
                if t is None and a is not None: warnings.append(f'{LABEL[k]} 고지 단가 미입력')
                utility[k]={'amount':a,'quantity':q,'tariff':t}
            for k,label in [('visits','이용 인원'),('actual_days','실제 운영일')]:
                if r[k] is None: warnings.append(label+' 미입력')
            if utility['gas']['quantity'] is not None: warnings.append('도시가스 고지서 사용량 단위 확인 필요')
            amounts=[utility[k]['amount'] for k in KINDS]
            result.append({'payload':{'year':y,'month':m,**{k:r[k] for k in FIELDS[-4:]},'utility':utility},'expected_revision':None,'warnings':warnings,'known_amount':sum(x for x in amounts if x is not None),'complete_bill':all(x is not None for x in amounts)})
        except (ValueError,TypeError,OverflowError) as e: raise ValueError(f'{i}행: {e}') from e
    return sorted(result,key=lambda x:(x['payload']['year'],x['payload']['month']))

def read_input(name,raw):
    if len(raw)>LIMIT: raise ValueError('2MB 이하 파일을 선택하세요.')
    if name.lower().endswith('.xlsx'):
        try:
            with zipfile.ZipFile(io.BytesIO(raw)) as z:
                if len(z.infolist())>200 or sum(x.file_size for x in z.infolist())>20_000_000: raise ValueError('압축 해제 크기 초과')
            wb=load_workbook(io.BytesIO(raw),read_only=True,data_only=False,keep_links=False)
            try:
                ws=wb['월별입력'] if '월별입력' in wb.sheetnames else wb.active
                if ws.max_column is None or ws.max_row is None or ws.max_column>len(FIELDS) or ws.max_row>501: raise ValueError('열 또는 행 수 초과')
                rows=list(ws.values)
            finally: wb.close()
        except ValueError: raise
        except Exception as e: raise ValueError('정상적인 XLSX 파일이 아닙니다.') from e
    elif name.lower().endswith('.csv'):
        try:
            try: s=raw.decode('utf-8-sig')
            except UnicodeDecodeError: s=raw.decode('cp949')
            rows=list(csv.reader(io.StringIO(s),strict=True))
        except (UnicodeError,csv.Error) as e: raise ValueError('CSV 형식 오류') from e
    else: raise ValueError('XLSX 또는 CSV 파일만 가능')
    if not rows or list(rows[0])!=FIELDS: raise ValueError('공식 양식의 열 이름과 순서를 확인하세요.')
    data=[]
    for i,row in enumerate(rows[1:],2):
        if all(x is None or str(x).strip()=='' for x in row):continue
        if len(row)!=len(FIELDS):raise ValueError(f'{i}행 열 개수 오류')
        data.append((i,dict(zip(FIELDS,row))))
    return check_rows(data)

def preview(rows):
    batch=[{'payload':r['payload'],'expected_revision':None} for r in rows]
    blob=json.dumps(batch,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()
    return {'rows':rows,'count':len(rows),'known_amount':sum(r['known_amount'] for r in rows),'complete_months':sum(r['complete_bill'] for r in rows),'batch':batch,'sha256':hashlib.sha256(blob).hexdigest()}

def template():
    wb=Workbook();ws=wb.active;ws.title='월별입력';ws.append(FIELDS);ws.freeze_panes='C2'
    labels=['연도','월','전기 사용량(kWh)','전기 고지단가','전기 고지금액(원)','가스 사용량(고지 단위)','가스 고지단가','가스 고지금액(원)','수도 사용량(m³)','수도 고지단가','수도 고지금액(원)','총 이용 인원','청소년 이용 인원','계획 운영일','실제 운영일']
    for j,c in enumerate(ws[1],1):
        c.font=Font(color='FFFFFF',bold=True);c.fill=PatternFill('solid',fgColor='176963');ws.column_dimensions[get_column_letter(j)].width=23
    ws.auto_filter.ref='A1:O13'
    for col,minimum,maximum in [('A',2027,2100),('B',1,12),('N',0,31),('O',0,31)]:
        v=DataValidation(type='whole',operator='between',formula1=str(minimum),formula2=str(maximum),allow_blank=True,showErrorMessage=True);v.error='허용 범위를 확인하세요.';ws.add_data_validation(v);v.add(f'{col}2:{col}13')
    guide=wb.create_sheet('작성안내');guide.append(['필드명','설명']);
    for a,b in zip(FIELDS,labels):guide.append([a,b])
    for line in ['한 행에 한 달씩, 2027년 이후 신규 월만 입력합니다.','모르는 값은 공란, 실제 0인 값만 0으로 입력합니다.','금액은 원 단위 정수, 공식 단가는 고지서 기준입니다.','가스 사용량 단위는 원본 고지서를 확인하고 임의 환산하지 않습니다.','수식 대신 계산된 값을 입력하며 최대 12개월까지 가능합니다.','이 양식은 검증용이며 운영 서버에 자동 등록되지 않습니다.']:guide.append(['주의',line])
    guide.column_dimensions['A'].width=28;guide.column_dimensions['B'].width=90
    b=io.BytesIO();wb.save(b);wb.close();return b.getvalue()

if __name__=='__main__':
    import argparse
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('input',type=Path);a=p.parse_args();print(json.dumps(preview(read_input(a.input.name,a.input.read_bytes())),ensure_ascii=False,indent=2))
