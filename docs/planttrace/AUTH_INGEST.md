# PlantTrace 本地多用户、权限、审计与工厂数据接入

> 状态：本地可交付框架，已通过自动测试；**不是**第三方生产认证、SSO/企业目录或多租户产品。
> 当前没有接真实工厂数据；AI4I 2020 是独立公开基准样本，不是真实工厂生产数据。

## 1. 启动与账户

```powershell
# 默认本地认证库：.planttrace/auth.sqlite3（已 gitignore）
python -m planttrace user create admin --role admin --display-name "值班管理员"
python -m planttrace ui --host 127.0.0.1 --port 8765
```

- 可用 `PLANTRACE_AUTH_DB` 指定其他 SQLite 路径。
- 密码：至少 8 位；PBKDF2-HMAC-SHA256，310,000 次迭代，随机盐。
- 会话：12 小时；Cookie 为 HttpOnly + SameSite=Lax；也支持 `Authorization: Bearer <token>`。
- 可通过 `PLANTRACE_SESSION_TTL_SECONDS` 调整会话时长（60 秒–7 天）。
- 若经 HTTPS 暴露，可设置 `PLANTRACE_COOKIE_SECURE=1` 使用 Secure Cookie。

## 2. 角色权限

| 角色 | 只读查看 | 运行/校准/导出/录入/上传/接入 | 用户管理 | 审计查看 |
|---|---|---|---|---|
| `viewer` | 是 | 否 | 否 | 否 |
| `engineer` | 是 | 是 | 否 | 否 |
| `admin` | 是 | 是 | 是 | 是 |

- 服务端按路由强制校验；前端对只读用户隐藏开发者模式。
- 不能删除、禁用或降级最后一个启用的管理员；管理员不能删除/禁用当前登录用户。
- 用户管理 UI 页面当前未实现；可使用 CLI 或管理员 API。

## 3. 用户管理

```powershell
python -m planttrace user create operator --role engineer --display-name "工程师"
python -m planttrace user list
python -m planttrace user set-role operator --role viewer
python -m planttrace user display-name operator "新名称"
python -m planttrace user reset-password operator
python -m planttrace user disable operator
python -m planttrace user enable operator
python -m planttrace user delete operator
```

- `--password` 可直接传密码但不推荐；也可设置 `PLANTRACE_USER_PASSWORD` 或交互输入。
- 重置密码/禁用会撤销该用户现有会话。
- HTTP：`GET /api/users`、`POST /api/users/create`、`POST /api/users/update`、`POST /api/users/delete`（仅管理员）。
- `POST /api/auth/login` 返回 `user`、`token`（Bearer 使用）、`expires_at`。

## 4. 审计

```powershell
python -m planttrace audit --limit 200
```

记录动作包括：`login`、`logout`、`user_create`、`user_update`、`user_delete`、`run`、`verify`、`export`、`calibrate`、`build`、`manifest_save`、`entry`、`upload`、`ingest`、`asset_create`、`asset_update`、`asset_delete`。

- 审计表包含时间、用户、动作、目标、结果和有限详情；不记录密码或会话 token。
- 管理员可通过 `GET /api/audit` 查看。当前没有审计归档/轮转策略或 UI 页面。

## 5. 工厂数据接入

标准 schema（工厂字段需要先映射/清洗）：

### logs

`date, failure_mode_id, check_id, passed, duration_sec`；可选 `shift`、`attempt`、`asset_id`（若提供必须等于当前工作空间设备 ID）。

`passed` 支持布尔或 `true/false/1/0/yes/no/pass/fail` 字符串（CSV 场景）。

### maintenance

`date, failure_mode_id, action, duration_min`；可选 `note`、`asset_id`（同样校验）。

### 文件与 API

```powershell
python -m planttrace ingest --workspace cnc_demo_02 --kind logs --file logs.csv
python -m planttrace ingest --workspace cnc_demo_02 --kind maintenance --file maintenance.jsonl
python -m planttrace ingest --workspace cnc_demo_02 --kind logs --file logs.csv --align --no-rebuild
```

- `--format` 可显式指定 `csv/jsonl/json`；未指定时按扩展名判断。
- HTTP：`POST /api/ingest`，需 engineer/admin 会话或 Bearer token：
  - JSON 体：`workspace`、`kind`、`format`、`content`（CSV/JSONL 文本），或 `workspace`、`kind`、`records` 数组；
  - 可选 `align_manifest`（默认 false）、`rebuild`（默认 true）。
- 接入校验：资产、故障模式、点检项、日期、passed、时长；错误会整体拒绝。
- 写入：`source=factory_ingest`、`WO-FACTORY-*`、`WO-M-FACTORY-*`；日志追加到 `snapshot/logs/YYYY-MM-DD.jsonl`，保养追加到 `maintenance_history.csv`。
- 单次最多 500 条；更大文件请分批。任务重建/对齐按参数执行。
- 不建立真实工厂连接；专用 ETL/PLC/SCADA 适配器、字段映射确认和隐私评估需要后续与用户一起做。

## 6. 安全边界与后续

- 目前仅适合本地/受控内网使用；不要直接暴露到公网。
- 未实现 SSO/OIDC、企业目录、MFA、权限细分到 workspace、加密静态数据库、审计轮转/外部 SIEM、渗透测试或第三方认证。
- 如需生产部署，应补充：HTTPS/反向代理、身份提供商集成、密钥管理、数据库备份/恢复、访问日志外部留存、威胁建模和正式安全审查。
- 当前 SQLite 账户库和 `/api` 仅为 PlantTrace 本地演示/Demo 框架；不能把“具备本地登录/审计”表述为“已获生产级安全认证”。
- 真实工厂数据接入必须由数据所有者授权，满足隐私、保留和网络安全要求。
