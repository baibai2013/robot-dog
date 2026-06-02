"""calib_console.py — 单腿零位标定上位机工具(LF-FW-6,SOP §3.1)。

四个子命令(SOP §3.1 严格落地):
  --capture <joint>     单关节捕获 200 采样,中位数写入 .calib_buffer.json
  --status              看当前 buffer 状态(已捕获哪几个关节)
  --abort               丢弃 buffer
  --commit              校验 → 写 yaml.calibration → 重算 hash → git commit

物理通道(SOP §10.1 a):走 USB-CDC(LF-FW-6 阶段子 MCU 还没 CAN 上位机链路);
sub-MCU 选型(LF-FW-3,5/29)冻结后再切到 CAN-FD 0x300 段调试帧。
本阶段 --capture 通过两条路径取 motor_deg:
  1) --simulate 模式:从命令行 arg 直接喂值,跑 §3.3.4 VEC-1/2/3 时用
  2) --device PATH:打开 USB-CDC 串口读 200 帧 ASCII "MOTOR_DEG <float>\\n"
     (子 MCU 未上电前不可用,占位接口)

⚠ 本工具**不**直接算 hash 也**不**写 cal_hash.gen.h:
  --commit 步骤里 shell out 调 `algo/gen_cal_hash.py --yaml ... --out ...`,
  保证 SOP §3.3.3 byte-equal 单一实现(避免 calib_console / gen_cal_hash 双实现漂移)。

buffer 文件:项目根 `.calib_buffer.json`(随仓但 .gitignore'd)。
yaml 写回用 ruamel.yaml round-trip(SOP §10.1 c,保住 388 行注释/锚点);
ruamel 缺失时**拒绝 --commit**,提示安装,绝不 fallback PyYAML 把注释冲掉。
"""
from __future__ import annotations

import argparse
import datetime as _dt
import getpass
import json
import os
import statistics
import subprocess
import sys
import time
from pathlib import Path
from typing import Any


# ───────────────────────── 路径 / 常量 ─────────────────────────
JOINTS = ("hip_abduction", "hip_pitch", "knee")
SAMPLES_PER_JOINT = 200       # SOP §2.2 A1/A2/A3 都规定 200 采样中位数
SAMPLE_METHOD = "median"

REPO_ROOT = Path(__file__).resolve().parents[3]                # robot-dog/
FW_ROOT   = Path(__file__).resolve().parents[1]                # domains/firmware/
# buffer 落在 firmware 自己的目录(virtual-company sandbox 只许写本域;
# 真机 bench 上跑时也照样落这里,gitignore'd 不污染仓)
BUFFER    = FW_ROOT / ".calib_buffer.json"
YAML_PATH = REPO_ROOT / "domains" / "mechanical" / "specs" / "leg-geometry.yaml"
GEN_HASH  = FW_ROOT / "algo" / "gen_cal_hash.py"
CAL_HEADER = FW_ROOT / "src" / "cal_hash.gen.h"


