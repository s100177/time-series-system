# OpenClaw + 钉钉群 多智能体识别失败排障实录（2026-03-13）

## 背景

目标环境：

- Profile: `agents-lab`
- Gateway 端口：`18889`
- 钉钉群号：`164015018355`
- 期望：主智能体 `main` + 8 个子智能体（`planner/ideator/critic/surveyor/coder/writer/reviewer/scout`）可在群聊场景下被识别和调用

用户反馈症状：

1. 端口改到 `18889` 后，群聊里经常“没回应”
2. 明明配置了 8 个智能体，但在群里问“有几个智能体”时，系统只回答有 1 个（`main`）

---

## 一、问题总览（结论先行）

这次不是单一故障，而是多个问题叠加：

1. **命令使用姿势混淆 profile**
   - 错误写法会导致 CLI 读错配置，表现为“改了不生效”。
   - 正确写法应统一使用：`openclaw --profile agents-lab ...`

2. **多智能体“看不到”的核心根因是配置权限，不是 agents.list 缺失**
   - `agents.list` 确实有 9 个（`main` + 8）。
   - 但 `agents_list` 工具结果显示 `allowAny: false`，且只返回 `main`。
   - 根因是 `main` 未配置 `subagents.allowAgents`，导致默认仅允许自己。

3. **钉钉链路存在间歇性网络抖动**
   - 日志中出现 `ECONNRESET` / `WebSocket closed (1006)`。
   - 这会导致“发了消息但没响应”的体感问题，和第 2 点叠加后更难定位。

---

## 二、现象与证据

## 1) 配置里确实存在 8 个子智能体

命令：

```bash
openclaw --profile agents-lab config get agents.list
```

结果要点：

- 返回了 `main` + `planner/ideator/critic/surveyor/coder/writer/reviewer/scout`
- 说明“未配置子智能体”不是事实

## 2) 但群会话中 `agents_list` 只返回 main

从会话转录中看到（旧状态）：

```json
{
  "requester": "main",
  "allowAny": false,
  "agents": [
    { "id": "main", "configured": true }
  ]
}
```

这说明：

- 运行态允许列表把 `main` 限死了
- 问题不是“看不到配置文件”，而是“可用权限列表里只有 main”

## 3) Gateway 与钉钉连接曾经抖动

日志关键词（历史）：

- `Client network socket disconnected ... ECONNRESET`
- `WebSocket closed event (code: 1006, reason: )`

影响：

- 某些时段消息入站/回包不稳定

---

## 三、根因定位

OpenClaw 当前行为关键点：

- `agents_list` 不是简单遍历 `agents.list`
- 它会基于“请求者 agent（此处为 `main`）的 `subagents.allowAgents`”计算可见范围

也就是：

- `main` 没有 `subagents.allowAgents` 时，常见表现是只允许 `main` 自己
- 即使你配置了 8 个 agent，也会在群里表现为“只有 1 个”

---

## 四、最终修复方案

在 `~/.openclaw-agents-lab/openclaw.json` 里，为 `agents.list` 中 `id=main` 增加：

```json
"subagents": {
  "allowAgents": ["*"]
}
```

然后重启网关：

```bash
systemctl --user restart openclaw-gateway-agents-lab.service
```

---

## 五、修复后的验证链（必须全做）

排障必须“证据闭环”，不是“改了就算”。

## 1) 配置合法

```bash
openclaw --profile agents-lab config validate
```

期望：`Config valid`

## 2) 配置值已写入

```bash
openclaw --profile agents-lab config get agents.list | jq '.[] | select(.id=="main")'
```

期望看到：

```json
"subagents": {
  "allowAgents": ["*"]
}
```

## 3) 服务已生效在正确端口

```bash
openclaw --profile agents-lab gateway status
```

期望：

- `RPC probe: ok`
- `Listening: 127.0.0.1:18889`

## 4) 会话级验证（最关键）

对目标群会话触发一次 `agents_list`（或在群里提问同义问题），应看到：

```json
{
  "requester": "main",
  "allowAny": true,
  "agents": [
    {"id":"main"},
    {"id":"planner"},
    {"id":"ideator"},
    {"id":"critic"},
    {"id":"surveyor"},
    {"id":"coder"},
    {"id":"writer"},
    {"id":"reviewer"},
    {"id":"scout"}
  ]
}
```

这一步代表“群会话实际可见”恢复，而不是只在本地配置层恢复。

---

## 六、下次再遇到时的 5 分钟快速 SOP

按顺序跑，不要跳步。

1. **先确认 profile 用法统一**
   - 全部命令都用：`openclaw --profile agents-lab ...`

2. **确认配置里 agent 存在**
   - `openclaw --profile agents-lab config get agents.list`

3. **确认 main 的可见权限**
   - 看 `main.subagents.allowAgents` 是否为 `["*"]` 或明确列出 8 个 agent

4. **重启并看 gateway 状态**
   - `systemctl --user restart openclaw-gateway-agents-lab.service`
   - `openclaw --profile agents-lab gateway status`

5. **看入站日志确认消息有没有进来**
   - `journalctl --user -u openclaw-gateway-agents-lab.service -n 200 --no-pager`
   - 关注 `DingTalk Inbound`、`ECONNRESET`、`1006`

如果第 2/3 步正常但仍“没回应”，优先排查网络抖动或钉钉侧连接状态。

---

## 七、常见坑位清单

1. `openclaw gateway --profile agents-lab ...` 这类写法容易造成误判  
   建议固定为：`openclaw --profile agents-lab gateway ...`

2. “配置里有 8 个”不等于“会话里可见 8 个”  
   必须看 `agents_list` 的 `allowAny` 和结果集。

3. 只改不验一定会复发  
   没有“配置 + 服务 + 会话 + 入站日志”四段证据，就不算真正修复。

4. 钉钉连接抖动会制造假象  
   即使配置修好了，网络不稳时也会出现“发了没回”。

---

## 八、建议的长期加固

1. 固化一条日常巡检命令（每次变更后执行）
2. 把 `main.subagents.allowAgents` 作为基线配置，禁止回退为空
3. 对 `journalctl` 里的 `ECONNRESET/1006` 建立告警阈值（例如 10 分钟内超过 N 次）
4. 在群里做标准化验收语句：
   - `你有哪些智能体`
   - `@planner 回复 1`
   - `@coder 回复 1`

---

## 附：本次核心修复摘要

- 修复时间：2026-03-13（北京时间）
- 修复项：`main.subagents.allowAgents=["*"]`
- 端口：`18889`（已确认）
- 结果：`agents_list` 从 `allowAny:false(仅main)` 变为 `allowAny:true(9个全可见)`
- 风险备注：钉钉链路仍可能有间歇性网络抖动，需要并行监控连接稳定性

