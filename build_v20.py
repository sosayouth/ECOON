"""Build disabled source or a read-only diagnostic page with verified publishable config."""
import json,re,hashlib,base64,argparse
from pathlib import Path
root=Path(__file__).parent
p=argparse.ArgumentParser();p.add_argument('output',type=Path);p.add_argument('--config-from',type=Path);a=p.parse_args()
s=(root/'web/auth_check_v20.html').read_text()
connect="'none'"
if a.config_from:
 cfg=json.loads(re.search(r'const CONFIG=(\{[^\n]+?\});',a.config_from.read_text()).group(1))
 assert set(cfg)=={'enabled','url','key'} and cfg['enabled'] is True
 assert re.fullmatch(r'https://[a-z0-9]+\.supabase\.co',cfg['url']) and re.fullmatch(r'sb_publishable_[A-Za-z0-9_-]+',cfg['key'])
 s=s.replace("const CONFIG={enabled:false,url:'',key:''};",'const CONFIG='+json.dumps(cfg,separators=(',',':'))+';')
 connect=cfg['url']
script=re.search(r'<script>(.*?)</script>',s,re.S).group(1)
h=base64.b64encode(hashlib.sha256(script.encode()).digest()).decode()
csp='<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; script-src \'sha256-'+h+'\'; style-src \'unsafe-inline\'; connect-src '+connect+'; base-uri \'none\'; form-action \'none\'; object-src \'none\'">'
a.output.write_text(s.replace('<!-- CSP_V20 -->',csp))
