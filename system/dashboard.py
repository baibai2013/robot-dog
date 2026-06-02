#!/usr/bin/env python3
"""
Robot Dog Co. — Live Dashboard
Run: python system/dashboard.py
Open: http://localhost:8888       (老视图 M0/M1/M2,绑 state.yaml + roadmap.yaml)
      http://localhost:8888/lf    (LF-* leg v2 实时进度,绑 plan-leg-lf-v2.md + log.md)
"""

import json
import re
import html as html_mod
from datetime import datetime, date
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import urlparse, parse_qs, quote

import yaml

ROOT = Path(__file__).parent.parent
STATE_FILE   = ROOT / "system" / "state.yaml"
ROADMAP_FILE = ROOT / "roadmap" / "roadmap.yaml"
LOG_FILE     = ROOT / "shared" / "reports" / "log.md"
PLAN_FILE    = ROOT / "shared" / "plan-leg-lf-v2.md"
STYLE_ANCHOR = ROOT / "prd" / "refs" / "style_anchor.md"

# ── data (老视图 — 不动) ──────────────────────────────────────────────────────

def load_data():
    with open(STATE_FILE)  as f: state   = yaml.safe_load(f)
    with open(ROADMAP_FILE) as f: roadmap = yaml.safe_load(f)

    tasks_state = state.get("tasks", {})
    total = len(tasks_state)
    done  = sum(1 for t in tasks_state.values() if t.get("status") == "done")

    milestones = []
    for mid, m in roadmap["milestones"].items():
        tasks = []
        for t in m.get("tasks", []):
            tid = t["id"]
            s   = tasks_state.get(tid, {})
            tasks.append({
                "id":         tid,
                "name":       t["name"],
                "domain":     t.get("domain", "—"),
                "status":     s.get("status", "pending"),
                "started":    s.get("started_at", ""),
                "completed":  s.get("completed_at", ""),
                "gate":       t.get("gate", False),
                "notes":      s.get("notes", ""),
            })
        m_done = sum(1 for t in tasks if t["status"] == "done")
        milestones.append({
            "id": mid, "name": m["name"],
            "done": m_done, "total": len(tasks),
            "tasks": tasks,
        })

    blocked = [t for m in milestones for t in m["tasks"] if t["status"] == "blocked_human"]
    active  = [t for m in milestones for t in m["tasks"] if t["status"] == "in_progress"]

    log_lines = []
    if LOG_FILE.exists():
        lines = LOG_FILE.read_text().splitlines()
        log_lines = [l for l in lines if l.startswith("[")][-20:][::-1]

    return {
        "project":    state.get("project", "robot-dog"),
        "updated":    state.get("last_updated", "—"),
        "total":      total,
        "done":       done,
        "pct":        int(done / total * 100) if total else 0,
        "milestones": milestones,
        "blocked":    blocked,
        "active":     active,
        "log":        log_lines,
        "now":        datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    }

# ── HTML (老视图) ────────────────────────────────────────────────────────────

STATUS_META = {
    "done":          ("✅", "#22c55e", "完成"),
    "in_progress":   ("⚡", "#3b82f6", "进行中"),
    "blocked_human": ("🔶", "#f59e0b", "等待审批"),
    "approved":      ("✅", "#22c55e", "已审批"),
    "ready":         ("🟢", "#06b6d4", "就绪"),
    "pending":       ("⬜", "#4b5563", "待解锁"),
    "failed":        ("❌", "#ef4444", "失败"),
}

DOMAIN_COLOR = {
    "mechanical":      "#8b5cf6",
    "electronics":     "#06b6d4",
    "hardware":        "#06b6d4",
    "firmware":        "#f59e0b",
    "simulation":      "#22c55e",
    "algorithm":       "#10b981",
    "testing":         "#ec4899",
    "integration":     "#ec4899",
    "cost":            "#eab308",
    "product_manager": "#f97316",
    "pm":              "#6b7280",
    "human":           "#f97316",
}

def render(d):
    def badge(status):
        icon, color, label = STATUS_META.get(status, ("?", "#6b7280", status))
        pulse = 'class="pulse"' if status == "in_progress" else ""
        return f'<span {pulse} style="background:{color}22;color:{color};border:1px solid {color}44" class="badge">{icon} {label}</span>'

    def domain_tag(domain):
        color = DOMAIN_COLOR.get(domain, "#6b7280")
        return f'<span style="background:{color}22;color:{color}" class="domain-tag">{domain}</span>'

    def progress_bar(done, total, color="#6366f1"):
        pct = int(done / total * 100) if total else 0
        return f'''
        <div class="progress-track">
          <div class="progress-fill" style="width:{pct}%;background:{color}"></div>
        </div>
        <span class="progress-label">{done}/{total}</span>'''

    blocked_html = ""
    if d["blocked"]:
        items = "".join(f'''
          <div class="blocked-item">
            <span class="blocked-id">{t["id"]}</span>
            <span class="blocked-name">{t["name"]}</span>
            <span class="blocked-hint">→ 在 system/state.yaml 中将此任务设为 <code>approved</code></span>
          </div>''' for t in d["blocked"])
        blocked_html = f'<div class="alert-box"><div class="alert-title">⚠️ 需要你的决策</div>{items}</div>'

    active_html = ""
    if d["active"]:
        items = "".join(f'''
          <div class="active-item">
            <span class="active-dot"></span>
            <span>{t["id"]}</span> — <span style="color:#94a3b8">{t["name"]}</span>
            {domain_tag(t["domain"])}
          </div>''' for t in d["active"])
        active_html = f'<div class="active-box"><div class="active-title">⚡ 正在工作</div>{items}</div>'

    milestones_html = ""
    for m in d["milestones"]:
        all_done = m["done"] == m["total"] and m["total"] > 0
        m_color = "#22c55e" if all_done else "#6366f1"
        tasks_html = "".join(f'''
          <tr class="task-row">
            <td class="task-id">{t["id"]}</td>
            <td>{t["name"]}</td>
            <td>{domain_tag(t["domain"])}</td>
            <td>{badge(t["status"])}</td>
            <td class="task-meta">{"🔑" if t["gate"] else ""}</td>
            <td class="task-meta" style="color:#64748b">{(t["completed"] or t["started"] or "")[:16]}</td>
          </tr>''' for t in m["tasks"])
        milestones_html += f'''
        <div class="milestone-card">
          <div class="milestone-header">
            <span class="milestone-id">{m["id"]}</span>
            <span class="milestone-name">{m["name"]}</span>
            <div class="milestone-progress">
              {progress_bar(m["done"], m["total"], m_color)}
            </div>
          </div>
          <table class="task-table">
            <thead><tr>
              <th>ID</th><th>任务</th><th>部门</th><th>状态</th><th></th><th>时间</th>
            </tr></thead>
            <tbody>{tasks_html}</tbody>
          </table>
        </div>'''

    log_html = "".join(
        f'<div class="log-line">{html_mod.escape(line)}</div>' for line in d["log"]
    ) or '<div class="log-line" style="color:#4b5563">暂无记录</div>'

    return f"""<!DOCTYPE html>
<html lang="zh">
<head>
  <meta charset="UTF-8">
  <meta http-equiv="refresh" content="8">
  <title>Robot Dog Co. — Dashboard</title>
  <style>{COMMON_CSS}</style>
</head>
<body>

<div class="header">
  <div class="logo">🤖 Robot Dog <span>Co.</span></div>
  <div class="header-meta">
    <div><span class="live-dot"></span>自动刷新 · 每 8 秒</div>
    <div>最后更新: {d["now"]}</div>
  </div>
</div>

<div class="nav-tabs">
  <a class="tab tab-active" href="/">📊 M0/M1/M2 老视图</a>
  <a class="tab" href="/lf">🦵 LF-* leg v2 实时进度</a>
</div>

{assembly_preview_block()}

<div class="overall-card">
  <div>
    <div class="overall-label">总体进度</div>
    <div class="overall-pct">{d["pct"]}%</div>
    <div class="overall-sub">{d["done"]} / {d["total"]} 任务完成</div>
  </div>
  <div class="overall-bar">
    <div class="overall-track">
      <div class="overall-fill" style="width:{d["pct"]}%"></div>
    </div>
  </div>
  <div style="text-align:right;font-size:.8rem;color:#475569">
    <div>项目: <span style="color:#a5b4fc">{d["project"]}</span></div>
    <div>状态更新: {d["updated"]}</div>
  </div>
</div>

{blocked_html}
{active_html}

<div style="font-size:.75rem;color:#475569;margin-bottom:12px;font-weight:600;
            text-transform:uppercase;letter-spacing:.08em;">
  里程碑与任务
</div>

{milestones_html}

<div class="log-card">
  <div class="log-title">📋 活动日志</div>
  {log_html}
</div>

<div style="text-align:center;margin-top:24px;font-size:.75rem;color:#1e293b">
  robot-dog · local dashboard · python system/dashboard.py
</div>

</body></html>"""

