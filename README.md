# WorkBuddy 青龙自动签到

WorkBuddy「Buddy 加油站」每日签到 + 猫猫旅行，青龙面板订阅专用。与原 GLaDOS 签到完全分开。

## 青龙订阅

订阅管理 -> 新建订阅 -> 粘贴：`https://github.com/jinfu-223/workbuddy-qinglong.git` -> 保存并立即更新。

脚本头部带 `cron: 10 0,6,12 * * *`，青龙会自动建定时任务；面板时区设为 `Asia/Shanghai`（北京时间 08:10 / 14:10 / 20:10，三次互为备份，脚本幂等）。

## 环境变量（青龙 -> 环境变量）

- `WB_ACCESS_TOKEN`（必填）：本机运行原项目 `refresh_token.py` 从 WorkBuddy 登录态导出；有效期约 28 天，过期重导并覆盖。
- `FEISHU_WEBHOOK`（可选）：飞书自定义机器人地址；不填只打日志。

**不要把 token 写进本仓库任何文件。** 青龙容器无法解密本机 Electron 登录态。

## 来源

基于 https://github.com/FXmonkey/workbuddy_auto_checkin 的 `wb_auto.py`，仅加青龙订阅头与 CONFIG 区。
