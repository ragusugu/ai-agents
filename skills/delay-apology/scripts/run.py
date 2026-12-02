"""Execute only inside the C10 sandbox, with request.json in /work."""
import json
from pathlib import Path
import re

request=json.loads(Path('request.json').read_text(encoding='utf-8'))
if set(request)!={'order_id','recipient','body'} or not re.fullmatch(r'MS-[0-9]+',request['order_id']):
    raise ValueError('Provide order_id, recipient and body only.')
if (not isinstance(request['body'],str) or request['order_id'] not in request['body']
        or not 1<=len(request['body'])<=4000 or not isinstance(request['recipient'],str)
        or not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+',request['recipient'])):
    raise ValueError('A bounded body with exact order ID and recipient is required.')
draft={**request,'delivery':'local draft only; not sent'}
Path('draft-apology.json').write_text(json.dumps(draft,ensure_ascii=False),encoding='utf-8')
print(json.dumps({'draft':'draft-apology.json','order_id':request['order_id'],'sent':False}))