# ── LF-* 视图 ────────────────────────────────────────────────────────────────

DOMAIN_OF = {
    "MECH": "mechanical",
    "HW":   "hardware",
    "FW":   "firmware",
    "ALGO": "algorithm",
    "TEST": "testing",
    "COST": "cost",
    "PRD":  "product_manager",
}

# 常量:任务 → Phase 归属(用于顶部 Phase 状态条聚合)
TASK_PHASE = {
    # Phase 0
    "LF-PRD-3": 0,
    # Phase 1
    "LF-MECH-design-1": 1,
    "LF-PRD-1": 1, "LF-PRD-2": 1,
    # Phase 2
    "LF-MECH-2v2": 2, "LF-MECH-3v2": 2, "LF-MECH-4v2": 2,
    "LF-MECH-1": 2,
    # Phase 3
    "LF-MECH-asm-v2": 3, "LF-MECH-2": 3, "LF-MECH-3": 3, "LF-MECH-4": 3,
    # Phase 4(verify + 美学 gate)
    "LF-MECH-7": 4, "LF-TEST-0": 4,
    # Phase 5(打样 + e2e)
    "LF-MECH-5": 5, "LF-MECH-6": 5, "LF-FW-6": 5,
    "LF-FW-5":  5, "LF-TEST-3": 5, "LF-TEST-1": 5, "LF-TEST-2": 5,
    "LF-FW-1":  5, "LF-FW-2": 5, "LF-FW-3": 5, "LF-FW-4": 5,
    "LF-HW-1":  5, "LF-HW-2": 5, "LF-HW-3": 5, "LF-HW-4": 5, "LF-HW-5": 5,
    "LF-ALGO-1": 5, "LF-ALGO-2": 5, "LF-ALGO-3": 5, "LF-ALGO-4": 5, "LF-ALGO-5": 5,
    "LF-COST-1": 5, "LF-COST-2": 5,
}

PHASE_DEFS = [
    (0, "Phase 0 · 参考图 + 风格锚",       "user signoff"),
    (1, "Phase 1 · 关节模组复用",          "Dave + 大法师"),
    (2, "Phase 2 · Link 工业级 3 变体",    "Dave"),
    (3, "Phase 3 · 装配 + Joint API",      "Dave"),
    (4, "Phase 4 · 4 层 verify + 美学",    "Dave + 狐妖 + user + PM"),
    (5, "Phase 5 · 打样 + e2e 6/25",       "全员"),
]

LF_STATUS_META = {
    "done":        ("✅", "#22c55e", "完成"),
    "in_progress": ("⚡", "#3b82f6", "进行中"),
    "todo":        ("⬜", "#64748b", "未开始"),
    "overdue":     ("🔥", "#ef4444", "已逾期"),
    "waitsign":    ("✍️", "#f59e0b", "等签字"),
    "blocked":     ("🔶", "#f59e0b", "阻塞"),
}

def task_domain(tid: str) -> str:
    parts = tid.split("-")
    if len(parts) >= 2 and parts[0] == "LF":
        return DOMAIN_OF.get(parts[1], "?")
    return "?"

def parse_deadline(s: str) -> str:
    if not s: return ""
    m = re.search(r"(20\d{2}-\d{1,2}-\d{1,2})", s)
    if m:
        try:
            y, mo, d = m.group(1).split("-")
            return f"{int(y):04d}-{int(mo):02d}-{int(d):02d}"
        except Exception:
            pass
    m = re.search(r"\b(\d{1,2})/(\d{1,2})\b", s)
    if m:
        mo, d = int(m.group(1)), int(m.group(2))
        # 假设当年 2026
        return f"2026-{mo:02d}-{d:02d}"
    return ""

LF_ID_RE = re.compile(r"\bLF-(?:MECH|HW|FW|ALGO|TEST|COST|PRD)(?:-[a-z0-9-]+)?(?:-\d+|-\d+v\d+|-design-\d+|-asm-v\d+|v\d+)?\b")

