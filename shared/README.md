# shared/ — 跨员工共享工作区

所有 9 名 AI 员工(机械/硬件/固件/算法/测试/成本/产品/项目/系统)都可以读写这个目录。

## 用途

- **讨论稿/共识决策**: 跨职能协作,临时记录共识、待决议项
- **共享草稿**: 一个员工写一半,另一员工接力
- **跨职能工件**: 不属于任何 domain 但要协作的内容(整机 BOM、跨模块接口、装配清单等)
- **临时文件**: 不想污染各 domain 的临时材料

## 🗂 目录组织(2026-05-29 收紧 — 必须遵守)

**按专题分子目录,不要在 shared/ 顶层乱堆文件。**

- 协作工件一律放 `shared/<topic-slug>/...`,一个专题一个文件夹。
  - 例:`shared/leg-lf-v2/plan.md`、`shared/leg-lf-v2/test-plan.md`、
    `shared/video-dahuaxiyou/storyboard.md`。
- 顶层只允许这几样:`README.md`、`reports/`、`_chat/`。
- ❌ **不要**再按文件类型建横向桶(如 `shared/ai-gen/`、`shared/bgm/`、
  `shared/voice-lines/`)——历史上这么堆已造成混乱,已清理。
- AI 生成的图片/视频产物也走专题目录:`shared/<topic-slug>/<时间戳>-<slug>.<ext>`。

## 💬 会话临时文件:`shared/_chat/<chat_id>/`

某个飞书会话(群聊或单聊)产生的临时/中间文件,按 chat 隔离存放,别散落到顶层或专题目录:

- 路径:`shared/_chat/<chat_id>/`,群聊、单聊各一个子目录。
- `chat_id` 取环境变量 `EMPLOYEE_CHAT_ID`(company 派活时注入),缺失回退 `default`。
- helper:`tools/chat_files.py`
  - 取路径:`python3 tools/chat_files.py path` / `from tools.chat_files import chat_tmp_path`
  - **发飞书前先暂存**:`STAGED=$(python3 tools/chat_files.py stage <文件>)`,
    再 `mcp__company__send_feishu_file(file_path="$STAGED")`。会话临时夹里就留有发送记录。

## 不要放这里

- 已经定型的 domain 产物 → 用 `domains/<domain>/output/` 或 `domains/<domain>/specs/`
- 用户上传的原始文件 → 已自动落到 `_inbox/`
- 真正的代码模块 → 走对应 domain

## 命名约定建议

- `<topic-slug>/`: 专题子目录(必须,见上面「目录组织」)
- 子目录内:`notes-<topic>.md` 讨论笔记、`decision-<id>.md` 决策记录(类似 ADR)、`draft-<filename>` 草稿

## 权限

`infra/sandbox/employee.sb` 已开放此目录给所有员工写。
