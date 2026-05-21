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

## Shared Workspace (2026-05-21)
- `shared/` — 全员可读写的协作目录。用于讨论稿、跨职能共识、未定型工件、joint task 等。
  - 不属于任何 domain 但需要多人协作的 → 放这里
  - 例如:跨模块接口约定(`shared/joint-leg-control-contract.md`)、
    临时讨论(`shared/notes-2026-05-21-leg-2dof.md`)、
    决策记录(`shared/decision-001-servo-choice.md`)
  - 详细约定见 `shared/README.md`
- `_inbox/` — 用户上传的文件落地点。任何员工读改即可。

## Sandbox 权限速记
| 目录 | 谁能写 |
|---|---|
| `domains/<domain>/` | 仅对应 domain 员工(见 `infra/sandbox/employee.sb`) |
| `shared/` | 全员(含 `shared/reports/log.md` 任务完成日志) |
| `_inbox/` | 全员 |
| 员工自己的 cwd | 只对应员工 |
| 其他位置 | 拒绝 |
