"""聊天临时文件 + 飞书媒体暂存 helper(robot-dog)。

约定(见根 CLAUDE.md「Shared Workspace」):
- 每个飞书会话(群聊/单聊)的临时/中间文件放 shared/_chat/<chat_id>/,
  按会话隔离,不要散落在 shared/ 顶层。
- 协作工件按专题分子目录 shared/<topic-slug>/...,不要按文件类型乱堆。
- 发飞书的视频/图片:先用 stage_for_feishu() 把文件拷到该会话的临时夹,
  再把返回的新路径交给 mcp__company__send_feishu_file 发送
  (这样会话临时夹里留有"发过什么"的记录)。

chat_id 默认取环境变量 EMPLOYEE_CHAT_ID(company 系统派活时注入);
缺失时回退到 'default' 桶,避免文件散落。

用法(Python):
    from tools.chat_files import chat_tmp_path, stage_for_feishu
    p = stage_for_feishu("shared/leg-lf-v2/demo.mp4")   # 拷到 _chat/<chat_id>/
    # 然后 mcp__company__send_feishu_file(file_path=p)

用法(命令行,给走 Bash 的 agent):
    python3 tools/chat_files.py stage shared/leg-lf-v2/demo.mp4   # 打印暂存后绝对路径
    python3 tools/chat_files.py path                               # 打印本会话临时夹
"""
from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path

# robot-dog 仓库根:本文件在 tools/ 下,根是其父目录
_REPO_ROOT = Path(__file__).resolve().parent.parent
_CHAT_ROOT = _REPO_ROOT / "shared" / "_chat"


def _safe_chat_id(chat_id: str | None) -> str:
    """规整 chat_id 成安全的目录名,防路径穿越;缺失回退 'default'。"""
    cid = (chat_id or os.environ.get("EMPLOYEE_CHAT_ID") or "").strip()
    if not cid:
        return "default"
    # 只允许常见安全字符,其余替换为下划线(飞书 chat_id 形如 oc_xxx,本就安全)
    return "".join(c if (c.isalnum() or c in "-_") else "_" for c in cid)


def chat_tmp_path(chat_id: str | None = None) -> Path:
    """返回(并创建)该会话的临时文件夹 shared/_chat/<chat_id>/。

    chat_id 为空时取 EMPLOYEE_CHAT_ID,再空则用 'default'。
    """
    d = _CHAT_ROOT / _safe_chat_id(chat_id)
    d.mkdir(parents=True, exist_ok=True)
    return d


def stage_for_feishu(src_path: str | Path, chat_id: str | None = None) -> str:
    """把要发飞书的文件拷到该会话临时文件夹,返回拷贝后的绝对路径。

    发送前调用,再把返回值交给 mcp__company__send_feishu_file(file_path=...)。
    """
    src = Path(src_path)
    if not src.is_file():
        raise FileNotFoundError(f"待发送文件不存在: {src}")
    dst = chat_tmp_path(chat_id) / src.name
    shutil.copy2(src, dst)
    return str(dst)


def _main(argv: list[str]) -> int:
    if not argv or argv[0] in ("-h", "--help"):
        print("用法:\n"
              "  python3 tools/chat_files.py path [chat_id]            # 打印本会话临时夹\n"
              "  python3 tools/chat_files.py stage <文件> [chat_id]    # 拷到临时夹并打印新路径")
        return 0
    cmd = argv[0]
    if cmd == "path":
        chat_id = argv[1] if len(argv) > 1 else None
        print(chat_tmp_path(chat_id))
        return 0
    if cmd == "stage":
        if len(argv) < 2:
            print("stage 需要文件路径", file=sys.stderr)
            return 2
        chat_id = argv[2] if len(argv) > 2 else None
        print(stage_for_feishu(argv[1], chat_id))
        return 0
    print(f"未知子命令: {cmd}", file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(_main(sys.argv[1:]))
