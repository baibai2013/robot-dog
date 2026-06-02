# Robot Dog Project — Global Context

## Project Goal
Build a bionic quadruped robot dog. Full stack: mechanical design → PCB → firmware → simulation → integration.

## How This Project Works
This project runs as a **virtual engineering company**.  
- `system/orchestrate.py` is the driver — it reads state, picks the next unblocked task, and dispatches an agent.
- `system/state.yaml` is the single source of truth for all task statuses.
- `roadmap/roadmap.yaml` defines milestones, tasks, and inter-task dependencies.
- `domains/*/AGENT.md` contains each domain's working instructions.
- `shared/reports/` gets auto-generated progress reports after each task.

## Human-in-the-Loop Gates
Tasks marked `status: blocked_human` require explicit user approval before proceeding.  
These gates sit at cross-domain interfaces: finalized specs that downstream domains depend on.

## Domain Ownership
| Domain | Responsibility |
|---|---|
| mechanical | CAD design (build123d), kinematic specs, BOM |
| electronics | Schematics (KiCad), PCB layout, component selection |
| firmware | Embedded code, communication protocols, motor control |
| simulation | PyBullet/ROS, gait algorithms, FK/IK |
| integration | Cross-domain consistency, final assembly verification |

## Output Conventions
- Every task writes its primary artifact to `domains/<domain>/output/<task-id>/`
- Every task appends a brief completion summary to `shared/reports/log.md`(2026-05-21 由 `reports/log.md` 迁移到 shared/ 让全员可写)
- Specs that other domains depend on go to `domains/<domain>/specs/`

## Shared Workspace (2026-05-21,文件组织约定 2026-05-29 收紧)
- `shared/` — 全员可读写的协作目录。用于讨论稿、跨职能共识、未定型工件、joint task 等。
  - 不属于任何 domain 但需要多人协作的 → 放这里
  - 详细约定见 `shared/README.md`
- **🗂 必须按专题分子目录,不要在顶层乱堆**(2026-05-29):
  - 协作工件一律放 `shared/<topic-slug>/...`,例如 `shared/leg-lf-v2/plan.md`、
    `shared/video-dahuaxiyou/storyboard.md`。一个专题一个文件夹。
  - 顶层只允许:`README.md`、`reports/`、`_chat/`。**不要**再按文件类型建
    `shared/<topic-slug>/` `shared/bgm/` 这种横向桶(历史上这么堆已造成混乱)。
- **💬 会话临时文件按 chat 隔离**(2026-05-29):
  - 某个飞书会话产生的临时/中间文件放 `shared/_chat/<chat_id>/`,群聊、单聊各一个子目录。
  - `chat_id` 取环境变量 `EMPLOYEE_CHAT_ID`(company 派活时注入)。
  - 用 helper 取路径:`python3 tools/chat_files.py path` 或 Python `from tools.chat_files import chat_tmp_path`。
- `_inbox/` — 用户上传的文件落地点。任何员工读改即可。

## Sandbox 权限速记
| 目录 | 谁能写 |
|---|---|
| `domains/<domain>/` | 仅对应 domain 员工(见 `infra/sandbox/employee.sb`) |
| `shared/` | 全员(含 `shared/reports/log.md` 任务完成日志) |
| `_inbox/` | 全员 |
| 员工自己的 cwd | 只对应员工 |
| 其他位置 | 拒绝 |

## 可用技能 — AI 生成图片/视频 (2026-05-23)

触发词:用户说"生成图片/视频"、"画一张"、"文生图/文生视频"、"图生视频"、"概念图"、"参考图"、"做个 demo 视频"、"产品概念图"等。

入口:`~/.agents/skills/ai-media-gen/scripts/generate.py` (任何员工都有读权限)
完整文档:`~/.agents/skills/ai-media-gen/SKILL.md`

### 输出位置约定(2026-05-29 调整)
- 生成产物放到**对应专题子目录** `~/work/robot-dog/shared/<topic-slug>/<时间戳>-<slug>.<ext>`,
  例如机器狗 demo 视频 → `shared/robot-dog-demo/`,大话西游短片 → `shared/video-dahuaxiyou/`。
  **不要**再用 `shared/<topic-slug>/` 这种按类型的横向桶。
