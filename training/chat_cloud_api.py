"""Chat with the deployed ARIA Luna 6.5 learning API.

Set ARIA_API_URL and ARIA_API_TOKEN in the environment first. This client
does not save prompts or answers locally and does not put the token in URLs.
"""
from __future__ import annotations

import argparse
import json
import os
import urllib.error
import urllib.request


def ask(api_url: str, token: str, question: str) -> dict:
    payload = json.dumps({"question": question}, ensure_ascii=False).encode("utf-8")
    request = urllib.request.Request(
        api_url.rstrip("/") + "/api/chat",
        data=payload,
        headers={
            "Authorization": "Bearer " + token,
            "Content-Type": "application/json; charset=utf-8",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=120) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"ARIA API returned HTTP {exc.code}: {detail}") from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f"Could not reach the ARIA API: {exc.reason}") from exc


def show(result: dict) -> None:
    response = result.get("response", "")
    if not isinstance(response, str):
        response = json.dumps(response, ensure_ascii=False, indent=2)
    print("\n" + response)
    sources = result.get("sources") or []
    if sources:
        print("\nKaynaklar:")
        for source in sources:
            location = f", sayfa {source['page']}" if source.get("page") else ""
            print(
                f"- {source.get('citation', '')} {source.get('title', '')}{location}"
                f" | {source.get('license', '')}"
            )
            if source.get("attribution"):
                print(f"  Atıf: {source['attribution']}")
            if source.get("source_url"):
                print(f"  Kaynak: {source['source_url']}")
            if source.get("license_url"):
                print(f"  Lisans: {source['license_url']}")
    elif result.get("knowledge_mode") == "retrieval_augmented_generation":
        print("\nOnaylı arşivde bu soruyla eşleşen kaynak bulunmadı.")
    print()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--question", help="Ask once instead of opening the prompt.")
    args = parser.parse_args()

    api_url = os.environ.get("ARIA_API_URL", "").strip()
    token = os.environ.get("ARIA_API_TOKEN", "").strip()
    if not api_url.startswith("https://") or not token:
        parser.error("Set ARIA_API_URL (HTTPS) and ARIA_API_TOKEN in the environment.")

    if args.question:
        show(ask(api_url, token, args.question))
        return 0

    print("ARIA Luna 6.5 — çıkmak için exit yaz. Sohbet yerelde saklanmaz.")
    while True:
        try:
            question = input("Sen: ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nSohbet kapandı.")
            return 0
        if question.lower() in {"exit", "quit", "çık", "çıkış"}:
            return 0
        if not question:
            continue
        try:
            show(ask(api_url, token, question))
        except RuntimeError as exc:
            print(f"Hata: {exc}")


if __name__ == "__main__":
    raise SystemExit(main())
