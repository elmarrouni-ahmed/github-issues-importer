#!/usr/bin/env python3
import argparse
import csv
import hashlib
import os
import sys
import time
from typing import Dict, List, Optional

from github import Auth, Github
from github.GithubException import GithubException, RateLimitExceededException


def parse_labels(raw: str) -> List[str]:
    if not raw:
        return []
    parts: List[str] = []
    for chunk in raw.replace(";", ",").split(","):
        name = chunk.strip()
        if name:
            parts.append(name)

    # de-dupe while preserving order
    seen = set()
    out: List[str] = []
    for x in parts:
        k = x.lower()
        if k not in seen:
            seen.add(k)
            out.append(x)
    return out


def stable_color_hex(label_name: str) -> str:
    # Deterministic 6-hex color derived from label name
    return hashlib.md5(label_name.encode("utf-8")).hexdigest()[:6]


def sleep_until(epoch_seconds: int, buffer_seconds: int = 5) -> None:
    now = int(time.time())
    wait = max((epoch_seconds - now) + buffer_seconds, buffer_seconds)
    print(f"[rate-limit] Sleeping {wait}s until reset...")
    time.sleep(wait)


def call_with_rate_limit_retry(
    g: Github,
    fn,
    *args,
    max_retries: int = 8,
    **kwargs,
):
    """
    Retries on primary/secondary rate limits.
    - RateLimitExceededException: wait until reset time from client
    - 403/429: obey Retry-After, then X-RateLimit-Reset/Remaining, else exponential backoff
    """
    for attempt in range(max_retries):
        try:
            return fn(*args, **kwargs)

        except RateLimitExceededException:
            reset = int(getattr(g, "rate_limiting_resettime", time.time() + 60))
            sleep_until(reset)
            continue

        except GithubException as e:
            status = getattr(e, "status", None)
            headers = getattr(e, "headers", {}) or {}

            if status in (403, 429):
                # 1) Secondary limit: Retry-After
                ra = headers.get("retry-after") or headers.get("Retry-After")
                if ra:
                    wait = int(ra) + 5
                    print(f"[rate-limit] retry-after={ra}s; sleeping {wait}s...")
                    time.sleep(wait)
                    continue

                # 2) Primary limit: Remaining == 0 with Reset header
                remaining = headers.get("x-ratelimit-remaining") or headers.get(
                    "X-RateLimit-Remaining"
                )
                reset = headers.get("x-ratelimit-reset") or headers.get(
                    "X-RateLimit-Reset"
                )
                if remaining == "0" and reset:
                    sleep_until(int(reset))
                    continue

                # 3) Fallback: exponential backoff (>= 60s)
                wait = 60 * (2**attempt)
                print(
                    f"[rate-limit] 403/429 without reset headers; backing off {wait}s..."
                )
                time.sleep(wait)
                continue

            raise

    raise RuntimeError(f"Exceeded max retries ({max_retries}) due to rate limiting.")


