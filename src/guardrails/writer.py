"""Local writer capability: an outbox and message authority, no read/model client."""
from agent_loop.drafting import DraftInput,write_draft
from .policy import outgoing

class LocalWriter:
    def __init__(self,outbox,authority):self.outbox=outbox;self.authority=authority
    def publish(self,*,to,subject,body):
        outgoing(self.authority,to,body)
        return write_draft(self.outbox,DraftInput(to=to,subject=subject,body=body))
