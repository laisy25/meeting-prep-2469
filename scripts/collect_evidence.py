"""重生成 evidence/：tests.txt（pytest 全文）、smoke.txt、openapi.json。

    python scripts/collect_evidence.py

只用标准库 + 项目依赖，任何一步失败都以非 0 退出，避免把红的证据留在仓库里。
"""

from __future__ import annotations

import json
import platform
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
EVIDENCE = ROOT / "evidence"
sys.path.insert(0, str(ROOT))


def _run(args: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        args,
        cwd=ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )


def _write(name: str, text: str) -> Path:
    path = EVIDENCE / name
    path.write_text(text, encoding="utf-8", newline="\n")
    return path


def main() -> int:
    EVIDENCE.mkdir(exist_ok=True)
    stamp = datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")
    header = (
        f"# 会后纪要预处理（S5-OPS-030）测试证据\n"
        f"# 生成时间: {stamp}\n"
        f"# 解释器: Python {platform.python_version()} ({platform.platform()})\n"
        f"# 命令: python -m pytest\n\n"
    )

    tests = _run([sys.executable, "-m", "pytest"])
    combined = header + (tests.stdout or "") + (tests.stderr or "")
    _write("tests.txt", combined)
    if tests.returncode != 0:
        print("pytest 未通过，证据已写入 evidence/tests.txt")
        print((tests.stdout or "")[-3000:])
        return 1
    if " passed" not in (tests.stdout or ""):
        print("pytest 输出里没有 passed 汇总行")
        return 1

    smoke = _run([sys.executable, "scripts/smoke.py"])
    _write("smoke.txt", header + (smoke.stdout or "") + (smoke.stderr or ""))
    if smoke.returncode != 0:
        print("smoke 未通过，见 evidence/smoke.txt")
        return 1

    from meeting_prep.main import app  # noqa: PLC0415 - 放到证据脚本里导入，避免影响 pytest

    schema = app.openapi()
    (ROOT / "openapi.json").write_text(
        json.dumps(schema, ensure_ascii=False, indent=2), encoding="utf-8", newline="\n"
    )
    _write(
        "openapi.txt",
        "paths:\n"
        + "\n".join(f"  {path}" for path in schema["paths"])
        + "\n\ncomponents.schemas:\n"
        + "\n".join(f"  {name}" for name in schema["components"]["schemas"])
        + "\n",
    )

    summary = [line for line in (tests.stdout or "").splitlines() if " passed" in line]
    print("evidence 已重生成：tests.txt / smoke.txt / openapi.txt / openapi.json")
    print(summary[-1] if summary else "")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
