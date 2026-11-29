"""Check an existing named AWS profile and optionally make ONE tiny Kimi probe.

No IAM mutations, credential exports, global configuration writes or corpus input.
"""

import argparse
import hashlib
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from configuration import selected_account, make_aws_session


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--account", choices=("original", "sugan"), help="test either account without editing .env")
    parser.add_argument("--purpose", choices=("chat", "task"), default="task")
    parser.add_argument("--profile", help="explicit profile override for read-only discovery")
    parser.add_argument("--region")
    parser.add_argument("--model")
    parser.add_argument("--discover-models", action="store_true")
    parser.add_argument("--probe", action="store_true", help="one generic OK request, max 32 output tokens")
    parser.add_argument("--reasoning-effort", choices=("none", "low", "medium", "high", "xhigh", "max"),
                        help="optional Kimi request setting for this tiny probe only")
    parser.add_argument("--output", default=str(ROOT / ".desk/aws-connection.json"))
    args = parser.parse_args()
    selected = selected_account(args.account, purpose=args.purpose)
    args.region = args.region or selected.region
    args.model = args.model or selected.model
    if not re.fullmatch(r"[a-z0-9-]+", args.region):
        parser.error("Invalid AWS region")
    report = dict(purpose=args.purpose,account_selection="explicit-profile" if args.profile else selected.name,
                  profile=args.profile or selected.profile, region=args.region, sts="not_run", bedrock_discovery="not_run",
                  model=args.model, inference="not_run", inference_calls=0)
    exit_code = 0
    stage = "profile"
    try:
        import boto3
        from botocore.config import Config
        session = (boto3.Session(profile_name=args.profile, region_name=args.region) if args.profile
                   else make_aws_session(selected))
        config = Config(region_name=args.region, connect_timeout=8, read_timeout=30, retries={"total_max_attempts": 1})
        stage = "sts"
        sts = session.client("sts", config=config, endpoint_url=f"https://sts.{args.region}.amazonaws.com")
        identity = sts.get_caller_identity()
        account = identity["Account"]
        report.update(sts="success", account_masked=account[:3] + "…" + account[-4:],
                      account_fingerprint=hashlib.sha256(account.encode()).hexdigest(),
                      principal_type=("assumed-role" if ":assumed-role/" in identity["Arn"] else "iam-user" if ":user/" in identity["Arn"] else "other"),
                      credential_method=session.get_credentials().method)
        if args.discover_models:
            stage = "bedrock_discovery"
            bedrock = session.client("bedrock", config=config, endpoint_url=f"https://bedrock.{args.region}.amazonaws.com")
            models = bedrock.list_foundation_models()["modelSummaries"]
            matches = [dict(id=m["modelId"], name=m["modelName"], provider=m["providerName"])
                       for m in models if re.search(r"kimi.*(?:k.?3[.-]1|3[.-]1)", m["modelId"] + " " + m["modelName"], re.I)]
            profiles = []
            page = {}
            while True:
                response = bedrock.list_inference_profiles(**page)
                for value in response.get("inferenceProfileSummaries", []):
                    text = value.get("inferenceProfileId", "") + " " + value.get("inferenceProfileName", "") + " " + " ".join(m["modelArn"] for m in value.get("models", []))
                    if re.search(r"kimi.*(?:k.?3[.-]1|3[.-]1)", text, re.I):
                        profiles.append(dict(id=value["inferenceProfileId"], name=value["inferenceProfileName"], status=value["status"]))
                if not response.get("nextToken"):
                    break
                page = dict(nextToken=response["nextToken"])
            report.update(bedrock_discovery="success", kimi_foundation_models=matches, kimi_inference_profiles=profiles)
        if args.probe:
            stage = "inference"
            if not args.model or "kimi" not in args.model.casefold():
                raise ValueError("An explicit verified Kimi model/profile ID is required for this probe.")
            runtime = session.client("bedrock-runtime", config=config,
                                     endpoint_url=f"https://bedrock-runtime.{args.region}.amazonaws.com")
            report.update(inference_calls=1, runtime_endpoint=runtime.meta.endpoint_url,
                          prompt="Reply with exactly OK.", max_output_tokens=32)
            options = dict(additionalModelRequestFields=dict(reasoning_effort=args.reasoning_effort)) if args.reasoning_effort else {}
            report["probe_reasoning_effort"] = args.reasoning_effort or "model_default"
            result = runtime.converse(modelId=args.model, messages=[dict(role="user", content=[dict(text="Reply with exactly OK.")])],
                                      inferenceConfig=dict(maxTokens=32), **options)
            text = "".join(block.get("text", "") for block in result["output"]["message"]["content"])
            complete = result.get("stopReason") == "end_turn" and text.strip() == "OK"
            report.update(inference="success" if complete else "accepted_incomplete", response=text[:500],
                          stop_reason=result.get("stopReason"), usage=result.get("usage"), reply_complete=complete)
            if not complete:
                exit_code = 2
    except Exception as exc:
        # Do not print raw SDK errors: they may contain full principal/account IDs.
        error = getattr(exc, "response", {}).get("Error", {})
        report.update(failed_stage=stage, error_type=type(exc).__name__, error_code=error.get("Code", type(exc).__name__))
        report[stage if stage in {"sts", "bedrock_discovery", "inference"} else "profile"] = "failed"
        exit_code = 1
    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    sys.stdout.reconfigure(encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
