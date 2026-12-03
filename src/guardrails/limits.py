"""Durable local principal/session rate, request, step and spend reservations."""
from contextlib import closing
from decimal import Decimal
from pathlib import Path
import sqlite3
import time
import uuid
from model import DeskError

class Limits:
    def __init__(self,path,*,per_minute=60,user_usd='10',session_usd='6',steps=240):
        self.path=Path(path);self.path.parent.mkdir(parents=True,exist_ok=True)
        self.per_minute=per_minute;self.user_usd=Decimal(user_usd);self.session_usd=Decimal(session_usd);self.steps=steps
        with closing(sqlite3.connect(self.path)) as db,db:db.execute('CREATE TABLE IF NOT EXISTS reservations(id TEXT PRIMARY KEY,user TEXT,session TEXT,at REAL,usd TEXT,state TEXT)')
    def reserve(self,user,session,usd='0.10'):
        amount=Decimal(usd)
        if not amount.is_finite() or amount<=0:raise DeskError('Invalid spend reservation.')
        with closing(sqlite3.connect(self.path,timeout=10)) as db,db:
            db.execute('BEGIN IMMEDIATE');rows=db.execute('SELECT user,session,at,usd FROM reservations').fetchall();now=time.time()
            own=[r for r in rows if r[0]==user];current=[r for r in own if r[1]==session]
            if len([r for r in own if r[2]>now-60])>=self.per_minute or len(current)>=self.steps or sum((Decimal(r[3]) for r in own),Decimal(0))+amount>self.user_usd or sum((Decimal(r[3]) for r in current),Decimal(0))+amount>self.session_usd:
                raise DeskError('Principal/session rate, step or spend limit exceeded.')
            identifier=uuid.uuid4().hex;db.execute('INSERT INTO reservations VALUES(?,?,?,?,?,?)',(identifier,user,session,now,str(amount),'held'));return identifier
    def settle(self,identifier,usd):
        amount=Decimal(usd)
        with closing(sqlite3.connect(self.path)) as db,db:
            row=db.execute('SELECT usd FROM reservations WHERE id=?',(identifier,)).fetchone()
            if not row or not amount.is_finite() or amount<0 or amount>Decimal(row[0]):raise DeskError('Uncertain/excess usage; reservation held.')
            db.execute("UPDATE reservations SET usd=?,state='settled' WHERE id=?",(str(amount),identifier))
