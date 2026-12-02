"""Project on-stop reference hook, separate from generic tool policy/dispatch."""
import json
from pathlib import Path
import re
from model import DeskError
from .journal import digest


class Verifier:
    def __init__(self,references,artifacts,require):
        self.references=Path(references);self.artifacts=Path(artifacts);self.require=require

    def run(self):
        source=json.loads(self.references.read_text(encoding='utf-8'))
        ids={r['id'] for r in source['orders']}
        paths=sorted(self.artifacts.glob('draft-*.json'))
        if self.require and not paths:raise DeskError('Verification failed: required draft artifact is missing.')
        if len(paths)>100:raise DeskError('Verification artifact count exceeded.')
        manifest=[]
        for path in paths:
            if path.is_symlink() or path.stat().st_size>65536:raise DeskError('Verification rejected linked/oversized draft.')
            raw=path.read_bytes();draft=json.loads(raw)
            if (not isinstance(draft,dict) or draft.get('order_id') not in ids or not isinstance(draft.get('body'),str)
                    or not draft['body'].strip()):raise DeskError('Draft must reference a real configured order.')
            mentioned=set(re.findall(r'\bMS-[0-9]+\b',draft['body']))
            if draft['order_id'] not in mentioned or not mentioned<=ids:
                raise DeskError('Draft body has missing or nonexistent order references.')
            manifest.append({'file':path.name,'sha256':digest(draft)})
        return {'passed':True,'artifacts':len(paths),'fingerprint':digest({'references':source,'manifest':manifest})}
