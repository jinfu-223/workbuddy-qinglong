# WorkBuddy 青龙自动签到

WorkBuddy「Buddy 加油站」每日签到 + 猫猫旅行，青龙面板订阅专用。与原 GLaDOS 签到完全分开。

## 青龙订阅

订阅管理 -> 新建订阅 -> 粘贴：`https://github.com/jinfu-223/workbuddy-qinglong.git` -> 保存并立即更新。

脚本头部带 `cron: 10 0,6,12 * * *`，青龙会自动建定时任务；面板时区设为 `Asia/Shanghai`（北京时间 08:10 / 14:10 / 20:10，三次互为备份，脚本幂等）。

## 环境变量（青龙 -> 环境变量）

- `WB_ACCESS_TOKEN`（必填）：本机运行原项目 `refresh_token.py` 从 WorkBuddy 登录态导出；有效期约 28 天，过期重导并覆盖。
- `PUSHPLUS_TOKEN`（可选，推荐）：PushPlus token，微信推送；与 GLaDOS 脚本共用同一个 token，青龙配置一次两边都能推。
- `FEISHU_WEBHOOK`（可选）：飞书自定义机器人地址（个人版飞书无法创建自定义机器人，建议用 PushPlus）。
- 两者都不填时只写青龙日志，不影响签到；`PUSHPLUS_TOKEN` 优先。

**不要把 token 写进本仓库任何文件。** 青龙容器无法解密本机 Electron 登录态。

## 来源

基于 https://github.com/FXmonkey/workbuddy_auto_checkin 的 `wb_auto.py`，仅加青龙订阅头与 CONFIG 区。

## 活跃猫猫只读检查

`check_active_buddy.py`：只读查询 `/buddy/travel/status` 与 `/buddy/travel/config`，不做任何写操作。
- 头部自带 `cron: 0 8,14,20 * * *`（北京时间 08:00 / 14:00 / 20:00，签到前 10 分钟）
- 判定 `buddy_visible=false` → `FEATURE_NOT_ENABLED`；`/buddy/info` 的 `buddy=null` → `NO_ACTIVE_BUDDY`（首页右下角黑色猫猫头像打开「成长计划」领取）；有效 `instance_id` → `ACTIVE`。`/travel/status` 的 `buddy_id` 仅表示旅行中的猫猫，空闲时为 0，不作为是否有猫的依据
- 仅在未确认有活跃猫猫时向 `FEISHU_WEBHOOK` 推提醒，避免刷屏
