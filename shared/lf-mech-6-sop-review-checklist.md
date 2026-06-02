# LF-MECH-6 标定 SOP — testing 侧 review checklist

**待 review 文件**: `shared/leg-calibration-sop.md`(LF-MECH-6 mechanical 起草,6/05 deadline)
**Reviewer**: testing(狐妖小红娘)
**触发**:mechanical 起草完通知我,我承诺 24h 内回 review。
**review 重点**:夹具与误差预算合理性。

---

## 1. 夹具相关

- [ ] 标定夹具有明确机械接口规格(基准面 / 销孔 / 螺纹孔位置 + 公差)
- [ ] 夹具对腿部三关节的零位定义无歧义(每个关节"零位"都有可用千分表/塞规验证的物理特征)
- [ ] 夹具自身的关键定位面公差 ≤ 0.05 mm(否则比 v2 关节角误差预算 0.3°·L1=0.42 mm 还大,夹具污染数据)
- [ ] 夹具序列号/版本号有铭牌或激光打码(对应 calibration_hash 中 `fixture_serial` 字段)
- [ ] 夹具至少有 2 套(主用 + 备用 / 跨员工 cross-check)
- [ ] 夹具校准溯源(母机或标准件 traceable)路径明确

## 2. 误差预算分配

- [ ] SOP 里给出端到端误差链路:夹具定位误差 + AS5048A 真值偏差 + AS5047P 反馈分辨率 + 操作员手动对零误差,**总和 ≤ 0.3°**(对应 LF-TEST-1 §3.1 T1 通过判据)
- [ ] 各分项独立标:夹具 ≤ 0.1° / 真值 ≤ 0.05° / 反馈分辨率 (14 bit ≈ 0.022°) / 人工 ≤ 0.15°
- [ ] 各分项有验证方法(测了才算预算成立,不能拍脑袋)
- [ ] 跨腿一致性(LF/LR/RF/RR)误差预算 ≤ 0.5°(供整机集成时用)

## 3. 流程鲁棒性

- [ ] 标定步骤可中断 / 可断电恢复(中途断电不会污染 yaml 半写状态)
- [ ] yaml 写入采用原子操作(临时文件 + rename,而不是直接覆盖)
- [ ] 失败回滚:hash 校验失败时,有"恢复到上一版"的明确路径
- [ ] 操作员误操作保护(如标定数据离群点 > 3σ 时强制二次确认)

## 4. calibration_hash 设计

- [ ] hash 输入字段清单完整:零位 yaml 字段 + fixture_serial + (可选)operator + timestamp
- [ ] **timestamp 不参与 hash 计算**(否则相同标定每次 hash 不同,不可比)
- [ ] hash 算法 SHA256(明确版本 — 别拿 MD5)
- [ ] hash 写入 yaml 的位置和格式与 firmware LF-FW-6 读取代码一致(双方 sync)
- [ ] 非零位字段(如 link length)如果改动是否触发 hash 变更?— SOP 说清楚

## 5. 测试侧接口

- [ ] meta.yaml 模板含字段 `calibration_hash_check: PASS|FAIL|NOT_RUN`,供 DoD-3 脚本读取
- [ ] 主控启动校验失败时,能输出**机器可读的错误码** ECAL_HASH_MISMATCH 到 USB-CDC,我能 grep 到
- [ ] 标定完成后,标定日志保存到 `domains/mechanical/output/calibrations/<timestamp>/`(供事后追溯)

## 6. 跨域协同

- [ ] 与 LF-FW-6 firmware 实现侧确认 hash 字段顺序、字节序、字符串编码(UTF-8 / 是否裁剪空白)等所有 idiosyncratic 细节
- [ ] 与 algorithm LF-ALGO-2 URDF 确认:URDF 是否消费 leg-geometry.yaml 中的零位字段?如是,calibration 改动是否触发 URDF 重生?

## 7. 我承担的下游任务

如 SOP review 通过,我会:
- 在 LF-TEST-3 D-1 day(6/17)预检清单加 "calibration_hash 校验跑通" 一项
- DoD-3 脚本读 meta.yaml 的 `calibration_hash_check`,FAIL 时直接 BLOCKED
- 6/18 测试当天先跑该校验,失败 abort 测试

---

**review 反馈格式**:逐条勾选 + 不通过项写到 `shared/lf-mech-6-sop-review-feedback.md`,@mechanical(Dave)。
