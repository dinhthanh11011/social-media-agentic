"""Stands in for the `claude` CLI in tests. FAKE_MODE = ok | limit | error | progress | hang | vietnamese."""
import json
import os
import subprocess
import sys
import time

mode = os.environ.get("FAKE_MODE", "ok")
if mode == "limit":
    print("Claude usage limit reached. Your limit will reset at 5pm (Asia/Saigon).")
    sys.exit(1)
print(json.dumps({"type": "system", "subtype": "init", "session_id": "s1"}), flush=True)
if mode == "hang":
    with open(os.environ["FAKE_PID_FILE"], "w") as f:
        f.write(str(os.getpid()))
    time.sleep(60)
if mode == "vietnamese":
    print(json.dumps({"type": "result", "subtype": "success", "is_error": False, "result": "Vì sao nước biển mặn? " * 2000,
                      "total_cost_usd": 0.01, "session_id": "s1"}, ensure_ascii=False), flush=True)
    sys.exit(0)
if mode == "progress":
    for pct in (20, 60, 100):
        subprocess.run(["sma", "progress", str(pct), f"p{pct}"], check=False)
print(json.dumps({"type": "assistant", "message": {"content": [{"type": "text", "text": "hello from fake"}]}}),
      flush=True)
if mode == "error":
    print(json.dumps({"type": "result", "subtype": "error", "is_error": True, "result": "Invalid API key · Please run /login",
                      "total_cost_usd": 0.02, "session_id": "s1"}), flush=True)
    sys.exit(1)
print(json.dumps({"type": "result", "subtype": "success", "is_error": False, "result": "DONE",
                  "total_cost_usd": 0.01, "session_id": "s1"}), flush=True)
