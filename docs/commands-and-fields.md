# 请求字段和参照关系

- `shop` 读取 city, slots，关联 无外部记录。示例请求 `{"ref": "shop-17", "city": "云津", "slots": 8}`。
- `camera` 读取 shop_key, mount, age，关联 repair_shops。示例请求 `{"ref": "cam-7", "shop_key": "shop-17", "mount": "M42", "age": 12, "repair_shops": "shop-17"}`。
- `calibration` 读取 camera_key, meter, target，关联 cameras。示例请求 `{"ref": "cal-7", "camera_key": "cam-7", "meter": 98, "target": 100, "cameras": "cam-7"}`。
- `touchpoint` 读取 calibration_key, channel, enabled，关联 calibrations。示例请求 `{"ref": "touch-7", "calibration_key": "cal-7", "channel": "web", "enabled": true, "calibrations": "cal-7"}`。
- `forecast` 读取 touchpoint_key, observations, conversions，关联 touchpoints。示例请求 `{"ref": "forecast-7", "touchpoint_key": "touch-7", "observations": 120, "conversions": 18, "touchpoints": "touch-7"}`。

## 联络卡预约转化登记（domain.print_cards）

- `preprint-estimate`（别名 `estimate-print`、`print-estimate`、`estimate-contact-cards`、`print-plan` 等）只读。可选 `as_of`（带时区 ISO 或 Unix 秒）、`batch_ref`、`venues`。返回四层 `strata`（mount/channel 的 sheets/consultations/appointments/rate_per_hundred）、`channels.phone|web.venues`（每场地 `lines` 可追溯到原单计数与 `expected_appointments`/`estimated_appointments`）以及 `selected_channel` 与 `decision.totals`。
- `register-sheet`（别名 `record-sheet`、`add-sheet`、`sheet`）录入一张十人单：`ref`（可省略自动生成）、`mount`（`K`/`M42` 或中文）、`channel`（`phone`/`web` 或 `电话`/`网址`）、`consultations`（默认 `size`=10）、`appointments`（≤ consultations）、可选 `sheet_no`、`batch_ref`、`at`。重复 `ref` 返回 `status=duplicate`。
- `record-correction`（别名 `add-correction`、`correction`）登记晚到更正：`ref`、`mount`、`channel`、`reason`、`consultations_delta`/`appointments_delta`（至少一个非 0）、`at`。更正计入之后的估数与下一印次，不改已冻结印次。
- `reconcile-print-registry`（别名 `reconcile-registry`、`check-registry`）把原单求和的每百人率与 `pc_batch_estimates.per_hundred` 对照，给出 `difference_per_hundred` 与 `within_tolerance`（容差 1 人）。
- `issue-print-run`（别名 `print-run`、`issue-print-card`、`print-cards`、`create-print-run`）出印次并冻结快照：`ref` 默认 `print-run-1`，可选 `plate`、`cards_per_venue`、`as_of`、`frozen_at`、`source`。同 `ref` 重试返回同一冻结记录且不新增行；配合 `Idempotency-Key` 可在分发层去重。
- `inspect-print-run`（别名 `inspect-print`、`inspect-contact-card`）按 `ref` 回查当时的 `contact_channel`/`contact_label` 与两处 `venues` 估数。`list-print-runs`（别名 `list-print`）分页列出印次。

规范种子（`python3 -m app seed`）安装 4 层 × 20 张十人单与印次 `print-run-1`：K/phone 16、K/web 26、M42/phone 30、M42/web 14（每层 200 咨询）；决策为 `phone`，老客回访 13.6→14、展会 9.4→9，合计 23 对网址 20。详见 [print-cards.md](print-cards.md)。
