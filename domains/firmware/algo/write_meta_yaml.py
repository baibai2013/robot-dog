"""bench harness 启动后写 meta.yaml(SOP §5.4 contract)。

用途:LF-FW-5 单腿台架 e2e / LF-TEST-3 sim-real 联调时,主控通过 USB-CDC 把
hash 校验结果上报给 host bench harness;host harness 调本模块把结果落到
`domains/firmware/output/<bench>/meta.yaml`,LF-TEST-3 DoD-3 grep `calibration_hash_check`。

字段集见 `shared/leg-calibration-sop.md` v0.2 §5.4:

    calibration:
      yaml_hash:           "sha256:..."
      firmware_hash:       "sha256:..."
      calibration_hash_check: PASS | FAIL | NOT_RUN
      check_timestamp:     "<ISO8601 UTC>"
      check_error_code:    null | ECAL_HASH_MISMATCH | ECAL_HASH_MISSING | ECAL_HASH_TIMEOUT
      fixture_serial:      "CAL-LFv2-001"

使用:
    from write_meta_yaml import write_calibration_meta, CalCheckResult
    write_calibration_meta(
        bench_dir=Path("domains/firmware/output/LF-FW-5"),
        result=CalCheckResult.PASS,
        yaml_hash="sha256:49c0...",
        firmware_hash="sha256:49c0...",
        fixture_serial="CAL-LFv2-001",
        error_code=None,
    )

并发友好:同 bench 多次启动会原地覆盖 calibration: section,保留文件中其他 section
(LF-FW-5 e2e log meta、LF-TEST-3 RMSE 字段等)。
"""
from __future__ import annotations

import datetime as _dt
from enum import Enum
from pathlib import Path
from typing import Optional


class CalCheckResult(str, Enum):
    PASS    = "PASS"
    FAIL    = "FAIL"
    NOT_RUN = "NOT_RUN"


# SOP §5.5 已登记的错误码(error_codes.h ECAL_* 段位)
VALID_ERROR_CODES = {
    "ECAL_HASH_MISMATCH",   # 0x1001
    "ECAL_HASH_TIMEOUT",    # 0x1002
    "ECAL_HASH_MISSING",    # 0x1003
    "ECAL_HASH_LEN_BAD",    # 0x1004
    "ECAL_NULL_PTR",        # 0x1005
}