def parse_plan():
    """ 扫 plan §5/§10/§11/§12,返回 list[dict] """
    if not PLAN_FILE.exists():
        return []
    text = PLAN_FILE.read_text(encoding="utf-8")
    tasks = {}

    # Pattern §5.* 子任务表(列 = 子任务 / 产物 / Deadline)
    # 形如 `| LF-MECH-1 leg-geometry.yaml 升 v2.0(...) | path | 2026-05-26 |`
    pat_a = re.compile(
        r"^\|\s*\*?\*?(LF-[A-Z]+-(?:[a-z0-9]+(?:-[a-z0-9]+)*))\*?\*?\s+([^|]+?)\s*\|\s*([^|]+?)\s*\|\s*(20\d{2}-\d{2}-\d{2}|\d{1,2}/\d{1,2})\s*\|"
    )
    # Pattern §12.3.2 表(列 = ID / 名称 / Owner / Deadline / 依赖 / 阻塞)
    pat_b = re.compile(
        r"^\|\s*\*\*(LF-[A-Z]+-[a-zA-Z0-9-]+)\*\*\s*\|\s*([^|]+?)\s*\|\s*([^|]+?)\s*\|\s*(20\d{2}-\d{2}-\d{2}|\d{1,2}/\d{1,2})\s*\|"
    )

    for line in text.splitlines():
        if not line.lstrip().startswith("|"):
            continue
        m = pat_b.match(line)
        if m:
            tid = m.group(1)
            tasks[tid] = {
                "id": tid,
                "subject": m.group(2).strip().lstrip("*").rstrip("*"),
                "owner": m.group(3).strip(),
                "deadline": parse_deadline(m.group(4)),
                "domain": task_domain(tid),
                "section": "§12.3.2",
            }
            continue
        m = pat_a.match(line)
        if m:
            tid = m.group(1).rstrip(".")
            if tid in tasks:
                continue
            tasks[tid] = {
                "id": tid,
                "subject": m.group(2).strip(),
                "deadline": parse_deadline(m.group(4)),
                "domain": task_domain(tid),
                "section": "§5.x",
            }

    # §10.1 LF-ALGO-5 — 文字段落,deadline 5/27
    if "LF-ALGO-5" not in tasks:
        tasks["LF-ALGO-5"] = {
            "id": "LF-ALGO-5",
            "subject": "jerk-limit ↔ workspace-clamp 仲裁(IK 流水线接口)",
            "deadline": "2026-05-27",
            "domain": "algorithm",
            "section": "§10.1",
        }
    # §10.2 LF-MECH-6 + LF-FW-6 — 文字段落,deadline 6/05
    if "LF-MECH-6" not in tasks:
        tasks["LF-MECH-6"] = {
            "id": "LF-MECH-6",
            "subject": "calibration_hash 标定流程 SOP(机械侧)",
            "deadline": "2026-06-05",
            "domain": "mechanical",
            "section": "§10.2",
        }
    if "LF-FW-6" not in tasks:
        tasks["LF-FW-6"] = {
            "id": "LF-FW-6",
            "subject": "calibration_hash 启动校验(固件侧)",
            "deadline": "2026-06-05",
            "domain": "firmware",
            "section": "§10.2",
        }
    # §11.2 LF-MECH-7,§11.3 LF-TEST-0
    if "LF-MECH-7" not in tasks:
        tasks["LF-MECH-7"] = {
            "id": "LF-MECH-7",
            "subject": "v2 CAD 四层验证 + 美学 gate(Layer A/B/C/D)",
            "deadline": "2026-06-07",
            "domain": "mechanical",
            "section": "§11.2",
        }
    if "LF-TEST-0" not in tasks:
        tasks["LF-TEST-0"] = {
            "id": "LF-TEST-0",
            "subject": "CAD 视觉验收(打样前 Layer B 评分)",
            "deadline": "2026-06-06",
            "domain": "testing",
            "section": "§11.3",
        }

    # §12.3.3 deadline 修订(覆盖)
    overrides = {
        "LF-MECH-7": "2026-06-07",  # 5/30 → 6/05-07
        "LF-TEST-0": "2026-06-06",  # 5/31 → 6/06
        "LF-MECH-5": "2026-06-09",  # 6/02 → 6/09
    }
    for tid, dl in overrides.items():
        if tid in tasks:
            tasks[tid]["deadline"] = dl
            tasks[tid]["section"] = (tasks[tid].get("section", "") + " +§12.3.3").strip()

    # §12.3.1 LF-MECH-2/3/4 标记为 alpha-done(产物降级,不撤销)
    for tid in ("LF-MECH-2", "LF-MECH-3", "LF-MECH-4"):
        if tid in tasks:
            tasks[tid]["alpha_done"] = True

    return list(tasks.values())


def parse_log():
    """
    扫 shared/reports/log.md,返回:
      done_tids: dict[tid] = {date: 'YYYY-MM-DD', artifacts: [path,...], summary: str}
      prep_artifacts: list[(name, path)]  # Phase 1 预备件(Dave 5/21 EOD 三件)

    严格匹配策略(避免把"消费 LF-X-N"的引用误标 done):
      A. parens 内 (LF-X-N ...) 形式
      B. bullet 行首 "- LF-X-N <space|:>"
      C. 日期前缀 "YYYY-MM-DD LF-X-N [domain]"
      D. range 形式 "LF-HW-1..5"
    """
    if not LOG_FILE.exists():
        return {}, []
    raw = LOG_FILE.read_text(encoding="utf-8")
    lines = raw.splitlines()

    artifact_re = re.compile(r"\b((?:domains|shared|prd|firmware|electronics|mechanical|simulation|system|roadmap)/[A-Za-z0-9_./\-]+\.(?:md|step|py|c|h|yaml|yml|json|csv|pdf|txt|log|jpg|png))")
    date_re = re.compile(r"(20\d{2}-\d{2}-\d{2})")
    id_in_paren  = re.compile(r"\(([^)]*?\bLF-(?:MECH|HW|FW|ALGO|TEST|COST|PRD)-[a-zA-Z0-9-]+(?:\s+[^)]*)?)\)")
    id_at_bullet = re.compile(r"^\s*-\s+(LF-(?:MECH|HW|FW|ALGO|TEST|COST|PRD)-[a-zA-Z0-9-]+)\b")
    id_dateprefix = re.compile(r"^\s*20\d{2}-\d{2}-\d{2}\s+(LF-(?:MECH|HW|FW|ALGO|TEST|COST|PRD)-[a-zA-Z0-9-]+)\b")
    id_range = re.compile(r"\b(LF-(?:MECH|HW|FW|ALGO|TEST|COST|PRD))-(\d+)\.\.(\d+)\b")
    id_extract = re.compile(r"\bLF-(?:MECH|HW|FW|ALGO|TEST|COST|PRD)-[a-zA-Z0-9-]+\b")

    valid_id_filter = lambda tid: re.match(
        r"^LF-(MECH|HW|FW|ALGO|TEST|COST|PRD)-(\d+(v\d+)?|design-\d+|asm-v\d+)$", tid
    ) is not None

    done = {}
    cur_date = ""

    for i, line in enumerate(lines):
        dm = date_re.search(line)
        if dm:
            cur_date = dm.group(1)
        # 先做 range 展开,得到一组候选 done id
        ids_clean = set()
        for m in id_range.finditer(line):
            prefix, lo, hi = m.group(1), int(m.group(2)), int(m.group(3))
            for n in range(lo, hi + 1):
                cand = f"{prefix}-{n}"
                if valid_id_filter(cand):
                    ids_clean.add(cand)
        # parens 形式
        for m in id_in_paren.finditer(line):
            for tid in id_extract.findall(m.group(1)):
                if valid_id_filter(tid):
                    ids_clean.add(tid)
        # bullet 行首
        m = id_at_bullet.match(line)
        if m and valid_id_filter(m.group(1)):
            ids_clean.add(m.group(1))
        # date 前缀
        m = id_dateprefix.match(line)
        if m and valid_id_filter(m.group(1)):
            ids_clean.add(m.group(1))
        if not ids_clean:
            continue
        # 块艺术品收集:本行 + 后续 5 行(直到下一个 [date] / 段标题)
        block = [line]
        for j in range(i + 1, min(i + 8, len(lines))):
            l = lines[j]
            if (l.startswith("[") and date_re.search(l)) or l.startswith("## ") or l.startswith("# "):
                break
            block.append(l)
        block_text = "\n".join(block)
        arts = list(dict.fromkeys(artifact_re.findall(block_text)))[:6]
        d = dm.group(1) if dm else cur_date
        for tid in ids_clean:
            entry = done.get(tid)
            if entry is None or (d and d > entry.get("date", "")):
                summary = line.strip().lstrip("[").rstrip()[:200]
                done[tid] = {"date": d, "artifacts": arts, "summary": summary}
            else:
                merged = list(dict.fromkeys(entry["artifacts"] + arts))[:6]
                entry["artifacts"] = merged

    # Phase 1 预备件特别拉:5/21 mechanical (Dave) Phase 1 预备件 EOD —
    # 三件 qdd-envelope.md / parts-candidates.md / leg-link-surface-plan.md
    prep = []
    for name, path in [
        ("qdd-envelope.md",        "shared/qdd-envelope.md"),
        ("parts-candidates.md",    "shared/parts-candidates.md"),
        ("leg-link-surface-plan.md","shared/leg-link-surface-plan.md"),
    ]:
        full = ROOT / path
        if full.exists():
            prep.append((name, path))
    return done, prep


