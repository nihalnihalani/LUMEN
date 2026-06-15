"""
Edge–cloud router self-test.

Run from the backend/ directory after setting up .env:

    python selftest_router.py            # health probe of cloud + local
    python selftest_router.py --chat      # also run a 1-line Qwen Cloud completion

Verifies that DASHSCOPE_API_KEY works and the FailoverRouter picks a provider.
"""

import argparse
import asyncio
import json
import sys

from providers import get_router
from providers.base import ROLE_CLASSIFY


async def main(do_chat: bool) -> int:
    router = get_router()

    print("== Edge status ==")
    status = await router.status()
    print(json.dumps(status, indent=2))

    if not do_chat:
        return 0 if (status["cloud"]["status"] == "ok" or status["local"]["status"] == "ok") else 1

    print("\n== Routed completion (role=classify) ==")
    messages = [
        {"role": "system", "content": "You are a terse assistant. Answer in one short sentence."},
        {"role": "user", "content": "Name one WHO neonatal danger sign."},
    ]
    served = None
    text = ""
    async for event in router.stream_chat(messages=messages, role=ROLE_CLASSIFY, max_tokens=64):
        et = event.get("type")
        if et == "routing":
            print(f"  routing: {event['candidates']} ({event['reason']})")
        elif et == "provider":
            served = f"{event['provider']} / {event['model']}"
            print(f"  serving via: {served}")
        elif et == "failover":
            print(f"  failover {event['from']} -> {event['to']}: {event['reason']}")
        elif et == "content":
            text += event["text"]
        elif et == "error":
            print(f"  ERROR: {event.get('message')}")
            return 1
    print(f"  answer: {text.strip()!r}")
    return 0 if text.strip() else 1


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--chat", action="store_true", help="also run a routed completion")
    args = ap.parse_args()
    sys.exit(asyncio.run(main(args.chat)))
