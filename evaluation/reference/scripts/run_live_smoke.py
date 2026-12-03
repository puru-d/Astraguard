"""One genuine OpenAI investigation and explicitly simulated operator recovery."""
import argparse
import json
import sys
from astraguard.config import REPORT_DIR
from astraguard.service import IncidentService

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=["rag", "deepagents"], default="deepagents")
    parser.add_argument("--fault", choices=["array_deployment", "attitude_misalignment", "payload_overload", "ambiguous"], default="array_deployment")
    args = parser.parse_args()
    service = IncidentService()
    record = service.create({"fault": args.fault, "seed": 321})
    try:
        record = service.investigate(record["id"], args.mode)
    except Exception as error:
        # Provider bodies could contain request metadata; keep console output bounded.
        print(f"Live investigation failed: {type(error).__name__}. No command executed.", file=sys.stderr)
        print(str(error)[:400] if type(error).__name__ in ("RuntimeError", "ValueError") else "Check provider access, model name, quota and compatible tool/structured-output support.", file=sys.stderr)
        raise SystemExit(1)
    result = record["investigation"]
    print('Diagnosis:', result["plan"]["diagnosis"])
    print('Status:', record["status"])
    print('Domain tool calls:', [t["tool"] for t in result["trace"]])
    print('Validation:', result["validation"])
    print('Tokens:', result["token_usage"])
    if record["status"] == "awaiting_approval":
        record = service.decide(record["id"], {"plan_id": result["plan_id"], "state_version": record["state_version"], "decision": "approve", "operator": "Automated smoke-test simulated operator"})
    filename = f"live_{args.mode}_{args.fault}.json"
    (REPORT_DIR / filename).write_text(json.dumps(record, indent=2))
    print('Outcome:', record["status"], 'Saved:', filename)

if __name__ == "__main__":
    main()