def parse_phase0():
    """ 看 style_anchor.md 签字槽是否填写;deadline LF-PRD-3 = 5/23 """
    sig_filled = False
    user = "—"
    if STYLE_ANCHOR.exists():
        text = STYLE_ANCHOR.read_text(encoding="utf-8")
        # 槽:- **签字日期**:________________
        m = re.search(r"签字日期[\*\:：\s]+([^\n_]{2,40})", text)
        if m:
            v = m.group(1).strip().strip("*").strip(":").strip("：").strip()
            if v and "_" not in v and "(飞书" not in v:
                sig_filled = True
        # 签字人
        m2 = re.search(r"签字人[\*\:：\s]+([^\n_]{2,40})", text)
        if m2:
            v = m2.group(1).strip().strip("*").strip(":").strip("：").strip()
            if v and "_" not in v and v not in ("(飞书 user)",):
                user = v
        # 任意一项 [x] 勾选 → 已签
        if re.search(r"^\s*-\s*\[x\]", text, re.M):
            sig_filled = True
    return {
        "status":   "SIGNED" if sig_filled else "WAIT_USER_SIGNOFF",
        "deadline": "2026-05-23",
        "signer":   user,
        "anchor":   "prd/refs/style_anchor.md",
    }


def lf_status_for(task: dict, done_map: dict, phase0: dict, today: str) -> str:
    tid = task["id"]
    # Phase 0 卡门特殊处理
    if tid == "LF-PRD-3":
        if tid in done_map and phase0["status"] == "SIGNED":
            return "done"
        return "waitsign" if phase0["status"] == "WAIT_USER_SIGNOFF" else "done"
    # alpha-done
    if task.get("alpha_done") and tid in done_map:
        return "done"  # 注:这是 α 件,UI 标 hint
    if tid in done_map:
        return "done"
    dl = task.get("deadline", "")
    if dl and dl < today:
        return "overdue"
    return "todo"


def load_lf():
    today = date.today().isoformat()
    tasks = parse_plan()
    done_map, prep_artifacts = parse_log()
    phase0 = parse_phase0()

    # status enrich
    for t in tasks:
        st = lf_status_for(t, done_map, phase0, today)
        t["status"] = st
        if t["id"] in done_map:
            d = done_map[t["id"]]
            t["completed_date"] = d["date"]
            t["artifacts"] = d["artifacts"]
            t["log_summary"] = d["summary"]
        else:
            t["completed_date"] = ""
            t["artifacts"] = []
            t["log_summary"] = ""

    # 按 phase 聚合
    phase_counts = {p: {"done": 0, "total": 0} for p in range(6)}
    for t in tasks:
        ph = TASK_PHASE.get(t["id"], 5)
        phase_counts[ph]["total"] += 1
        if t["status"] == "done":
            phase_counts[ph]["done"] += 1

    # 按 domain 分组
    domain_groups = {}
    for t in tasks:
        domain_groups.setdefault(t["domain"], []).append(t)
    for d_, lst in domain_groups.items():
        lst.sort(key=lambda x: (x.get("deadline", "9999"), x["id"]))

    return {
        "tasks":         tasks,
        "done_map":      done_map,
        "prep":          prep_artifacts,
        "phase0":        phase0,
        "phase_counts":  phase_counts,
        "domain_groups": domain_groups,
        "today":         today,
        "now":           datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    }


# ── CSS(共享) ────────────────────────────────────────────────────────────────