- **发飞书前先暂存到会话临时夹再发**:调 `mcp__company__send_feishu_file` 之前,
  先用 helper 把文件拷到本会话的 `shared/_chat/<chat_id>/`,用返回的新路径发送:
  ```bash
  STAGED=$(python3 ~/work/robot-dog/tools/chat_files.py stage <生成的图片或视频绝对路径>)
  # 再 mcp__company__send_feishu_file(file_path="$STAGED")
  ```
  Python 里:`from tools.chat_files import stage_for_feishu; p = stage_for_feishu(src)`。
  这样会话临时夹里留有"这次发过什么"的记录,且不污染专题产物目录。

### 文生视频 (t2v) — 默认 veo-3.1 (物理逻辑+原生音频最佳)
```bash
python3 ~/.agents/skills/ai-media-gen/scripts/generate.py \
  --model veo-3.1 --task t2v \
  --prompt "<13 维英文长 prompt,见下面 video 框架>" \
  --aspect-ratio 16:9 --resolution 720p --duration 5 \
  --audio \
  --output ~/work/robot-dog/shared/<topic-slug>/$(date +%s)-demo.mp4
```

### 图生视频 (i2v) — 默认 seedance-2.0 (对参考图忠实度最高)
```bash
python3 ~/.agents/skills/ai-media-gen/scripts/generate.py \
  --model seedance-2.0 --task i2v \
  --image <参考图绝对路径.png> \
  --prompt "<13 维英文,镜头运动 + 主体动作时间线是关键>" \
  --aspect-ratio 16:9 --resolution 720p --duration 5 \
  --output ~/work/robot-dog/shared/<topic-slug>/$(date +%s)-i2v.mp4
```

### 视频模型选型(2026-05-24)
| 优先 | 模型 | 强项 | 注意 |
|---|---|---|---|
| 🥇 t2v 默认 | `veo-3.1` | 物理逻辑最准 + 运动自然 + **原生音频** | duration 5-8s |
| 🥈 t2v 备选 | `sora-2-pro` / `sora-2` | 多对象关系准确 + 物理标杆 | **duration 必须 4 / 8 / 12 秒** |
| i2v 默认 | `seedance-2.0` | 对参考图还原度最高 | 让概念图动起来用它 |
| 中文运动 | `hailuo-2.3` | 人/动物运动最自然 | - |
| 速度优先 | `seedance-2.0-fast` | 1-2 分钟出货 | - |
| 电影感长镜头 | `kling-v3` | 电影质感 | - |

> Veo 的 i2v 偏"再创作",对参考图还原低;所以 t2v 用 veo 但 i2v 用 seedance。

### 🎬 视频 prompt 框架(13 维 = 图片 10 维 + 视频 3 维特有)

视频比图片**多 3 个维度**,缺哪个模型会瞎编:

| # | 维度 | 视频特有? | 英文示例 |
|---|---|---|---|
| 1 | Subject 主体 | | `a 30-year-old female engineer` / `a quadruped robot dog` |
| 2 | Pose 起始姿态 | | `initially crouching` / `standing in starting pose` |
| 3 | Expression 表情 | | `confident smile evolving to excitement` |
| 4 | Outfit/Material | | `tailored navy blazer` / `brushed aluminum body` |
| 5 | Hair/Surface | | `shoulder-length wavy black hair swaying gently` |
| 6 | Scene 场景 | | `on a tech conference stage with LED screens` |
| 7 | Camera Composition 取景 | | `medium shot, wide-angle 35mm` |
| 8 | **🎥 Camera Motion 镜头运动** | ✓ | `slow dolly-in` / `pan left to right` / `static lock-off` / `orbit around subject` / `crane up reveal` |
| 9 | **🎬 Subject Action Timeline 主体动作时间线** | ✓ | `the dog starts walking forward in a trot, then pauses to scan ahead at second 3` |
| 10 | **⏱ Pacing 节奏** | ✓ | `slow motion 0.5x` / `real-time` / `smooth continuous flow` |
| 11 | Lighting 光照 | | `soft top-key with cool rim, lighting stays consistent` |
| 12 | Style 风格 | | `cinematic product showcase video` / `documentary realism` |
| 13 | **🔊 Audio 音频** | ✓(veo/sora 支持) | `ambient industrial hum + light footsteps` / `confident female voiceover` |

**拼接顺序**: subject → start pose/expression → outfit → scene → camera composition → **camera motion** → **subject action timeline** → **pacing** → lighting → style → audio。