def main() -> int:
    ap = argparse.ArgumentParser(
        description="Bulk import GitHub issues from a CSV (PyGithub)."
    )
    ap.add_argument("--repo", required=True, help="Target repo in OWNER/REPO format")
    ap.add_argument("--csv", dest="csv_path", required=True, help="Path to CSV file")
    ap.add_argument(
        "--token-env", default="GITHUB_TOKEN", help="Env var name holding the PAT"
    )
    ap.add_argument(
        "--dry-run",
        action="store_true",
        help="Parse/resolve only; do not create issues",
    )
    ap.add_argument(
        "--create-missing-labels",
        action="store_true",
        help="Create labels that don't exist",
    )
    ap.add_argument(
        "--create-missing-milestones",
        action="store_true",
        help="Create milestones that don't exist",
    )
    ap.add_argument(
        "--write-delay",
        type=float,
        default=1.0,
        help="Delay between issue creations (seconds)",
    )

    # Column mapping overrides
    ap.add_argument("--col-title", default="title")
    ap.add_argument("--col-body", default="body")
    ap.add_argument("--col-labels", default="labels")
    ap.add_argument("--col-milestone", default="milestone")

    args = ap.parse_args()

    token = os.getenv(args.token_env)
    if not token:
        print(f"ERROR: Missing token in env var {args.token_env}", file=sys.stderr)
        return 2

    g = Github(auth=Auth.Token(token))

    repo = call_with_rate_limit_retry(g, g.get_repo, args.repo)

    # Cache labels as Label objects
    labels_by_lower: Dict[str, object] = {}
    for lab in call_with_rate_limit_retry(g, repo.get_labels):
        labels_by_lower[lab.name.lower()] = lab

    # Cache milestones as Milestone objects (state=all so closed milestones also resolve)
    milestones_by_title_lower: Dict[str, object] = {}
    for ms in call_with_rate_limit_retry(g, repo.get_milestones, state="all"):
        milestones_by_title_lower[ms.title.lower()] = ms

    created = 0
    skipped = 0

    with open(args.csv_path, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        required = {args.col_title, args.col_body, args.col_labels, args.col_milestone}
        missing = required - set(reader.fieldnames or [])
        if missing:
            print(f"ERROR: CSV missing columns: {sorted(missing)}", file=sys.stderr)
            return 2

        for i, row in enumerate(reader, start=2):  # header is line 1
            title = (row.get(args.col_title) or "").strip()
            body = (row.get(args.col_body) or "").strip()
            label_names = parse_labels((row.get(args.col_labels) or "").strip())
            milestone_title = (row.get(args.col_milestone) or "").strip()

            if not title:
                print(f"[row {i}] SKIP: empty title")
                skipped += 1
                continue

            # Resolve labels -> Label objects
            resolved_labels: List[object] = []
            for ln in label_names:
                key = ln.lower()
                if key in labels_by_lower:
                    resolved_labels.append(labels_by_lower[key])
                elif args.create_missing_labels:
                    color = stable_color_hex(ln)
                    try:
                        lab = call_with_rate_limit_retry(
                            g, repo.create_label, ln, color
                        )
                        labels_by_lower[key] = lab
                        resolved_labels.append(lab)
                        print(f"[row {i}] created label: {ln}")
                    except GithubException as e:
                        # 422 if label exists already; refetch it
                        if getattr(e, "status", None) == 422:
                            lab = call_with_rate_limit_retry(g, repo.get_label, ln)
                            labels_by_lower[key] = lab
                            resolved_labels.append(lab)
                        else:
                            raise
                else:
                    print(f"[row {i}] WARN: label not found, skipping label: {ln}")

            # Resolve milestone -> Milestone object
            milestone_obj: Optional[object] = None
            if milestone_title:
                key = milestone_title.lower()
                if key in milestones_by_title_lower:
                    milestone_obj = milestones_by_title_lower[key]
                elif args.create_missing_milestones:
                    ms = call_with_rate_limit_retry(
                        g, repo.create_milestone, milestone_title
                    )
                    milestones_by_title_lower[key] = ms
                    milestone_obj = ms
                    print(f"[row {i}] created milestone: {milestone_title}")
                else:
                    print(
                        f"[row {i}] WARN: milestone not found, skipping milestone: {milestone_title}"
                    )

            if args.dry_run:
                print(f"[row {i}] DRY-RUN: would create issue: {title!r}")
                continue

            issue = call_with_rate_limit_retry(
                g,
                repo.create_issue,
                title=title,
                body=body if body else None,
                labels=resolved_labels if resolved_labels else None,
                milestone=milestone_obj,
            )
            created += 1
            print(f"[row {i}] CREATED: {issue.html_url}")

            time.sleep(max(args.write_delay, 0.0))

    print(f"\nDone. Created={created}, Skipped={skipped}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