COMMON_CSS = """
    *, *::before, *::after { box-sizing: border-box; margin: 0; padding: 0; }
    body {
      font-family: -apple-system, "SF Pro Display", "Segoe UI", sans-serif;
      background: #080b14;
      color: #e2e8f0;
      min-height: 100vh;
      padding: 24px;
    }
    a { color: inherit; text-decoration: none; }
    code { font-family: "SF Mono", monospace; font-size: 0.8em;
            background: #1e293b; padding: 1px 6px; border-radius: 4px; }

    .header { display:flex; align-items:center; justify-content:space-between;
               margin-bottom:20px; }
    .logo { font-size:1.5rem; font-weight:700; letter-spacing:-0.5px; }
    .logo span { color:#6366f1; }
    .header-meta { font-size:.8rem; color:#475569; text-align:right; }
    .live-dot { display:inline-block; width:7px; height:7px; border-radius:50%;
                 background:#22c55e; margin-right:5px; animation:blink 2s infinite; }
    @keyframes blink { 0%,100%{opacity:1} 50%{opacity:.3} }

    .nav-tabs { display:flex; gap:4px; margin-bottom:20px; border-bottom:1px solid #1e293b; }
    .tab { padding:9px 16px; font-size:.85rem; color:#64748b; border-bottom:2px solid transparent;
           transition: all .15s; }
    .tab:hover { color:#a5b4fc; }
    .tab-active { color:#a5b4fc; border-bottom-color:#6366f1; font-weight:600; }

    .overall-card {
      background: linear-gradient(135deg, #1e1b4b 0%, #1a1d2e 100%);
      border: 1px solid #312e81;
      border-radius: 14px; padding: 20px 24px;
      margin-bottom: 20px;
      display: flex; align-items: center; gap: 24px;
    }
    .overall-label { font-size:.85rem; color:#818cf8; font-weight:500; }
    .overall-pct { font-size:2.5rem; font-weight:800; color:#a5b4fc; line-height:1; }
    .overall-sub { font-size:.8rem; color:#6366f1; margin-top:3px; }
    .overall-bar { flex:1; }
    .overall-track { height:10px; background:#1e293b; border-radius:10px; overflow:hidden; }
    .overall-fill { height:100%; border-radius:10px;
                     background: linear-gradient(90deg, #6366f1, #8b5cf6);
                     transition: width .6s ease; }

    .alert-box { background:#1c1407; border:1px solid #92400e44;
                  border-left: 3px solid #f59e0b;
                  border-radius:10px; padding:16px 20px; margin-bottom:16px; }
    .alert-title { color:#f59e0b; font-weight:600; font-size:.85rem;
                    margin-bottom:10px; }
    .blocked-item { display:flex; align-items:center; gap:10px;
                     padding:6px 0; border-top:1px solid #92400e22; font-size:.85rem; }
    .blocked-id { color:#fbbf24; font-family:monospace; font-size:.8rem;
                   background:#2d1f00; padding:2px 8px; border-radius:4px; min-width:180px; }
    .blocked-name { flex:1; }
    .blocked-hint { color:#6b7280; font-size:.78rem; }
    .active-box { background:#071c1c; border:1px solid #065f4644;
                   border-left: 3px solid #06b6d4;
                   border-radius:10px; padding:16px 20px; margin-bottom:16px; }
    .active-title { color:#06b6d4; font-weight:600; font-size:.85rem; margin-bottom:10px; }
    .active-item { display:flex; align-items:center; gap:10px;
                    font-size:.85rem; padding:4px 0; }
    .active-dot { width:8px; height:8px; border-radius:50%; background:#3b82f6;
                   animation: pulse-dot 1.5s infinite; flex-shrink:0; }
    @keyframes pulse-dot { 0%,100%{transform:scale(1);opacity:1} 50%{transform:scale(1.4);opacity:.6} }

    .badge { font-size:.75rem; padding:3px 9px; border-radius:20px;
              font-weight:500; white-space:nowrap; display:inline-block; }
    .pulse { animation: pulse-badge 1.5s infinite; }
    @keyframes pulse-badge { 0%,100%{opacity:1} 50%{opacity:.6} }
    .domain-tag { font-size:.72rem; padding:2px 8px; border-radius:4px;
                   font-weight:500; white-space:nowrap; display:inline-block; }

    .milestone-card {
      background: #0f1626; border: 1px solid #1e293b;
      border-radius: 12px; margin-bottom: 16px; overflow: hidden;
    }
    .milestone-header {
      display: flex; align-items: center; gap: 14px;
      padding: 14px 20px; background: #111827;
      border-bottom: 1px solid #1e293b;
    }
    .milestone-id { font-size:.75rem; font-weight:700; color:#6366f1;
                     background:#1e1b4b; padding:3px 10px; border-radius:6px; }
    .milestone-name { font-weight:600; font-size:.95rem; flex:1; }
    .milestone-progress { display:flex; align-items:center; gap:10px; }
    .progress-track { width:100px; height:6px; background:#1e293b;
                       border-radius:6px; overflow:hidden; }
    .progress-fill { height:100%; border-radius:6px; transition:width .5s ease; }
    .progress-label { font-size:.78rem; color:#64748b; white-space:nowrap; }

    .task-table { width:100%; border-collapse:collapse; font-size:.83rem; }
    .task-table th { padding:8px 16px; text-align:left; color:#475569;
                      font-weight:500; font-size:.75rem; text-transform:uppercase;
                      letter-spacing:.05em; border-bottom:1px solid #1e293b; }
    .task-row { border-bottom:1px solid #0f172a; }
    .task-row:last-child { border-bottom:none; }
    .task-row:hover { background:#111827; }
    .task-table td { padding:10px 16px; vertical-align:top; }
    .task-id { font-family:monospace; font-size:.78rem; color:#6366f1; white-space:nowrap; }
    .task-meta { color:#475569; font-size:.78rem; white-space:nowrap; }

    .log-card { background:#0f1626; border:1px solid #1e293b;
                 border-radius:12px; padding:16px 20px; margin-top:20px; }
    .log-title { font-size:.85rem; font-weight:600; color:#475569;
                  margin-bottom:12px; text-transform:uppercase; letter-spacing:.08em; }
    .log-line { font-family:monospace; font-size:.78rem; color:#64748b;
                 padding:4px 0; border-bottom:1px solid #0f172a; word-break:break-all; }
    .log-line:first-child { color:#94a3b8; }

    /* LF view 专用 */
    .phase-bar { display:flex; gap:8px; margin-bottom:20px; flex-wrap:wrap; }
    .phase-pill { flex:1; min-width:150px; background:#0f1626; border:1px solid #1e293b;
                  border-radius:10px; padding:12px 14px; }
    .phase-pill.active { border-color:#3b82f6; background:#0f1a2e; }
    .phase-pill.complete { border-color:#22c55e; background:#0a1c12; }
    .phase-num { font-size:.7rem; color:#475569; letter-spacing:.1em; text-transform:uppercase; }
    .phase-name { font-size:.85rem; font-weight:600; color:#e2e8f0; margin:3px 0; }
    .phase-owner { font-size:.7rem; color:#64748b; }
    .phase-count { font-size:.78rem; color:#a5b4fc; margin-top:4px; }

    .signoff-banner {
      background: linear-gradient(135deg, #422006 0%, #2c1e0a 100%);
      border:1px solid #92400e; border-left:4px solid #f59e0b;
      border-radius:12px; padding:16px 20px; margin-bottom:20px;
      display:flex; align-items:center; gap:18px;
    }
    .signoff-banner.signed {
      background: linear-gradient(135deg, #052e16 0%, #0a1c12 100%);
      border-color:#16a34a; border-left-color:#22c55e;
    }
    .signoff-icon { font-size:2rem; }
    .signoff-body { flex:1; }
    .signoff-title { font-size:.95rem; font-weight:700; color:#fbbf24; margin-bottom:2px; }
    .signoff-banner.signed .signoff-title { color:#86efac; }
    .signoff-sub { font-size:.8rem; color:#94a3b8; }

    .domain-card { background:#0f1626; border:1px solid #1e293b; border-radius:12px;
                   margin-bottom:14px; overflow:hidden; }
    .domain-card-head { display:flex; align-items:center; gap:12px; padding:12px 18px;
                        background:#111827; border-bottom:1px solid #1e293b; }
    .domain-card-head .domain-tag { font-size:.78rem; padding:3px 10px; }
    .domain-card-head .count { color:#64748b; font-size:.78rem; margin-left:auto; }

    .artifact-link { display:inline-block; font-family:"SF Mono",monospace;
                     font-size:.72rem; padding:2px 7px; margin:1px 3px 1px 0;
                     background:#1e293b; color:#94a3b8; border-radius:4px; }
    .artifact-link:hover { background:#334155; color:#e2e8f0; }

    .subject-cell { color:#cbd5e1; font-size:.83rem; max-width:480px; }
    .deadline-cell { font-family:monospace; font-size:.78rem; }
    .deadline-cell.overdue { color:#fca5a5; }
    .deadline-cell.soon { color:#fbbf24; }
    .alpha-tag { font-size:.65rem; background:#3b1d1d; color:#fca5a5;
                 padding:1px 6px; border-radius:3px; margin-left:6px; }

    .file-view { background:#0f1626; border:1px solid #1e293b; border-radius:12px;
                 padding:20px; }
    .file-view pre { font-family:"SF Mono",monospace; font-size:.78rem; color:#cbd5e1;
                     white-space:pre-wrap; word-break:break-word; line-height:1.55; }
    .file-view .file-path { font-family:"SF Mono",monospace; font-size:.78rem;
                             color:#a5b4fc; margin-bottom:14px;
                             padding-bottom:10px; border-bottom:1px solid #1e293b; }

    .two-col { display:grid; grid-template-columns:1fr 1fr; gap:16px; margin-bottom:16px; }
    @media(max-width:800px) { .two-col { grid-template-columns:1fr; } }

    /* 装配预览区块 */
    .asm-preview-card {
      background: linear-gradient(135deg, #1a1338 0%, #0f1626 100%);
      border:1px solid #4c1d95; border-left:4px solid #8b5cf6;
      border-radius:14px; padding:18px 22px; margin-bottom:20px;
    }
    .asm-preview-head { margin-bottom:14px; }
    .asm-preview-title { font-size:1.05rem; font-weight:700; color:#c4b5fd; margin-bottom:4px; }
    .asm-preview-sub { font-size:.8rem; color:#94a3b8; line-height:1.7; }
    .asm-thumbs { display:grid; grid-template-columns: repeat(4, 1fr); gap:12px; margin-bottom:12px; }
    @media(max-width:800px) { .asm-thumbs { grid-template-columns: repeat(2, 1fr); } }
    .asm-thumb { display:block; background:#0a0d18; border:1px solid #1e293b;
                 border-radius:8px; overflow:hidden; transition:border-color .15s; }
    .asm-thumb:hover { border-color:#8b5cf6; }
    .asm-thumb img { width:100%; height:auto; display:block; aspect-ratio:1/1; object-fit:contain;
                     background:#fff; }
    .asm-thumb-cap { font-size:.72rem; color:#a5b4fc; padding:5px 10px;
                      text-align:center; background:#1e1b4b; text-transform:uppercase;
                      letter-spacing:.08em; }
    .asm-parts { font-size:.78rem; color:#64748b; padding-top:8px; border-top:1px solid #1e293b22; }
    .asm-parts-label { color:#475569; margin-right:6px; }
"""


