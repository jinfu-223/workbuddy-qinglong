#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# cron: 0 8,14,20 * * *
"""
cron: 0 8,14,20 * * *
new Env('WorkBuddy活跃猫猫检查');

只读检查 WorkBuddy 账号是否有活跃猫猫，不做任何写操作（不签到、不领礼、不派出）。
依次查 /buddy/visible、/buddy/info、/buddy/travel/status、/buddy/travel/config：
  FEATURE_NOT_ENABLED = 服务端未对该账号开放猫猫功能（buddy_visible=false）
  NO_ACTIVE_BUDDY     = 功能开放但账号尚未领取 Buddy（has_buddy=false / buddy=null）
  ACTIVE              = /buddy/info 返回有效 buddy（instance_id>0），可派旅行
注意：/buddy/travel/status 的 buddy_id 是"当前旅行中"的猫猫，空闲(idle)时为 0，
不能用来判断账号有没有猫；是否有猫以 /buddy/info 与 /buddy/visible 为准。
在青龙订阅里与签到脚本同仓使用；时区 Asia/Shanghai，签到前 10 分钟各查一次。
环境变量：
  WB_ACCESS_TOKEN（必填）
  PUSHPLUS_TOKEN（可选，PushPlus 微信推送；与 GLaDOS 脚本共用）
  FEISHU_WEBHOOK （可选，飞书机器人推送；仅未确认有活跃猫猫时推送，避免刷屏）
  WB_ENDPOINT    （可选，默认 https://copilot.tencent.com）
"""

import json
import os
import ssl
import sys
import time
import urllib.error
import urllib.request

DEFAULT_ENDPOINT = "https://copilot.tencent.com"
REQUEST_TIMEOUT = 20
MAX_RETRY = 3
CODE_NO_NETWORK = -1


def log(msg):
    print(msg, flush=True)


def masked(obj):
    if isinstance(obj, dict):
        out = {}
        for k, v in obj.items():
            if isinstance(v, (dict, list)):
                out[k] = masked(v)
            elif isinstance(v, str) and len(v) > 24:
                out[k] = v[:6] + "***" + v[-4:]
            else:
                out[k] = v
        return out
    if isinstance(obj, list):
        return [masked(x) for x in obj]
    if isinstance(obj, str) and len(obj) > 200:
        return obj[:200] + "..."
    return obj


def unwrap(body):
    if isinstance(body, dict) and isinstance(body.get("data"), dict):
        return body["data"]
    return body if isinstance(body, dict) else {}


def request(url, headers, method="GET", payload=None):
    body = json.dumps(payload).encode("utf-8") if payload is not None else None
    req = urllib.request.Request(url, data=body, headers=headers, method=method)
    attempt = 0
    while True:
        attempt += 1
        try:
            with urllib.request.urlopen(req, timeout=REQUEST_TIMEOUT,
                                        context=ssl.create_default_context()) as resp:
                raw = resp.read().decode("utf-8", "replace")
                try:
                    return resp.status, json.loads(raw)
                except ValueError:
                    return resp.status, {"raw": raw[:300]}
        except urllib.error.HTTPError as e:
            raw = e.read().decode("utf-8", "replace")
            try:
                parsed = json.loads(raw)
            except ValueError:
                parsed = {"raw": raw[:300]}
            if 300 <= e.code < 400 and attempt < MAX_RETRY:
                time.sleep(2.0 * attempt)
                continue
            return e.code, parsed
        except Exception as e:
            if attempt >= MAX_RETRY:
                return CODE_NO_NETWORK, {"error": "%s: %s" % (type(e).__name__, e)}
            time.sleep(2.0)


def find_buddy_evidence(*objs):
    """递归找与 buddy / 活跃状态相关的字段，只返回键名与短值，不打印长串。"""
    hits = []
    keywords = ("buddy", "active", "adopt", "pet", "cat", "owned", "unlocked")

    def walk(o, path=""):
        if isinstance(o, dict):
            for k, v in o.items():
                p = (path + "." + k) if path else k
                if any(w in k.lower() for w in keywords) and not isinstance(v, (dict, list)):
                    hits.append((p, v))
                walk(v, p)
        elif isinstance(o, list):
            for i, v in enumerate(o[:5]):
                walk(v, "%s[%d]" % (path, i))

    for o in objs:
        walk(o)
    return hits


def push_feishu(webhook, text):
    data = json.dumps({"msg_type": "text", "text": {"content": text}}).encode("utf-8")
    req = urllib.request.Request(webhook, data=data, method="POST",
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=15,
                                    context=ssl.create_default_context()) as resp:
            body = json.loads(resp.read().decode("utf-8", "replace"))
            log("  [飞书] HTTP %s %s" % (resp.status, json.dumps(body, ensure_ascii=False)))
            return body.get("code") == 0
    except Exception as e:
        log("  [飞书] 推送失败：%s: %s" % (type(e).__name__, e))
        return False


def push_pushplus(sckey, text):
    payload = {"token": sckey, "title": "WorkBuddy 猫猫检查异常", "content": text, "template": "txt"}
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request("https://www.pushplus.plus/send", data=data, method="POST",
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=15,
                                    context=ssl.create_default_context()) as resp:
            body = json.loads(resp.read().decode("utf-8", "replace"))
            log("  [PushPlus] HTTP %s %s" % (resp.status, json.dumps(body, ensure_ascii=False)))
            return body.get("code") == 200
    except Exception as e:
        log("  [PushPlus] 推送失败：%s: %s" % (type(e).__name__, e))
        return False


