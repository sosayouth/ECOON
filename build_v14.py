"""Generate a private, offline snapshot using the original inventory. Never commit output."""
from pathlib import Path
import json,re,hashlib,base64,sys
root=Path(__file__).parent
def build():
    template=(root/'web/assets_v14.html').read_text()
    data=json.loads((root/'data.json').read_text())['equipment']
    payload=json.dumps(data,ensure_ascii=False,separators=(',',':')).replace('<','\\u003c')
    html=template.replace('const PRIVATE_SOURCE=null;','const PRIVATE_SOURCE='+payload+';',1)
    script=re.search(r'<script>(.*?)</script>',html,re.S).group(1)
    digest=base64.b64encode(hashlib.sha256(script.encode()).digest()).decode()
    return html.replace("script-src 'unsafe-inline'","script-src 'sha256-"+digest+"'",1)
if __name__=='__main__':
    Path(sys.argv[1]).write_text(build())