def render_lf(d: dict) -> str:
    today = d["today"]
    p0 = d["phase0"]

    def lf_badge(status: str) -> str:
        icon, color, label = LF_STATUS_META.get(status, ("?", "#6b7280", status))
        pulse = ' class="pulse"' if status == "in_progress" else ""
        return (f'<span{pulse} style="background:{color}22;color:{color};'
                f'border:1px solid {color}44" class="badge">{icon} {label}</span>')

    def domain_tag(domain: str) -> str:
        color = DOMAIN_COLOR.get(domain, "#6b7280")
        return (f'<span style="background:{color}22;color:{color}" '
                f'class="domain-tag">{html_mod.escape(domain)}</span>')

    def deadline_cell(dl: str, status: str) -> str:
        if not dl: return '<span class="task-meta">—</span>'
        klass = "deadline-cell"
        if status == "overdue":
            klass += " overdue"
        elif status not in ("done",) and dl <= today:
            klass += " soon"
        return f'<span class="{klass}">{dl}</span>'

    def artifact_links(arts: list) -> str:
        if not arts: return ""
        out = []
        for p in arts:
            href = "/file?path=" + quote(p)
            label = p.split("/")[-1]
            out.append(f'<a class="artifact-link" href="{href}" '
                       f'title="{html_mod.escape(p)}">📄 {html_mod.escape(label)}</a>')
        return "".join(out)

    # Phase status bar
    phase_html_parts = []
    today_phase = 0
    for ph in range(6):
        c = d["phase_counts"][ph]
        if c["total"] and c["done"] < c["total"]:
            today_phase = ph
            break
    for ph_id, ph_name, ph_owner in PHASE_DEFS:
        c = d["phase_counts"][ph_id]
        klass = "phase-pill"
        if c["total"] > 0 and c["done"] == c["total"]:
            klass += " complete"
        elif ph_id == today_phase:
            klass += " active"
        # Phase 0 特殊:用 phase0.status 决定
        if ph_id == 0:
            if p0["status"] == "SIGNED":
                klass = "phase-pill complete"
            else:
                klass = "phase-pill active"
        phase_html_parts.append(f'''
          <div class="{klass}">
            <div class="phase-num">PHASE {ph_id}</div>
            <div class="phase-name">{html_mod.escape(ph_name)}</div>
            <div class="phase-owner">{html_mod.escape(ph_owner)}</div>
            <div class="phase-count">{c["done"]} / {c["total"]} done</div>
          </div>''')
    phase_bar = '<div class="phase-bar">' + "".join(phase_html_parts) + '</div>'

    # Phase 0 卡门横幅
    if p0["status"] == "SIGNED":
        banner = f'''
        <div class="signoff-banner signed">
          <div class="signoff-icon">✅</div>
          <div class="signoff-body">
            <div class="signoff-title">Phase 0 风格锚已签字 — 下游放行</div>
            <div class="signoff-sub">签字人:{html_mod.escape(p0["signer"])} · 锚: <code>{p0["anchor"]}</code></div>
          </div>
        </div>'''
    else:
        days_left = ""
        try:
            from datetime import datetime as _dt
            dl_dt = _dt.strptime(p0["deadline"], "%Y-%m-%d").date()
            t_dt  = _dt.strptime(today, "%Y-%m-%d").date()
            delta = (dl_dt - t_dt).days
            days_left = f"还 {delta} 天" if delta >= 0 else f"已逾期 {-delta} 天"
        except Exception:
            pass
        banner = f'''
        <div class="signoff-banner">
          <div class="signoff-icon">✍️</div>
          <div class="signoff-body">
            <div class="signoff-title">Phase 0 卡门:WAIT_USER_SIGNOFF — 下游 LF-MECH-design-1 / Phase 1 禁止启动</div>
            <div class="signoff-sub">截止: <code>{p0["deadline"]}</code> ({days_left}) ·
              等签人:用户(飞书) · 锚: <a href="/file?path={quote(p0["anchor"])}"><code>{p0["anchor"]}</code></a></div>
          </div>
        </div>'''

    # Phase 1 预备件 prep card(Dave 5/21 EOD 三件,LF-MECH-design-1 子产物)
    if d["prep"]:
        prep_items = "".join(
            f'<a class="artifact-link" href="/file?path={quote(p)}">📄 {html_mod.escape(name)}</a>'
            for name, p in d["prep"]
        )
        prep_card = f'''
        <div class="active-box" style="border-left-color:#22c55e;background:#0a1c12;border-color:#16a34a44;">
          <div class="active-title" style="color:#86efac">
            🟢 Phase 1 预备件(Dave 5/21 EOD,LF-MECH-design-1 子产物 - done)
          </div>
          <div style="font-size:.78rem;color:#94a3b8;margin-bottom:6px">
            不依赖 Phase 0 风格锚的预备工作:QDD 模组接口冻结 / 复用清单 / 三 link 工艺地图
          </div>
          <div>{prep_items}</div>
        </div>'''
    else:
        prep_card = ""

    # 按 domain 分组渲染
    domain_order = ["product_manager", "mechanical", "hardware", "firmware",
                    "algorithm", "testing", "cost"]
    groups_html = []
    for dom in domain_order:
        if dom not in d["domain_groups"]:
            continue
        tasks = d["domain_groups"][dom]
        done_n = sum(1 for t in tasks if t["status"] == "done")
        rows = []
        for t in tasks:
            alpha = '<span class="alpha-tag">α 件</span>' if t.get("alpha_done") else ""
            arts = artifact_links(t.get("artifacts", []))
            owner_str = t.get("owner", "")
            owner_html = (f'<div class="task-meta" style="color:#64748b;'
                          f'margin-top:3px">owner: {html_mod.escape(owner_str)}</div>'
                          if owner_str else "")
            rows.append(f'''
            <tr class="task-row">
              <td class="task-id">{t["id"]}{alpha}</td>
              <td class="subject-cell">
                <div>{html_mod.escape(t.get("subject",""))}</div>
                {owner_html}
                {f'<div style="margin-top:5px">{arts}</div>' if arts else ""}
              </td>
              <td>{lf_badge(t["status"])}</td>
              <td>{deadline_cell(t.get("deadline",""), t["status"])}</td>
              <td class="task-meta">{html_mod.escape(t.get("completed_date","") or "")}</td>
            </tr>''')
        groups_html.append(f'''
        <div class="domain-card">
          <div class="domain-card-head">
            {domain_tag(dom)}
            <span class="count">{done_n} / {len(tasks)} done</span>
          </div>
          <table class="task-table">
            <thead><tr>
              <th>ID</th><th>任务 / 产物</th><th>状态</th><th>Deadline</th><th>完成日</th>
            </tr></thead>
            <tbody>{"".join(rows)}</tbody>
          </table>
        </div>''')

    # 总进度
    total = len(d["tasks"])
    done  = sum(1 for t in d["tasks"] if t["status"] == "done")
    overdue_n = sum(1 for t in d["tasks"] if t["status"] == "overdue")
    pct = int(done / total * 100) if total else 0

    return f"""<!DOCTYPE html>
<html lang="zh">
<head>
  <meta charset="UTF-8">
  <meta http-equiv="refresh" content="30">
  <title>Robot Dog · LF-* 实时进度</title>
  <style>{COMMON_CSS}</style>
</head>
<body>

<div class="header">
  <div class="logo">🦵 LF-* leg v2 <span>实时进度</span></div>
  <div class="header-meta">
    <div><span class="live-dot"></span>自动刷新 · 每 30 秒</div>
    <div>最后更新: {d["now"]}</div>
  </div>
</div>

<div class="nav-tabs">
  <a class="tab" href="/">📊 M0/M1/M2 老视图</a>
  <a class="tab tab-active" href="/lf">🦵 LF-* leg v2 实时进度</a>
</div>

{banner}

<div class="overall-card">
  <div>
    <div class="overall-label">LF-* 总进度</div>
    <div class="overall-pct">{pct}%</div>
    <div class="overall-sub">{done} / {total} 任务完成 · {overdue_n} 项已逾期</div>
  </div>
  <div class="overall-bar">
    <div class="overall-track">
      <div class="overall-fill" style="width:{pct}%"></div>
    </div>
  </div>
  <div style="text-align:right;font-size:.8rem;color:#475569">
    <div>e2e 总交付: <span style="color:#a5b4fc">2026-06-25</span></div>
    <div>plan: <a href="/file?path=shared/plan-leg-lf-v2.md"><code>shared/plan-leg-lf-v2.md</code></a> v1.3</div>
  </div>
</div>

<div style="font-size:.75rem;color:#475569;margin-bottom:12px;font-weight:600;
            text-transform:uppercase;letter-spacing:.08em;">
  Phase 状态条
</div>
{phase_bar}

{assembly_preview_block()}

{prep_card}

<div style="font-size:.75rem;color:#475569;margin:18px 0 12px;font-weight:600;
            text-transform:uppercase;letter-spacing:.08em;">
  按 Domain 分组任务表
</div>
{"".join(groups_html)}

<div style="text-align:center;margin-top:24px;font-size:.75rem;color:#1e293b">
  数据真源: shared/plan-leg-lf-v2.md + shared/reports/log.md + prd/refs/style_anchor.md
  · v0.1 · 不修 state.yaml/roadmap.yaml
</div>

</body></html>"""


