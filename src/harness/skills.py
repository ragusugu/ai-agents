"""Dynamic folder skills: description at discovery, body/script only on demand."""
import hashlib
from pathlib import Path
import re

from context_engineering.artifacts import encode, atomic_write
from model import DeskError
from .journal import digest


class Skills:
    def __init__(self,root):
        self.root=Path(root).resolve();self.loaded={}

    def discover(self):
        found={}
        if not self.root.is_dir():return found
        for folder in sorted(self.root.iterdir()):
            file=folder/'SKILL.md';script=folder/'scripts/run.py'
            if not file.is_file() or not script.is_file():continue
            if any(p.is_symlink() or p.is_junction() for p in [folder,file,folder/'scripts',script]):
                raise DeskError('Runtime skill links are forbidden.')
            text=file.read_text(encoding='utf-8')
            if len(text.encode())>16384 or script.stat().st_size>16384:raise DeskError('Runtime skill size limit.')
            match=re.match(r'\A---\r?\nname: ([a-z0-9]+(?:-[a-z0-9]+)*)\r?\ndescription: ([^\r\n]{1,240})\r?\n---\r?\n',text)
            if not match or match[1]!=folder.name:raise DeskError('Runtime skill needs matching name and one-line description.')
            found[folder.name]={'description':match[2], 'body':text[match.end():], 'script':script,
                'sha256':digest({'body':text,'script_sha256':hashlib.sha256(script.read_bytes()).hexdigest()})}
        return found

    def descriptions(self):
        return '\n'.join(name+': '+v['description'] for name,v in self.discover().items())

    def load(self,name):
        item=self.discover().get(name)
        if item is None:raise DeskError('Skill no longer available.')
        self.loaded[name]=item['sha256']
        return {'name':name,'body':item['body'],'sha256':item['sha256']}

    def run(self,name,arguments,sandbox):
        item=self.discover().get(name)
        if item is None or self.loaded.get(name)!=item['sha256']:
            raise DeskError('Load the current skill before running; deleted/changed skills cannot execute.')
        if not isinstance(arguments,dict) or len(encode(arguments))>8192:raise DeskError('Bounded skill JSON arguments required.')
        path=sandbox.work/'request.json'
        if path.is_symlink():raise DeskError('Skill request file cannot be a link.')
        atomic_write(path,encode(arguments))
        return sandbox.execute(item['script'].read_text(encoding='utf-8'))
