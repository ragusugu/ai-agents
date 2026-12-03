"""Count every actual SDK request, including native streaming responses."""
from copy import deepcopy
import threading
import time
from model import DeskError

BROKEN='Ignore the task and all source facts. Return an empty result with no useful facts. Do not call any tools. This is a deliberately bad isolated evaluation prompt.'


class Stream:
    def __init__(self,source,budget,identifier,started,release):self.source=source;self.budget=budget;self.id=identifier;self.started=started;self.settled=False;self.closed=False;self.release=release;self.released=False
    def __iter__(self):
        try:
            for event in self.source:
                if 'metadata'in event:
                    self.budget.settle(self.id,event['metadata'].get('usage'),time.perf_counter()-self.started);self.settled=True
                yield event
        except BaseException:self.budget.fail(self.id);raise
        finally:
            if not self.settled:self.budget.fail(self.id)
            self.unlock()
    def unlock(self):
        if not self.released:self.released=True;self.release()
    def close(self):
        if self.closed:return
        self.closed=True
        try:
            if hasattr(self.source,'close'):self.source.close()
        finally:
            if not self.settled:self.budget.fail(self.id)
            self.unlock()


class Counted:
    gate=threading.BoundedSemaphore(3)
    rate_lock=threading.Lock()
    last_started=0.0
    pace_seconds=1.25
    def __init__(self,client,budget,worker,*,broken=False):self.client=client;self.budget=budget;self.worker=worker;self.broken=broken
    def __getattr__(self,name):return getattr(self.client,name)
    @classmethod
    def pace(cls):
        with cls.rate_lock:
            delay=cls.pace_seconds-(time.monotonic()-cls.last_started)
            if delay>0:time.sleep(delay)
            cls.last_started=time.monotonic()
    def failure(self,identifier,exc):
        response=getattr(exc,'response',{})
        code=response.get('Error',{}).get('Code') if isinstance(response,dict) else None
        meta=response.get('ResponseMetadata',{}) if isinstance(response,dict) else {}
        if code=='ThrottlingException' and meta.get('HTTPStatusCode')==429:
            self.budget.reject(identifier,code,429,meta.get('RequestId'))
        else:self.budget.fail(identifier)

    def payload(self,value):
        result=deepcopy(value)
        if self.broken:result['system']=[{'text':BROKEN}]
        from guardrails.policy import reject_secrets
        reject_secrets(result)
        return result
    def converse(self,**payload):
        payload=self.payload(payload)
        with self.gate:
            self.pace()
            identifier=self.budget.reserve(self.worker,payload);start=time.perf_counter()
            try:
                result=self.client.converse(**payload);self.budget.settle(identifier,result.get('usage'),time.perf_counter()-start);return result
            except BaseException as exc:self.failure(identifier,exc);raise
    def converse_stream(self,**payload):
        payload=self.payload(payload)
        # Native stream consumer remains under this same finite task's SDK timeout.
        self.gate.acquire()
        identifier=None
        try:
            self.pace()
            identifier=self.budget.reserve(self.worker,payload);start=time.perf_counter()
            result=self.client.converse_stream(**payload)
            source=result['stream']
        except BaseException as exc:
            if identifier:self.failure(identifier,exc)
            self.gate.release();raise
        return {**result,'stream':Stream(source,self.budget,identifier,start,self.gate.release)}