# ── server ────────────────────────────────────────────────────────────────────

# 安全:仅允许查看以下扩展 + 必须在 ROOT 内
FILE_VIEW_EXTS = {".md", ".yaml", ".yml", ".json", ".txt", ".log", ".py", ".c", ".h", ".csv", ".step"}
IMG_VIEW_EXTS  = {".png", ".jpg", ".jpeg"}
IMG_MIME = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg"}

V3_DIR = "domains/mechanical/output/LF-MECH-v3"
V3_VIEWS = ["iso", "front", "side", "top"]
V3_PARTS = [
    ("hip_bracket_left",  "髋支架"),
    ("hip_abductor_left", "髋外展"),
    ("qdd_module",        "QDD 模组"),
    ("femur_left",        "股段"),
    ("tibia_left",        "胫段"),
]


def serve_image(rel_path: str):
    """返回 (code, content_type, body_bytes)。失败时 ctype=text/html。"""
    p = (ROOT / rel_path).resolve()
    try:
        p.relative_to(ROOT.resolve())
    except ValueError:
        return 403, "text/html; charset=utf-8", b"<pre style='color:red'>403 - path escapes ROOT</pre>"
    if not p.exists() or p.is_dir():
        return 404, "text/html; charset=utf-8", f"<pre style='color:red'>404 - {html_mod.escape(rel_path)}</pre>".encode()
    ext = p.suffix.lower()
    if ext not in IMG_VIEW_EXTS:
        return 400, "text/html; charset=utf-8", b"<pre>only .png/.jpg/.jpeg</pre>"
    try:
        return 200, IMG_MIME[ext], p.read_bytes()
    except Exception as e:
        return 500, "text/html; charset=utf-8", f"<pre>read error: {html_mod.escape(str(e))}</pre>".encode()