def _utcnow_iso() -> str:
    return _dt.datetime.now(_dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


# ───────────────────────── buffer 读写 ─────────────────────────
def _load_buffer() -> dict:
    if not BUFFER.exists():
        return {"samples": {}, "fixture_serial": None, "created_at": None}
    return json.loads(BUFFER.read_text(encoding="utf-8"))


def _save_buffer(buf: dict) -> None:
    BUFFER.write_text(json.dumps(buf, indent=2, ensure_ascii=False),
                      encoding="utf-8")


# ───────────────────────── --capture ─────────────────────────
def _read_samples_simulate(value: float) -> list[float]:
    """所有 200 个采样设为同一 value,用于 §3.3.4 VEC-* 自检。"""
    return [float(value)] * SAMPLES_PER_JOINT


def _read_samples_device(device: str) -> list[float]:
    """从 USB-CDC 读 200 帧 ASCII 'MOTOR_DEG <float>\\n'(LF-FW-3 上电后)。

    占位实现:阻塞读到攒满 200 行;超 5 s 没新数据视作链路死,raise。
    子 MCU 选型后大头会按 LF-FW-3 实际帧格式重写本函数。"""
    try:
        import serial  # type: ignore
    except ImportError:
        raise SystemExit("[calib_console] 需要 pyserial:pip install pyserial")
    samples: list[float] = []
    with serial.Serial(device, 115200, timeout=0.05) as ser:
        deadline = time.time() + 5.0
        while len(samples) < SAMPLES_PER_JOINT:
            line = ser.readline().decode("ascii", "replace").strip()
            if not line:
                if time.time() > deadline:
                    raise SystemExit(
                        f"[calib_console] 读 {device} 超时,只收到 "
                        f"{len(samples)}/{SAMPLES_PER_JOINT} 帧"
                    )
                continue
            if not line.startswith("MOTOR_DEG "):
                continue
            try:
                samples.append(float(line.split(maxsplit=1)[1]))
                deadline = time.time() + 5.0
            except (IndexError, ValueError):
                pass
    return samples


def cmd_capture(args: argparse.Namespace) -> int:
    if args.joint not in JOINTS:
        sys.stderr.write(f"未知关节: {args.joint}(允许 {JOINTS})\n")
        return 2

    if args.simulate is not None:
        samples = _read_samples_simulate(args.simulate)
        method = f"simulate value={args.simulate}"
    elif args.device:
        samples = _read_samples_device(args.device)
        method = f"device {args.device}"
    else:
        sys.stderr.write(
            "--capture 需要 --simulate <deg> 或 --device <path>(LF-FW-3 上电后)\n"
        )
        return 2

    if len(samples) != SAMPLES_PER_JOINT:
        sys.stderr.write(
            f"[capture] 采样数异常: 实收 {len(samples)} ≠ {SAMPLES_PER_JOINT}\n"
        )
        return 3

    motor_deg = statistics.median(samples)

    buf = _load_buffer()
    buf.setdefault("samples", {})
    buf["samples"][args.joint] = {
        "motor_deg": float(motor_deg),
        "samples_n": len(samples),
        "method": SAMPLE_METHOD,
        "raw_method": method,
        "captured_at": _utcnow_iso(),
    }
    if args.fixture_serial:
        buf["fixture_serial"] = args.fixture_serial
    if buf.get("created_at") is None:
        buf["created_at"] = _utcnow_iso()
    _save_buffer(buf)

    print(f"[capture] {args.joint}: median={motor_deg:+.4f}° "
          f"(n={len(samples)}, {method}) → {BUFFER}")
    return 0


# ───────────────────────── --status ─────────────────────────
def cmd_status(_args: argparse.Namespace) -> int:
    buf = _load_buffer()
    samples = buf.get("samples") or {}
    print(f"buffer:        {BUFFER}")
    print(f"created_at:    {buf.get('created_at')}")
    print(f"fixture:       {buf.get('fixture_serial')}")
    print("captured:")
    for j in JOINTS:
        entry = samples.get(j)
        if entry:
            print(f"  ✓ {j:14s} motor_deg={entry['motor_deg']:+.4f}° "
                  f"({entry['raw_method']}, {entry['captured_at']})")
        else:
            print(f"  ✗ {j:14s} (未捕获)")

    missing = [j for j in JOINTS if j not in samples]
    if missing:
        print(f"\n还需捕获: {', '.join(missing)}")
    elif not buf.get("fixture_serial"):
        print("\n三关节齐 ✓,但缺 fixture_serial — --capture 时带 "
              "--fixture-serial 或 --commit 时 --fixture-serial 补传")
    else:
        print("\n✅ buffer 完整,可 --commit")
    return 0


# ───────────────────────── --abort ─────────────────────────
def cmd_abort(_args: argparse.Namespace) -> int:
    if BUFFER.exists():
        BUFFER.unlink()
        print(f"[abort] 已删 {BUFFER}")
    else:
        print(f"[abort] 无 buffer 可删({BUFFER} 不存在)")
    return 0


# ───────────────────────── --commit ─────────────────────────
def _git(args: list[str], cwd: Path = REPO_ROOT, check: bool = True) -> str:
    res = subprocess.run(["git", *args], cwd=cwd,
                         capture_output=True, text=True)
    if check and res.returncode != 0:
        raise SystemExit(
            f"[commit] git {' '.join(args)} 失败:\n{res.stderr.strip()}"
        )
    return res.stdout


def _require_clean_tree() -> None:
    """SOP §3.4 第 4 条:工作树必须干净(允许 leg-geometry.yaml 自身已 dirty)。"""
    out = _git(["status", "--porcelain"]).strip()
    if not out:
        return
    yaml_rel = str(YAML_PATH.relative_to(REPO_ROOT))
    dirty = [ln for ln in out.splitlines() if yaml_rel not in ln]
    if dirty:
        msg = "\n".join(dirty)
        raise SystemExit(
            f"[commit] 工作树不干净(SOP §3.4 第 4 条),先 stash 或提交:\n{msg}"
        )


def _resolve_operator(cli_operator: str | None) -> str:
    if cli_operator:
        return cli_operator
    env_op = os.environ.get("CALIB_OPERATOR")
    if env_op:
        return env_op
    user = getpass.getuser()
    return f"{user} (firmware) <{user}@robot-dog.local>"


def _load_yaml_roundtrip(path: Path):
    try:
        from ruamel.yaml import YAML  # type: ignore
    except ImportError:
        raise SystemExit(
            "[commit] 需要 ruamel.yaml(SOP §10.1 c,保留 yaml 注释/锚点):\n"
            "    pip install ruamel.yaml\n"
            "    禁止 fallback PyYAML — 会把 leg-geometry.yaml 的注释全冲掉。"
        )
    yaml = YAML(typ="rt")
    yaml.preserve_quotes = True
    yaml.width = 4096                         # 不要自动折行
    with path.open("r", encoding="utf-8") as f:
        return yaml, yaml.load(f)


def _write_calibration_section(yaml_obj, doc, buf: dict, operator: str,
                               foot_tip_residual_mm: float | None,
                               breakdown: dict[str, float] | None,
                               fixture_plumb: dict[str, float] | None) -> None:
    """SOP §3.2 字段集严格写入。calibration_hash 字段先占位 'sha256:PENDING',
    --commit 末尾用 gen_cal_hash.py 算出后再回填。"""
    from ruamel.yaml.comments import CommentedMap

    cal = doc.get("calibration")
    if cal is None:
        cal = CommentedMap()
        doc["calibration"] = cal

    cal["calibration_timestamp"] = _utcnow_iso()
    cal["operator"] = operator
    cal["fixture_serial"] = buf["fixture_serial"]

    zo = CommentedMap()
    for j in JOINTS:
        zo[j] = round(float(buf["samples"][j]["motor_deg"]), 4)  # yaml 字面 4 位,
                                                                  # hash 用 f32 全精度
    cal["zero_offsets_deg"] = zo

    meta = CommentedMap()
    meta["samples_per_joint"] = SAMPLES_PER_JOINT
    meta["sample_method"] = SAMPLE_METHOD
    if fixture_plumb:
        m = CommentedMap()
        for j, v in fixture_plumb.items():
            m[j] = float(v)
        meta["fixture_plumb_residual_deg"] = m
    if foot_tip_residual_mm is not None:
        meta["foot_tip_residual_mm"] = float(foot_tip_residual_mm)
    if breakdown:
        b = CommentedMap()
        for k, v in breakdown.items():
            b[k] = float(v)
        meta["joint_angle_error_breakdown_deg"] = b
    cal["capture_metadata"] = meta

    cal["calibration_hash"] = "sha256:PENDING"     # gen_cal_hash 算完回填
    cal["schema_version"] = "1.0"


def _regenerate_hash_header() -> str:
    """跑 gen_cal_hash.py 重算 hash + 写 cal_hash.gen.h,返回新 hash 字符串。"""
    res = subprocess.run(
        [sys.executable, str(GEN_HASH),
         "--yaml", str(YAML_PATH),
         "--out",  str(CAL_HEADER)],
        capture_output=True, text=True,
    )
    if res.returncode != 0:
        raise SystemExit(
            "[commit] gen_cal_hash.py 失败:\n"
            f"  stdout: {res.stdout}\n  stderr: {res.stderr}"
        )
    # 从生成的 header 里读 EXPECTED_CALIB_HASH 字面值
    txt = CAL_HEADER.read_text(encoding="utf-8")
    for line in txt.splitlines():
        if line.startswith("#define EXPECTED_CALIB_HASH ") and " HEX" not in line:
            # 形如 `#define EXPECTED_CALIB_HASH      "sha256:..."`
            return line.split('"')[1]
    raise SystemExit("[commit] 解析 cal_hash.gen.h 失败,EXPECTED_CALIB_HASH 字面值未找到")


def _patch_yaml_hash(yaml_obj, doc, real_hash: str) -> None:
    doc["calibration"]["calibration_hash"] = real_hash


def cmd_commit(args: argparse.Namespace) -> int:
    buf = _load_buffer()
    samples = buf.get("samples") or {}
    missing = [j for j in JOINTS if j not in samples]
    if missing:
        sys.stderr.write(f"[commit] 缺关节: {missing}\n")
        return 2

    fixture = args.fixture_serial or buf.get("fixture_serial")
    if not fixture:
        sys.stderr.write(
            "[commit] 缺 fixture_serial(SOP §1.2);"
            "--commit --fixture-serial CAL-LFv2-NNN 或先 --capture 时带过\n"
        )
        return 2
    buf["fixture_serial"] = fixture

    operator = _resolve_operator(args.operator)

    # SOP §3.4 第 4 条:工作树要干净(允许 yaml 已 dirty)
    if not args.skip_git:
        _require_clean_tree()

    # 读 yaml round-trip → 写 calibration: → 算 hash → 回填 hash
    yaml_obj, doc = _load_yaml_roundtrip(YAML_PATH)
    _write_calibration_section(
        yaml_obj, doc, buf, operator,
        foot_tip_residual_mm=args.foot_tip_residual_mm,
        breakdown=_parse_breakdown(args.breakdown),
        fixture_plumb=_parse_breakdown(args.fixture_plumb),
    )
    with YAML_PATH.open("w", encoding="utf-8") as f:
        yaml_obj.dump(doc, f)

    real_hash = _regenerate_hash_header()
    _patch_yaml_hash(yaml_obj, doc, real_hash)
    with YAML_PATH.open("w", encoding="utf-8") as f:
        yaml_obj.dump(doc, f)

    print(f"[commit] yaml 写入 calibration: section,hash={real_hash[:24]}...")
    print(f"[commit] cal_hash.gen.h 已重生成 → {CAL_HEADER.relative_to(REPO_ROOT)}")

    if args.skip_git:
        print("[commit] --skip-git 已传,跳过 git commit;buffer 保留")
        return 0

    # SOP §3.4 第 1 条:diff 只能动 leg-geometry.yaml + cal_hash.gen.h
    diff = _git(["diff", "--name-only"]).strip().splitlines()
    expected = {
        str(YAML_PATH.relative_to(REPO_ROOT)),
        str(CAL_HEADER.relative_to(REPO_ROOT)),
    }
    extra = set(diff) - expected
    if extra:
        raise SystemExit(
            f"[commit] git diff 涉及非预期文件,拒绝提交:{sorted(extra)}"
        )

    short = real_hash[len("sha256:"):][:12]
    foot_line = (f"foot-tip residual: {args.foot_tip_residual_mm:.3f} mm "
                 f"(budget ±0.1)" if args.foot_tip_residual_mm is not None
                 else "foot-tip residual: <not measured, run §4.2 VAL-*>")
    msg = (
        f"calib(leg-LF): zero offsets refresh fixture={fixture} hash={short}\n\n"
        f"operator: {operator}\n"
        f"timestamp: {doc['calibration']['calibration_timestamp']}\n"
        f"{foot_line}\n"
    )
    _git(["add", str(YAML_PATH.relative_to(REPO_ROOT)),
                 str(CAL_HEADER.relative_to(REPO_ROOT))])
    _git(["commit", "-m", msg])
    print("[commit] git commit 完成")

    BUFFER.unlink()
    print(f"[commit] buffer 清理 → {BUFFER}")
    return 0


def _parse_breakdown(spec: str | None) -> dict[str, float] | None:
    """k=v,k=v 形式 → dict[float]。空串/None 返 None。"""
    if not spec:
        return None
    out: dict[str, float] = {}
    for kv in spec.split(","):
        kv = kv.strip()
        if not kv:
            continue
        k, _, v = kv.partition("=")
        out[k.strip()] = float(v)
    return out


# ───────────────────────── CLI ─────────────────────────
def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        prog="calib_console.py",
        description="leg-LF v2 零位标定上位机(LF-FW-6,SOP §3.1)",
    )
    sub = ap.add_subparsers(dest="cmd", required=True)

    pc = sub.add_parser("--capture", help="单关节捕获 200 采样中位数",
                        prefix_chars="@")  # 让 --capture 自身只是 cmd 名
    # 注:argparse 不支持子命令名带 -- 前缀;我们在 main() 里自己 normalize。
    # 上面那 add_parser 永远不会被命中,真正解析见下面 normalize_argv。

    sub.add_parser("--status", help="看 buffer 状态", prefix_chars="@")
    sub.add_parser("--abort",  help="丢弃 buffer", prefix_chars="@")
    sub.add_parser("--commit", help="校验 → 写 yaml → 算 hash → git commit",
                   prefix_chars="@")

    # 自己解析,避免 argparse 跟 -- 子命令打架
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv or argv[0] not in ("--capture", "--status", "--abort", "--commit",
                                    "-h", "--help"):
        ap.print_help()
        return 2
    if argv[0] in ("-h", "--help"):
        _print_help()
        return 0

    cmd = argv[0]
    rest = argv[1:]

    if cmd == "--capture":
        cap = argparse.ArgumentParser(prog="calib_console.py --capture")
        cap.add_argument("joint", choices=JOINTS,
                         help="hip_abduction / hip_pitch / knee")
        cap.add_argument("--simulate", type=float, default=None,
                         help="VEC-* 自检用,所有 200 采样喂同一值")
        cap.add_argument("--device", type=str, default=None,
                         help="USB-CDC 串口路径,LF-FW-3 上电后启用")
        cap.add_argument("--fixture-serial", type=str, default=None,
                         help="同时记录夹具序列号到 buffer")
        return cmd_capture(cap.parse_args(rest))

    if cmd == "--status":
        return cmd_status(argparse.Namespace())

    if cmd == "--abort":
        return cmd_abort(argparse.Namespace())

    if cmd == "--commit":
        cm = argparse.ArgumentParser(prog="calib_console.py --commit")
        cm.add_argument("--fixture-serial", type=str, default=None,
                        help="若 --capture 阶段未带,本步必传")
        cm.add_argument("--operator", type=str, default=None,
                        help="操作员标识,缺省走 $CALIB_OPERATOR / getpass.getuser()")
        cm.add_argument("--foot-tip-residual-mm", type=float, default=None,
                        help="SOP §4.2 VAL-4 实测足端残差 mm")
        cm.add_argument("--breakdown", type=str, default=None,
                        help="§4.1.2 分项 k=v,k=v "
                             "(fixture_geometric / truth_sensor_inl / "
                             "feedback_resolution / operator_manual / total_linear)")
        cm.add_argument("--fixture-plumb", type=str, default=None,
                        help="§2.2 残差 hip_abduction=v,hip_pitch=v,knee=v")
        cm.add_argument("--skip-git", action="store_true",
                        help="只写 yaml 不提交(开发期 / 测试用)")
        return cmd_commit(cm.parse_args(rest))

    return 2


def _print_help() -> None:
    print(
        "calib_console.py — leg-LF v2 零位标定上位机(SOP §3.1)\n\n"
        "  --capture <joint> [--simulate <deg> | --device <path>] "
        "[--fixture-serial CAL-LFv2-NNN]\n"
        "                          单关节 200 采样中位数 → .calib_buffer.json\n"
        "  --status                查看当前 buffer\n"
        "  --abort                 丢弃 buffer\n"
        "  --commit [--fixture-serial S] [--operator OP] "
        "[--foot-tip-residual-mm V]\n"
        "           [--breakdown K=V,K=V] [--fixture-plumb K=V,K=V] [--skip-git]\n"
        "                          校验 → 写 yaml.calibration → 重算 hash → git commit\n"
    )


if __name__ == "__main__":
    sys.exit(main())