def main():
    token = os.environ.get("WB_ACCESS_TOKEN")
    webhook = os.environ.get("FEISHU_WEBHOOK")
    sckey = os.environ.get("PUSHPLUS_TOKEN")
    endpoint = os.environ.get("WB_ENDPOINT") or DEFAULT_ENDPOINT
    if not token:
        log("缺少环境变量 WB_ACCESS_TOKEN")
        return 2

    headers = {
        "Accept": "application/json",
        "Authorization": "Bearer %s" % token,
        "Content-Type": "application/json",
        "User-Agent": "WorkBuddy",
    }
    base = endpoint + "/v2/activity/growth/buddy"

    log("=== 1/4 功能可见性 ===")
    vcode, vbody = request(base + "/visible", headers)
    log("  HTTP %s %s" % (vcode, json.dumps(masked(vbody), ensure_ascii=False)))
    visible = unwrap(vbody)

    log("=== 2/4 我的 Buddy ===")
    icode, ibody = request(base + "/info", headers)
    log("  HTTP %s %s" % (icode, json.dumps(masked(ibody), ensure_ascii=False)))
    info = unwrap(ibody)
    owned = info.get("buddy") if isinstance(info, dict) else None
    owned_id = owned.get("instance_id") if isinstance(owned, dict) else None
    owned_name = owned.get("name") if isinstance(owned, dict) else None

    log("=== 3/4 旅行状态 ===")
    scode, sbody = request(base + "/travel/status", headers)
    log("  HTTP %s %s" % (scode, json.dumps(masked(sbody), ensure_ascii=False)))

    log("=== 4/4 目的地配置 ===")
    kcode, kbody = request(base + "/travel/config", headers)
    config = unwrap(kbody)
    locs = config.get("locations") or [] if isinstance(config, dict) else []
    log("  HTTP %s locations=%s" % (kcode, [x.get("name") for x in locs if isinstance(x, dict)]))

    status = unwrap(sbody)
    state = status.get("state")
    daily_limit = status.get("daily_limit_reached")
    evidence = find_buddy_evidence(vbody, ibody, sbody, kbody)
    log("  相关字段：" + (json.dumps(evidence, ensure_ascii=False) if evidence else "无"))

    if CODE_NO_NETWORK in (vcode, icode, scode, kcode):
        verdict, detail = "NETWORK", "网络不可达，未取得猫猫状态"
    elif any(c in (401, 403) for c in (vcode, icode, scode, kcode)):
        verdict, detail = "AUTH", "认证被拒（HTTP %s/%s/%s/%s），请重新导出 token" % (vcode, icode, scode, kcode)
    elif visible.get("buddy_visible") is False:
        verdict, detail = "FEATURE_NOT_ENABLED", (
            "服务端对该账号未开放猫猫功能（buddy_visible=false, has_buddy=%s）："
            "客户端不会出现成长中心/猫猫入口，也无法激活；签到本身不受影响"
            % visible.get("has_buddy")
        )
    elif "no active buddy" in json.dumps({"i": ibody, "s": sbody, "k": kbody}, ensure_ascii=False).lower():
        verdict, detail = "NO_ACTIVE_BUDDY", "服务端明确返回 no active buddy：账号没有活跃猫猫"
    elif owned_id:
        verdict, detail = "ACTIVE", (
            "buddy_id=%s（%s）：账号已领取活跃猫猫，旅行状态=%s"
            % (owned_id, owned_name or "未命名", state)
        )
    elif visible.get("has_buddy") is False or (icode == 200 and owned is None):
        verdict, detail = "NO_ACTIVE_BUDDY", (
            "功能已开放但尚未领取 Buddy（has_buddy=%s, buddy=null）："
            "在 WorkBuddy 首页右下角黑色猫猫头像打开「成长计划」，完成任务后点「立即领取」"
            % visible.get("has_buddy")
        )
    else:
        explicit_false = any(
            isinstance(v, bool) and not v and any(w in k.lower() for w in ("active", "buddy", "adopt", "owned"))
            for k, v in evidence
        )
        if state in ("traveling", "arrived"):
            verdict, detail = "ACTIVE", "旅行状态为 %s，说明存在活跃猫猫" % state
        elif explicit_false:
            verdict, detail = "NO_ACTIVE_BUDDY", "响应字段显示无活跃猫猫"
        elif state == "idle":
            verdict, detail = "UNKNOWN_IDLE", (
                "status=idle 且未确认已领取 Buddy；若 depart 报 no active buddy，"
                "请在 WorkBuddy 首页右下角黑色猫猫头像打开「成长计划」领取"
            )
        else:
            verdict, detail = "UNKNOWN_STATE", "未识别的旅行状态：%s" % state

    log("=== 结论 ===")
    log("  %s：%s" % (verdict, detail))
    log("  buddy_visible=%s has_buddy=%s buddy_id=%s state=%s daily_limit_reached=%s locations=%s"
        % (visible.get("buddy_visible"), visible.get("has_buddy"), owned_id, state, daily_limit,
           len(config.get("locations") or []) if isinstance(config, dict) else "?"))
    print("RESULT_JSON " + json.dumps({
        "verdict": verdict, "detail": detail,
        "buddy_visible": visible.get("buddy_visible"), "has_buddy": visible.get("has_buddy"),
        "buddy_id": owned_id, "buddy_name": owned_name,
        "state": state, "daily_limit_reached": daily_limit, "evidence": evidence,
    }, ensure_ascii=False))

    if verdict != "ACTIVE":
        alert = "WorkBuddy 猫猫检查：%s\n%s" % (verdict, detail)
        if sckey:
            push_pushplus(sckey, alert)
        elif webhook:
            push_feishu(webhook, alert)
    return 0 if verdict == "ACTIVE" else 1


if __name__ == "__main__":
    sys.exit(main())
