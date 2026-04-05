#!/usr/bin/env python3
"""Verify the local Ollama runtime and an optional model response."""

from __future__ import annotations

import argparse
import os
import sys

import requests


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Check whether the local Ollama endpoint is healthy.")
    parser.add_argument(
        "--base-url",
        default=os.getenv("OLLAMA_BASE_URL", "http://localhost:11434"),
        help="Ollama base URL. Defaults to OLLAMA_BASE_URL or http://localhost:11434.",
    )
    parser.add_argument(
        "--model",
        default=os.getenv("OLLAMA_MODEL"),
        help="Optional model tag to test with a one-line generation request.",
    )
    parser.add_argument(
        "--prompt",
        default="Reply with exactly: local llm ok",
        help="Prompt used for the optional model generation check.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    tags_url = f"{args.base_url.rstrip('/')}/api/tags"
    try:
        tags_response = requests.get(tags_url, timeout=10)
        tags_response.raise_for_status()
    except requests.RequestException as exc:
        print(f"Ollama endpoint check failed: {exc}", file=sys.stderr)
        return 1

    payload = tags_response.json()
    model_names = [model.get("name") for model in payload.get("models", []) if model.get("name")]
    print(f"Ollama reachable at {args.base_url}")
    print(f"Installed models: {', '.join(model_names) if model_names else 'none'}")

    if not args.model:
        return 0

    generate_url = f"{args.base_url.rstrip('/')}/api/generate"
    try:
        generate_response = requests.post(
            generate_url,
            json={"model": args.model, "prompt": args.prompt, "stream": False},
            timeout=60,
        )
        generate_response.raise_for_status()
    except requests.RequestException as exc:
        print(f"Model generation check failed for {args.model}: {exc}", file=sys.stderr)
        return 2

    generated = (generate_response.json().get("response") or "").strip()
    print(f"Model response: {generated}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
