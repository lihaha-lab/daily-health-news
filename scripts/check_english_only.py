"""Reject literal Han characters and CJK punctuation in repository text."""

import re
import subprocess
import sys
from pathlib import Path

FORBIDDEN = re.compile(
    r"[\u2e80-\u2fff\u3000-\u303f\u3100-\u312f\u31a0-\u31bf"
    r"\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff\uff00-\uffef"
    r"\U00020000-\U0002fa1f\U00030000-\U0003ffff]"
)


def check_repository(root: Path) -> tuple[int, list[str]]:
    names = (
        subprocess.check_output(
            ["git", "ls-files", "--cached", "--others", "--exclude-standard", "-z"],
            cwd=root,
        )
        .decode("utf-8")
        .split("\0")
    )
    checked = 0
    failures = []
    for name in sorted(set(names) - {""}):
        if FORBIDDEN.search(name):
            failures.append(f"{ascii(name)}: non-English filename")
        path = root / name
        if not path.is_file():
            continue
        raw = path.read_bytes()
        if b"\0" in raw:
            continue
        try:
            text = raw.decode("utf-8-sig")
        except UnicodeDecodeError:
            continue
        checked += 1
        for number, line in enumerate(text.splitlines(), 1):
            if FORBIDDEN.search(line):
                failures.append(f"{name}:{number}: non-English source characters")
    return checked, failures


def main() -> int:
    root = Path(__file__).resolve().parents[1]
    checked, failures = check_repository(root)
    if failures:
        print("English-only policy failed:", file=sys.stderr)
        print("\n".join(failures), file=sys.stderr)
        return 1
    print(f"English-only policy passed: {checked} text files; no forbidden characters.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