def _utc_iso8601_now() -> str:
    return _dt.datetime.now(_dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _yaml_quote(s: Optional[str]) -> str:
    if s is None:
        return "null"
    return '"' + s.replace('\\', '\\\\').replace('"', '\\"') + '"'


def render_calibration_section(
    *,
    result: CalCheckResult,
    yaml_hash: Optional[str],
    firmware_hash: Optional[str],
    fixture_serial: Optional[str],
    error_code: Optional[str],
    timestamp: Optional[str] = None,
) -> str:
    """渲染 calibration: 顶层 section(纯 YAML 文本)。"""
    if result is CalCheckResult.PASS and error_code is not None:
        raise ValueError(f"PASS 时 error_code 必须为 None,实际 {error_code!r}")
    if result is CalCheckResult.FAIL and error_code is None:
        raise ValueError("FAIL 时 error_code 必填")
    if error_code is not None and error_code not in VALID_ERROR_CODES:
        raise ValueError(
            f"未登记错误码 {error_code!r};SOP §5.5 允许:{sorted(VALID_ERROR_CODES)}"
        )

    ts = timestamp or _utc_iso8601_now()
    lines = [
        "calibration:",
        f"  yaml_hash:              {_yaml_quote(yaml_hash)}",
        f"  firmware_hash:          {_yaml_quote(firmware_hash)}",
        f"  calibration_hash_check: {result.value}",
        f"  check_timestamp:        {_yaml_quote(ts)}",
        f"  check_error_code:       {error_code if error_code else 'null'}",
        f"  fixture_serial:         {_yaml_quote(fixture_serial)}",
        "",
    ]
    return "\n".join(lines)


def write_calibration_meta(
    *,
    bench_dir: Path,
    result: CalCheckResult,
    yaml_hash: Optional[str] = None,
    firmware_hash: Optional[str] = None,
    fixture_serial: Optional[str] = None,
    error_code: Optional[str] = None,
    timestamp: Optional[str] = None,
    meta_filename: str = "meta.yaml",
) -> Path:
    """写入(若已存在则替换 calibration: section)。返回 meta.yaml 完整路径。"""
    bench_dir.mkdir(parents=True, exist_ok=True)
    meta_path = bench_dir / meta_filename

    new_section = render_calibration_section(
        result=result,
        yaml_hash=yaml_hash,
        firmware_hash=firmware_hash,
        fixture_serial=fixture_serial,
        error_code=error_code,
        timestamp=timestamp,
    )

    if not meta_path.exists():
        meta_path.write_text(
            "# meta.yaml — bench 启动后自动写入,由 LF-TEST-3 DoD-3 grep。\n"
            "# 字段集 contract:shared/leg-calibration-sop.md §5.4 + 本 bench 自定字段。\n"
            "\n"
            + new_section,
            encoding="utf-8",
        )
        return meta_path

    # 已存在 → 替换 calibration: section,其他 section 保留
    text = meta_path.read_text(encoding="utf-8")
    lines = text.splitlines(keepends=True)
    out: list[str] = []
    in_cal = False
    replaced = False
    for line in lines:
        if line.startswith("calibration:"):
            in_cal = True
            replaced = True
            out.append(new_section)
            continue
        if in_cal:
            # section 结束:遇到顶层 key(列首非空白)
            if line and not line[0].isspace() and line.strip():
                in_cal = False
                out.append(line)
            # 否则吞掉(原 calibration section 行)
            continue
        out.append(line)

    if not replaced:
        if out and not out[-1].endswith("\n"):
            out.append("\n")
        out.append("\n" + new_section)

    meta_path.write_text("".join(out), encoding="utf-8")
    return meta_path


# ────────────────────────────────────────────────────────────
# CLI 自检
# ────────────────────────────────────────────────────────────
if __name__ == "__main__":
    import sys
    import tempfile

    print("write_meta_yaml self-test")
    with tempfile.TemporaryDirectory() as td:
        bd = Path(td) / "bench"

        # PASS
        p = write_calibration_meta(
            bench_dir=bd, result=CalCheckResult.PASS,
            yaml_hash="sha256:49c0d61dc7b937093597af96306a9e5c5e7b337b316721e4e4bab8fe815529e0",
            firmware_hash="sha256:49c0d61dc7b937093597af96306a9e5c5e7b337b316721e4e4bab8fe815529e0",
            fixture_serial="CAL-LFv2-001",
        )
        text = p.read_text()
        assert "calibration_hash_check: PASS" in text, text
        assert "check_error_code:       null" in text, text
        print(f"  ok: PASS write → {p}")

        # FAIL,改 calibration: section,保留 user-added section
        p.write_text(p.read_text() + "\nuser_section:\n  foo: bar\n")
        write_calibration_meta(
            bench_dir=bd, result=CalCheckResult.FAIL,
            yaml_hash="sha256:bad",
            firmware_hash="sha256:49c0",
            fixture_serial="CAL-LFv2-001",
            error_code="ECAL_HASH_MISMATCH",
        )
        text = p.read_text()
        assert "calibration_hash_check: FAIL" in text
        assert "check_error_code:       ECAL_HASH_MISMATCH" in text
        assert "user_section:" in text, "user-added section 应保留"
        print(f"  ok: FAIL replace + 保留 user_section")

        # 错误码白名单
        try:
            render_calibration_section(
                result=CalCheckResult.FAIL,
                yaml_hash=None, firmware_hash=None, fixture_serial=None,
                error_code="ECAL_BOGUS",
            )
        except ValueError as e:
            print(f"  ok: 拒绝未登记错误码 ({e})")
        else:
            print("  FAIL: 应拒绝 ECAL_BOGUS")
            sys.exit(1)

        # PASS + error_code 互斥
        try:
            render_calibration_section(
                result=CalCheckResult.PASS,
                yaml_hash=None, firmware_hash=None, fixture_serial=None,
                error_code="ECAL_HASH_MISMATCH",
            )
        except ValueError as e:
            print(f"  ok: PASS + error_code 互斥 ({e})")
        else:
            print("  FAIL: PASS+error 应被拒")
            sys.exit(1)

    print("\nALL PASS")
