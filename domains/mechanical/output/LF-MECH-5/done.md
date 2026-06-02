# LF-MECH-5 — 7075 打样下单(in_progress,准备就绪)

**Owner**: mechanical (Dave)
**Deadline**: 2026-06-12(回件后回填 D1)
**状态**: 🟡 准备就绪,**阻塞在 PM 选项决策 + cost/sourcing 询价渠道**

## 已完成准备

- ✅ RFQ 文档:`output/LF-MECH-5/rfq.md`(询价单模板,材料/精度/数量/检验/候选厂全在)
- ✅ STEP 文件就位:`parts/femur_left_v2_w{2,3,4}.step` / `tibia_left_v2_w{2,3,4}.step` / `hip_abductor_left_v2.step`
- ✅ JSON 元数据(质量/几何/装配点)就绪

## 等待事项(blocking)

1. **PM 决策**:从 A/B/C 选一档(已通过 LF-MECH-2/3 飞书消息发给 PM,等回复)
2. **cost / sourcing 走询价**:Dave 不直接联系厂家,走内部渠道
3. **下单 + 跟交期**:cost 拿到 ≥ 3 家报价后选最优 → 下单
4. **回件**:6/12 前
5. **回填 D1**:实测重量 / 单价 / 同轴度 → `prd/leg-cf-shank-decision.md` 表 6 D1 行

## 后续动作链

```
PM 拍板(预计 5/22-5/24)
   ↓ Dave 在 RFQ.md 标"选 X 档"
   ↓ delegate cost 走 3 家询价(模板 RFQ.md + STEP 文件)
   ↓ cost 3 工作日内汇总报价(预计 5/27 前)
   ↓ Dave 选最优供应商,delegate sysadmin 帮回填 prd/leg-cf-shank-decision.md 表 6 D7
   ↓ cost 下单 + 跟交期(预计 5/27 → 6/10)
   ↓ 6/12 前回件
   ↓ Dave 称重 / CMM 校核
   ↓ delegate sysadmin 回填 prd/leg-cf-shank-decision.md 表 6 D1 行
   ↓ 在 shared/reports/log.md 追加 LF-MECH-5 完成行
```

## 触发的 shared/reports/log.md 行(等 PM 决策 + 询价启动后追加)

将分两段提交:
1. **2026-05-22 ~ 24**(PM 拍板 + 询价启动后):
   `[YYYY-MM-DD] LF-MECH-5 [mechanical (Dave)]: RFQ 出函,选项 X 档,delegate cost 走询价(候选 3 厂)`
2. **回件后(预计 6/10-6/12)**:
   `[YYYY-MM-DD] LF-MECH-5 [mechanical (Dave)]: 7075-T6 打样回件 1 套,实测 mass / 单价 / 同轴度,prd/leg-cf-shank-decision.md 表 6 D1 行已回填`

## 当前 shared/reports/log.md 触发行(待 sysadmin delegate 追加)

```
[2026-05-21] LF-MECH-5 [mechanical (Dave)]: 7075 打样准备就绪,RFQ 模板 + STEP/JSON 全部出函到 output/LF-MECH-5/rfq.md。阻塞在 PM A/B/C 选项决策 + cost/sourcing 询价渠道。决策落地后 5 工作日询价 + 12 工作日回件,赶 6/12 回填 D1 deadline 还有余量。
```