def assembly_preview_block() -> str:
    """v3 工业级装配 4 视图 + 零件入口。挂在 / 和 /lf 顶部。无 v3 产物时返回空串。"""
    iso = ROOT / V3_DIR / "views" / "iso.png"
    if not iso.exists():
        return ""
    thumbs = "".join(
        f'''<a href="/img?path={V3_DIR}/views/{v}.png" target="_blank" class="asm-thumb">
              <img src="/img?path={V3_DIR}/views/{v}.png" alt="{v}" loading="lazy">
              <div class="asm-thumb-cap">{v}</div>
            </a>''' for v in V3_VIEWS
    )
    parts_html = "".join(
        f'<a class="artifact-link" href="/img?path={V3_DIR}/views/part_{slug}_v3.png" target="_blank" '
        f'title="{label}">🖼 {slug}</a>'
        for slug, label in V3_PARTS
    )
    return f'''
    <div class="asm-preview-card">
      <div class="asm-preview-head">
        <div>
          <div class="asm-preview-title">🦿 Leg v3 工业级装配 (5/21 EOD by Dave)</div>
          <div class="asm-preview-sub">
            loft + spline + fillet · 7 件装配 ·
            <a href="/file?path={V3_DIR}/placed.json"><code>placed.json</code></a> ·
            <a href="/file?path={V3_DIR}/leg_assembly_v3.step"><code>leg_assembly_v3.step</code></a> ·
            STL: <code>{V3_DIR}/leg_assembly_v3.stl</code>
          </div>
        </div>
      </div>
      <div class="asm-thumbs">{thumbs}</div>
      <div class="asm-parts">
        <span class="asm-parts-label">零件 PNG:</span>{parts_html}
      </div>
    </div>'''

def render_file(rel_path: str) -> tuple[int, str]:
    p = (ROOT / rel_path).resolve()
    try:
        p.relative_to(ROOT.resolve())
    except ValueError:
        return 400, "<pre style='color:red'>403 — path escapes ROOT</pre>"
    if not p.exists():
        return 404, f"<pre style='color:red'>404 — {html_mod.escape(rel_path)} 不存在</pre>"
    if p.is_dir():
        return 400, f"<pre style='color:red'>该路径是目录,不支持预览</pre>"
    if p.suffix.lower() not in FILE_VIEW_EXTS:
        return 400, (f"<pre style='color:#94a3b8'>该文件类型 {p.suffix} 不支持预览。"
                     f"在终端打开:</pre><pre>{html_mod.escape(str(p))}</pre>")
    try:
        text = p.read_text(encoding="utf-8")
    except Exception as e:
        return 500, f"<pre style='color:red'>读取失败: {html_mod.escape(str(e))}</pre>"
    body = f"""<!DOCTYPE html>
<html lang="zh"><head><meta charset="UTF-8">
<title>{html_mod.escape(rel_path)}</title>
<style>{COMMON_CSS}</style></head><body>
<div class="header">
  <div class="logo">📄 文件预览</div>
  <div class="header-meta"><a href="/lf" style="color:#a5b4fc">← 返回 LF 视图</a></div>
</div>
<div class="file-view">
  <div class="file-path">{html_mod.escape(rel_path)}</div>
  <pre>{html_mod.escape(text)}</pre>
</div>
</body></html>"""
    return 200, body


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *_): pass

    def _send(self, code: int, ctype: str, body: bytes):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def do_HEAD(self):
        self.do_GET()

    def do_GET(self):
        url = urlparse(self.path)
        path = url.path

        try:
            if path == "/api/state":
                data = load_data()
                body = json.dumps(data, ensure_ascii=False, default=str).encode()
                self._send(200, "application/json; charset=utf-8", body)
                return
            if path == "/api/lf":
                data = load_lf()
                body = json.dumps(data, ensure_ascii=False, default=str).encode()
                self._send(200, "application/json; charset=utf-8", body)
                return
            if path == "/lf":
                data = load_lf()
                html = render_lf(data).encode()
                self._send(200, "text/html; charset=utf-8", html)
                return
            if path == "/file":
                qs = parse_qs(url.query)
                rel = qs.get("path", [""])[0]
                if not rel:
                    self._send(400, "text/html; charset=utf-8",
                               b"<pre>missing ?path=</pre>")
                    return
                code, body = render_file(rel)
                self._send(code, "text/html; charset=utf-8", body.encode())
                return
            if path == "/img":
                qs = parse_qs(url.query)
                rel = qs.get("path", [""])[0]
                if not rel:
                    self._send(400, "text/html; charset=utf-8",
                               b"<pre>missing ?path=</pre>")
                    return
                code, ctype, body = serve_image(rel)
                self._send(code, ctype, body)
                return
            # default: 老视图
            data = load_data()
            html = render(data).encode()
            self._send(200, "text/html; charset=utf-8", html)
        except Exception as e:
            import traceback
            tb = html_mod.escape(traceback.format_exc())
            body = f"<pre style='color:#fca5a5;background:#0f1626;padding:20px'>Error: {html_mod.escape(str(e))}\n\n{tb}</pre>".encode()
            self._send(500, "text/html; charset=utf-8", body)


if __name__ == "__main__":
    port = 8888
    server = HTTPServer(("0.0.0.0", port), Handler)
    print(f"✅ Dashboard running → http://localhost:{port}")
    print(f"   LF-* view      → http://localhost:{port}/lf")
    print(f"   API endpoints  → /api/state /api/lf")
    print("   Press Ctrl+C to stop\n")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")
