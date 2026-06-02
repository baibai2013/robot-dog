#!/usr/bin/env python3
"""并发安全的 section 写入工具(flock + section marker)。

用法:
  python section_write.py <file> <section_id> <content>

文件格式约定:
  <!-- @@SECTION:tech_lead BEGIN -->
  ...(可被替换的内容)...
  <!-- @@SECTION:tech_lead END -->

原理:
  - fcntl.flock 独占锁 <file>.lock(同 dir 下),保证多 cli 子进程串行编辑
  - 锁内 read → 替换 BEGIN/END 之间内容 → write → 释放
  - 多人同时调用,每人各改自己 section,不会互相覆盖
  - 抢锁超时 30s 退出避免死锁
"""
from __future__ import annotations

import fcntl
import re
import sys
import time
from pathlib import Path

LOCK_TIMEOUT_SEC = 30
LOCK_POLL_INTERVAL = 0.5


def section_write(path: str, section_id: str, content: str) -> None:
    """flock 保护下,把 file 中 section_id 标记的区域内容替换成 content。"""
    p = Path(path)
    if not p.is_file():
        print(f"❌ 文件不存在: {path}", file=sys.stderr)
        sys.exit(2)

    lock_path = p.with_suffix(p.suffix + ".lock")
    lock_path.touch(exist_ok=True)

    with open(lock_path, "r+") as lockf:
        # 等独占锁,超时 30 秒
        deadline = time.monotonic() + LOCK_TIMEOUT_SEC
        while True:
            try:
                fcntl.flock(lockf, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                if time.monotonic() > deadline:
                    print(
                        f"❌ {section_id} 抢锁超时 {LOCK_TIMEOUT_SEC}s",
                        file=sys.stderr,
                    )
                    sys.exit(3)
                time.sleep(LOCK_POLL_INTERVAL)

        try:
            text = p.read_text(encoding="utf-8")
            pattern = (
                rf"(<!--\s*@@SECTION:{re.escape(section_id)}\s+BEGIN\s*-->)"
                r"(.*?)"
                rf"(<!--\s*@@SECTION:{re.escape(section_id)}\s+END\s*-->)"
            )
            replacement = lambda m: m.group(1) + "\n" + content + "\n" + m.group(3)
            new_text, n = re.subn(pattern, replacement, text, flags=re.DOTALL)
            if n == 0:
                print(
                    f"❌ section marker '{section_id}' 在文件中找不到",
                    file=sys.stderr,
                )
                sys.exit(4)
            if n > 1:
                print(
                    f"⚠️  section marker '{section_id}' 出现 {n} 次,只替换了所有",
                    file=sys.stderr,
                )
            p.write_text(new_text, encoding="utf-8")
            print(f"✅ {section_id} 写入 {len(content)} 字符 (file={p.name})")
        finally:
            fcntl.flock(lockf, fcntl.LOCK_UN)


def main() -> None:
    if len(sys.argv) < 4:
        print(
            "用法: python section_write.py <file> <section_id> <content>",
            file=sys.stderr,
        )
        sys.exit(1)
    path, section_id = sys.argv[1], sys.argv[2]
    # content 允许多个 argv(空格不被 shell quote 时可能拆开),join
    content = " ".join(sys.argv[3:])
    section_write(path, section_id, content)


if __name__ == "__main__":
    main()