### ✍️ 视频例(机器狗 demo,5 秒)
> 用户中文 "机器狗工业摄影 demo 视频,慢慢走出来,5 秒" →
> ```
> A bionic quadruped robot dog initially crouching on a clean light-gray seamless studio floor,
> brushed aluminum body in metallic gray with matte black joints,
> visible servo motors and orange cable management,
> medium shot at eye-level, wide-angle 35mm lens,
> slow dolly-in from front-left while subject rises and starts walking forward in coordinated trot gait,
> head slightly tilting as it scans ahead,
> smooth continuous real-time motion,
> soft top-key studio lighting with subtle cool rim from behind, consistent throughout,
> cinematic industrial product showcase video, photorealistic, ultra-sharp focus,
> ambient industrial hum with subtle servo whirring sounds,
> 16:9 widescreen
> ```

### 文生图 (t2i) — 默认 gemini-3-image (物理结构最准 + 铭牌文字可读)
```bash
python3 ~/.agents/skills/ai-media-gen/scripts/generate.py \
  --model gemini-3-image --task t2i \
  --prompt "<必须英文! 见下面强制规则>" --aspect-ratio 16:9 \
  --output ~/work/robot-dog/shared/<topic-slug>/$(date +%s)-concept.png
```

### 🚨 强制规则: 调用 ai-media-gen 之前必须把 prompt 翻成详尽英文

无论用户用中文还是英文提需求,跑 `generate.py` 前你必须把 prompt **按 10 个维度展开成英文长句**。
gemini-3-image / gpt-image-2 / seedance / veo / sora 都对详尽英文响应最稳;中文或简短英文容易"腿数错/比例错/表情歪/姿势错"。

#### 📐 10 个维度框架(缺哪维都会被模型瞎编)

| # | 维度 | 必须给的英文示例 |
|---|---|---|
| 1 | **Subject** 主体 | `a 30-year-old Chinese female engineer` / `a quadruped robot dog` |
| 2 | **Pose / Action** 姿态肢体 | `standing with arms crossed` / `crouching` / `mid-jump, front legs extended` |
| 3 | **Expression** 表情眼神 | `confident smile with bright eye contact` / `focused gaze` / `slightly frowning` |
| 4 | **Outfit / Material** 服饰材质 | `tailored navy blazer over white shirt` / `brushed aluminum, metallic gray` |
| 5 | **Hair / Surface** 发型/表面 | `shoulder-length wavy black hair` / `exposed orange cable management` |
| 6 | **Scene** 场景背景 | `on a tech conference stage with soft-blurred LED screen` / `seamless studio floor` |
| 7 | **Camera** 角度+距离+镜头 | `medium shot, eye-level, 85mm portrait lens` / `45-degree top-down, wide-angle` |
| 8 | **Lighting** 光照 | `soft studio lighting with cool rim from behind` / `golden hour, side-lit` |
| 9 | **Style** 风格 | `editorial product launch photography` / `industrial product photography` / `cinematic` |
| 10 | **Technical / Framing** 技术+画幅 | `sharp focus, shallow depth of field, 4K detail, 1:1 square framing` |

拼接顺序: subject → pose → expression → outfit → scene → camera → lighting → style → technical,逗号分隔。

#### ✍️ 例:用户说"画机器狗蹲姿,工业产品图,1:1"

```
A bionic quadruped robot dog in a low crouching pose,
head slightly tilted forward as if scanning the ground,
brushed aluminum body in metallic gray with matte black joints,
four symmetric legs with visible servo motors and exposed orange cable management,
on a clean light-gray seamless studio floor with soft floor reflection,
45-degree top-down angle, wide-angle product lens,
soft top-key studio lighting with subtle rim from the right,
industrial product photography, photorealistic, ultra-sharp focus, 4K detail,
no humans, 1:1 square framing
```

#### 🎯 硬规则
- **越具体越好**:`a person` ❌ → `a 30-year-old Asian female engineer` ✓
- **避免抽象形容词**:`beautiful / amazing` 模型忽略 → 用具体 `soft studio lighting / cinematic rim light`
- **避免否定词**:`not blurry / no extra fingers` 模型容易反读 → 用 `sharp focus / natural anatomy`
- **风格只挑 1-2 个**:别堆 5 个风格关键词,选最贴近的
- **比例提示放结尾**,跟 `--aspect-ratio` 参数对齐
- **视频 prompt 同样**展开 13 维(图 10 + 视频 3:Camera Motion + Subject Action Timeline + Pacing/Audio)

