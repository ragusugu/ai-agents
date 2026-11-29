"""One crash-safe inference budget shared by evaluation and actual Desk demos."""

from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import time
import uuid

from evaluate import BudgetClient, FOLDER, JUDGE_PROMPT, load_golden
from configuration import selected_account
from constants import ADVANCED_RAG_SYSTEM_PROMPT
from advanced_rag.rewriting import REWRITE_PROMPT
from naive_rag.vector_store import ingest_lock
from model import DeskError

ENDPOINT = "https://bedrock-runtime.us-east-1.amazonaws.com"


def validate_ledger_reference(report, path, *, require_existing=False):
    """A resume/demo cannot choose a fresh filename and reset the shared cap."""
    path=Path(path).resolve()
    expected=report.get("shared_ledger")
    if expected:
        if Path(expected).resolve()!=path or not path.is_file():
            raise DeskError("Use the existing shared ledger bound to the evaluation report; no replacement budget was created.")
    elif require_existing or report.get("provider_runs"):
        raise DeskError("The evaluation report has no shared ledger binding; do not migrate its request budget silently.")
    return path


def kimi_binding():
    account = selected_account()
    if (account.name, account.profile, account.region, account.model) != (
            "sugan", "default", "us-east-1", "us.moonshotai.kimi-k3.1"):
        raise DeskError("Approved Kimi validation requires the verified Sugan/default/us-east-1 task route.")
    golden = load_golden()
    return dict(authorization="user-approved-new-96-additional-requests-2026-11-29",
        cap=96, account=account.name, profile=account.profile, region=account.region,
        model=account.model, endpoint=ENDPOINT, max_output_tokens=1024,
        reasoning_effort="none", golden_sha256=hashlib.sha256((FOLDER/"golden_set.json").read_bytes()).hexdigest(),
        label_version=golden["label_version"], corpus=golden["frozen_corpus"],
        payload="frozen synthetic questions, constructed history, retrieved policy/catalog excerpts; planned CLI/chat/Break It prompts",
        prompts_sha256={name:hashlib.sha256(value.encode()).hexdigest() for name,value in
            (("answer",ADVANCED_RAG_SYSTEM_PROMPT),("rewrite",REWRITE_PROMPT),("judge",JUDGE_PROMPT))},
        historical_evidence="prior Claude ledger and unintended regression incident remain separate; no spending reset")


def strict_save(path, value):
    """Unlike a report, an authoritative budget must never use a stale fallback."""
    temporary = path.with_name(path.name+"."+uuid.uuid4().hex+".tmp")
    try:
        with temporary.open("x",encoding="utf-8") as stream:
            stream.write(json.dumps(value,ensure_ascii=False,indent=2)+"\n")
            stream.flush()
            os.fsync(stream.fileno())
        for attempt in range(10):
            try:
                temporary.replace(path)
                return
            except PermissionError:
                if attempt == 9:
                    raise
                time.sleep(.1*(attempt+1))
    finally:
        temporary.unlink(missing_ok=True)


class PersistedBudgetClient(BudgetClient):
    def __init__(self, path, binding, *, phase):
        self.path, self.binding, self.phase = Path(path), binding, phase
        self.path.parent.mkdir(parents=True,exist_ok=True)
        super().__init__(binding["cap"])
        self.after_change = None
        self.on_change = self._sync
        if (self.client.meta.endpoint_url != binding["endpoint"] or
                self.client.meta.config.retries.get("total_max_attempts") != 1):
            raise DeskError("Validation SDK endpoint/retry configuration does not match authorization.")
        with ingest_lock(self.path.parent/"budget-lock"):
            if self.path.exists():
                self._read()
            else:
                strict_save(self.path,dict(schema_version=1,binding=binding,requests=[]))

    def _read(self):
        value=json.loads(self.path.read_text(encoding="utf-8"))
        if value.get("schema_version") != 1 or value.get("binding") != self.binding:
            raise DeskError("Persisted validation binding changed; no inference was sent.")
        records=value.get("requests")
        if (not isinstance(records,list) or len(records)>self.cap or
                [r.get("sequence") for r in records] != list(range(1,len(records)+1))):
            raise DeskError("Invalid persisted validation request ledger.")
        return value

    def _sync(self):
        with ingest_lock(self.path.parent/"budget-lock"):
            ledger=self._read()
            for item in self.requests:
                position=item["sequence"]-1
                if ledger["requests"][position]["id"] != item["id"]:
                    raise DeskError("Validation ledger reservation changed.")
                ledger["requests"][position]=dict(item)
            strict_save(self.path,ledger)
        if self.after_change:
            self.after_change()

    def _call(self, method, **kwargs):
        limit=kwargs.get("inferenceConfig",{}).get("maxTokens")
        if (kwargs.get("modelId") != self.binding["model"] or
                not isinstance(limit,int) or isinstance(limit,bool) or not 1<=limit<=self.binding["max_output_tokens"]):
            raise DeskError("Inference model/output cap differs from the approved validation contract.")
        fields=dict(kwargs.get("additionalModelRequestFields",{}))
        if fields.get("reasoning_effort",self.binding["reasoning_effort"]) != self.binding["reasoning_effort"]:
            raise DeskError("Validation reasoning setting changed.")
        kwargs["additionalModelRequestFields"]={**fields,"reasoning_effort":self.binding["reasoning_effort"]}
        with ingest_lock(self.path.parent/"budget-lock"):
            ledger=self._read()
            if len(ledger["requests"])>=self.cap:
                raise DeskError(f"Shared provider budget ({self.cap}) exhausted; no further inference sent.")
            item=dict(id=uuid.uuid4().hex,sequence=len(ledger["requests"])+1,phase=self.phase,
                method=method,model=kwargs["modelId"],max_output_tokens=limit,
                reasoning_effort=fields.get("reasoning_effort",self.binding["reasoning_effort"]),
                reserved_utc=datetime.now(timezone.utc).isoformat(),
                payload_sha256=hashlib.sha256(json.dumps(kwargs,sort_keys=True,ensure_ascii=False).encode()).hexdigest())
            ledger["requests"].append(item)
            strict_save(self.path,ledger)  # Charge before SDK, even if interrupted next.
        self.requests.append(item)
        if self.after_change:
            self.after_change()
        try:
            response=getattr(self.client,method)(**kwargs)
            item["accepted"]=True
            if "usage" in response:
                item["usage"]=response["usage"]
            item["request_id"]=response.get("ResponseMetadata",{}).get("RequestId")
            self._sync()
            return response
        except Exception as exc:
            item.update(error=f"{type(exc).__name__}: {exc}")
            item.setdefault("accepted",False)
            self._sync()
            raise
