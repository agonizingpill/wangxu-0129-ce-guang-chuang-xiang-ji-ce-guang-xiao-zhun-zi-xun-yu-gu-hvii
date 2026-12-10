# 测光窗 · 相机测光校准咨询预估

相机测光校准咨询触点 → 按成熟预约窗校准的维修入口安排

## 工作台命令

| 操作 | HTTP / CLI 命令 | 主输入 | 结果字段 |
|---|---|---|---|
| 相机修理店 | `shop` | city, slots | rank, score |
| 相机机身 | `camera` | shop_key, mount, age | rank, score |
| 测光校准 | `calibration` | camera_key, meter, target | rank, score |
| 咨询触点 | `touchpoint` | calibration_key, channel, enabled | rank, score |
| 预约转化估计 | `forecast` | touchpoint_key, observations, conversions | rank, score |
| 联络卡印次 | `preprint-estimate` / `issue-print-run` | mount, channel 十人单与场地卡口构成 | selected_channel, 两处估数, 冻结印次 |

联络卡印次（K/M42 × 电话/网址各 20 张十人单、老客回访与展会各 100 张、共用印版）的
完整口径、本印次结论（**印电话**：老客约 14 人、展会约 9 人，合计 23 vs 网址 20）、
幂等与晚到更正规则见 [docs/print-cards.md](docs/print-cards.md)。

首次启动需要 Python 3.11.2，无需安装依赖。数据库默认写到 `data/service.sqlite3`。

```sh
python3 -m app seed
python3 -m app demo
python3 -m app commands --role operator
python3 -m app call inspect-forecast --body '{"ref": "forecast-7"}' 
python3 -m unittest
pytest -q
docker compose up -d --build --wait
```

HTTP 的 `POST /session` 接收 `role` 与 `password`，业务指令由 `POST /commands/<命令>` 执行。观测、操作、管理角色的本地开发密码依次为 `viewer-demo`、`operator-demo`、`admin-demo`。

每个业务命令都有 `inspect-`、`history-`、`withdraw-` 和 `list-` 对应入口。首次登记使用 0 版；更新携带 `expected_revision`。查询会逐层核对发布或撤回记录。只有管理角色可撤回记录，历史读取限于操作和管理角色。

运行说明见 [HTTP 命令](docs/http.md)、[持久化](docs/persistence.md)、[业务操作](docs/workflow.md)。采用 MIT 许可证。


## 在线接口

流量事件按触点码和版本持久化。读取时仅成熟曝光入分母，点击、预约必须按事件时间先后且落在归因窗内。重复预约不会重复归因，晚到的有效事件可在相同 as_of 重算。

```sh
python3 -m app call estimate-meter-consults --body '{"forecast": "forecast-7", "as_of": "2026-12-09T12:00:00+00:00", "window_hours": 24}'
```

## 联络卡预约转化登记

`python3 -m app seed` 会安装四层各 20 张十人单的规范登记并出好本印次
`print-run-1`（冻结当时选择的联系方式与两处估数）。店员可对着原单核对：

```sh
python3 -m app call preprint-estimate --body '{}' --role viewer
python3 -m app call inspect-print-run --body '{"ref": "print-run-1"}' --role viewer
python3 -m app call reconcile-print-registry --body '{}' --role operator
python3 -m app call issue-print-run --body '{"ref": "print-run-1"}' --role operator \
  --request-key retry-print-run-1
```

同一印次重试不重复出单；付印后晚到的 `record-correction` 只进入下一印次。
`tests/test_print_cards.py` 覆盖汇总一致性、2ms 性能、冻结、幂等与角色。

确认数据的在线传播时，查询 `inspect-forecast` 可读取持久化回执。