#### 🚦 批量生成必须**串行排队**(并行会失败!)

实测 lumos legil 后端对同一 token **并发不友好**,并行调多次 generate.py 会:
任务排队反而更久 / 个别 Failed / media_result 一直为 null。

**无论 1 张还是 N 张,流程固定:**
1. 先用 TodoWrite 列清单,每张图/视频一条 todo(写明 `model + 完整英文 prompt + 输出路径`)
2. 逐条**串行**执行:in_progress → 跑 generate.py → completed → 下一条
3. ❌ **不要在同一 message 里平行 Bash 调用** generate.py
4. ❌ **不要 `run_in_background=true` 同时跑多个**(后端还是会撞)
5. 全部完成后,统一用 `mcp__company__send_feishu_file` 批量发回

例:用户说"做 3 张机器狗概念图,正面/侧面/俯视" →
```
TodoWrite 3 条 → 串行跑 → 全部 completed → send_feishu_file × 3
```
视频同理(每条 2-5 分钟,更需要严格串行)。

### 文生图选型(2026-05-24 实测,机器狗工业摄影场景)
| 模型 | 适合 | 备注 |
|---|---|---|
| **gemini-3-image** | **默认**,工业产品/机械结构/需文字铭牌 | 4 腿对称 + 真实电缆束 + 可读铭牌 |
| gpt-image-2 | prompt fidelity 严格场景(角度/比例死扣) | 几何对称完美但少质感 |
| imagen-4-ultra | 当前 lumos 代理下输出降采样,**跳过** | - |
| ~~seedream-4.5~~ | 已下架 | 中文优势被英文 prompt 规则消除,工业精度也排第 3 |

### 注意
- 视频异步,2-5 分钟,脚本会自动轮询不要 ctrl-C
- **prompt 必须英文** — gemini/gpt-image/seedance/veo/sora 全系列都对英文响应最稳;接到中文需求必须先翻译成详尽英文(见上面强制规则)
- 完整 40 模型清单(sora-2/veo-3/kling/hailuo/seedance) 见 SKILL.md
- 文件 ≤30MB 才能发飞书,720p 5 秒约 1.7MB,放心发

### 🧹 清理服务器生成历史

触发词:用户说"清理生成记录"、"清掉历史"、"删除生成历史"、"清理 t2v / t2i / i2v / 全部生成"。

lumos 的 `legil/video-ai/*` 和 `legil/image-ai/*` 三个前端页面共用同一张表,所有生成都会留底(prompt + OSS 输入输出),要手动清。

```bash
# 按类型清(默认交互确认,脚本场景加 --yes)
python3 ~/.agents/skills/ai-media-gen/scripts/purge.py --type all --yes
python3 ~/.agents/skills/ai-media-gen/scripts/purge.py --type t2i --yes
python3 ~/.agents/skills/ai-media-gen/scripts/purge.py --type t2v --yes
python3 ~/.agents/skills/ai-media-gen/scripts/purge.py --type i2v --yes

# 干跑只列单子
python3 ~/.agents/skills/ai-media-gen/scripts/purge.py --type all --dry-run
```

**生成后自动清**(默认关闭,保留事后查记录的能力):
```bash
# 单次:命令行 flag
generate.py ... --purge-server
# 全局:环境变量
export AI_MEDIA_GEN_AUTO_PURGE=1
```

清的范围:服务端记录 + 输入图 OSS + 输出媒体 OSS,**不可逆**。本地 `shared/<topic-slug>/` 不受影响。

### 🎬 长视频(30s+ 多镜剧情/广告/教学)

触发词:"做 30s/60s 长视频 / 剧情 demo / 广告片 / 分镜视频 / 多镜头视频 / 多角色视频 / 短片 / 故事视频"。

任意一条命中即不要走单镜流程,改读完整工作流文档:

```
~/.agents/skills/ai-media-gen/references/long-video-pipeline.md
```

里面是 11 阶段全流程(需求 → storyboard → Character Bible → 拆 prompt → t2i → 审图 → i2v/t2v → TTS → ffmpeg concat → BGM/字幕 → 飞书 media)+ 23 项坑表 + 5 个可直接套用的脚本骨架(`~/.agents/skills/ai-media-gen/scripts/templates/`)。SKILL.md 里"Long Video Pipeline"段是 8 必做 + 8 不要做摘要。
