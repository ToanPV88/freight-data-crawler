"""Pre-push / CI guard for this PUBLIC repository. Fails if a tracked file looks like a secret, real data or a
forbidden file type. Run: python scripts/check_public_repo.py  (also runs in .github/workflows/test.yml)."""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

SECRET_PATTERNS = {
    "telegram_bot_token": re.compile(r"\b\d{8,10}:AA[0-9A-Za-z_-]{30,}"),
    "github_token": re.compile(r"\b(?:ghp|gho|ghu|ghs|github_pat)_[A-Za-z0-9_]{20,}"),
    "aws_key": re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    "private_key": re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    "slack_token": re.compile(r"\bxox[abpr]-[A-Za-z0-9-]{10,}"),
    "openai_like_key": re.compile(r"\bsk-[A-Za-z0-9_-]{20,}"),
    "resend_key": re.compile(r"\bre_[A-Za-z0-9]{20,}"),
    "cloudflare_token_assignment": re.compile(r"(?i)cloudflare[_-]?api[_-]?token\s*[:=]\s*['\"]?[A-Za-z0-9_-]{30,}"),
    "generic_assignment": re.compile(r"(?i)\b(?:api[_-]?key|secret|password|token)\s*[:=]\s*['\"][A-Za-z0-9/+_=-]{24,}['\"]"),
}
FORBIDDEN_NAMES = re.compile(
    r"(^|/)(\.env(\..+)?|\.dev\.vars|.*\.sqlite3?|.*\.db|storage_state.*\.json|cookies?.*\.(json|txt)|.*\.har|"
    r"credentials.*|.*\.pem|.*\.key|seen_posts\.json|sources\.private\.ya?ml)$"
)
ALLOWED_NAMES = {".env.example"}
DATA_EXT = re.compile(r"\.(csv|xlsx|jsonl|ndjson|parquet)$")
PHONE = re.compile(r"(?<![\d])(?:\+84|0)[35789]\d{8}(?![\d])")
PHONE_OK_DIRS = ("tests/",)  # obviously fake numbers in unit tests only
# Public wording rule (decided by the company): keep this repository neutral and technical.
FORBIDDEN_WORDS = re.compile(r"(?i)(môi giới|moi gioi|điều phối|dieu phoi|chênh lệch|chenh lech|mạng lưới đối tác|nhà xe đối tác|"
                             r"\bbroker(age)?\b|\bmargin\b|\barbitrage\b)")
WORDING_SKIP = ("scripts/check_public_repo.py",)


def tracked_files() -> list[str]:
    try:
        out = subprocess.run(["git", "ls-files", "-co", "--exclude-standard"], cwd=ROOT, capture_output=True, text=True, check=True)  # noqa: S603, S607
        return [f for f in out.stdout.splitlines() if f]
    except (OSError, subprocess.CalledProcessError):
        return [str(p.relative_to(ROOT)) for p in ROOT.rglob("*") if p.is_file() and ".git" not in p.parts]


def main() -> int:
    problems: list[str] = []
    for f in tracked_files():
        name = f.replace("\\", "/")
        if Path(name).name not in ALLOWED_NAMES and FORBIDDEN_NAMES.search(name):
            problems.append(f"{name}: forbidden file type for a public repo")
        if DATA_EXT.search(name):
            problems.append(f"{name}: data export file (real crawler data must never be committed)")
        p = ROOT / name
        if not p.exists() or p.stat().st_size > 2_000_000:
            continue
        try:
            text = p.read_text("utf-8")
        except UnicodeDecodeError:
            continue
        for kind, rx in SECRET_PATTERNS.items():
            if rx.search(text):
                problems.append(f"{name}: looks like a secret ({kind})")
        if not name.startswith(PHONE_OK_DIRS) and PHONE.search(text):
            problems.append(f"{name}: contains a phone number")
        if name not in WORDING_SKIP and FORBIDDEN_WORDS.search(text):
            problems.append(f"{name}: wording not allowed in this public repo ({FORBIDDEN_WORDS.search(text).group(0)})")
    for p in problems:
        print("::error::" + p)
    print(f"checked {len(tracked_files())} files, {len(problems)} problem(s)")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
