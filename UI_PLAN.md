# PlantTrace UI 方案（5 组 × 3 设备 + AI4I，本地多用户版）

> 范围：15 个合成设备工作空间（5 组 × 1 主设备 + 2 派生设备）和 1 个 AI4I 2020 独立公开样本工作空间；本地多用户/权限/会话/审计与工厂 CSV/JSONL 接入框架。
> 产品显示名 PlantTrace；包名/命令仍为 `PlantTrace` / `planttrace`；运行时 `student → asset` 改名已完成。

## 1. 启动方式

```powershell
# 首次：创建管理员（可交互输入，或 PLANTRACE_USER_PASSWORD）
python -m planttrace user create admin --role admin --display-name "值班管理员"
python -m planttrace ui --host 127.0.0.1 --port 8765
```

打开后先进入本地登录页。未配置用户时，登录页提示创建管理员的命令。登录成功后进入工作台；静态报告仍可离线打开、不需要登录。

## 2. 多用户与权限

| 角色 | 查看 | 运行/校准/导出/录入/上传/接入 | 用户管理/审计 |
|---|---|---|---|
| `viewer` | 概览、设备画像 | 否 | 否 |
| `engineer` | 开发者界面 | 是 | 否 |
| `admin` | 开发者界面 | 是 | 是 |

- 会话：HttpOnly + SameSite=Lax Cookie；API 客户端可使用 `Authorization: Bearer <token>`；默认 12 小时。
- UI 顶部显示当前用户与角色、退出按钮；只读用户不显示开发者模式。
- 管理员可通过 CLI 或管理员 HTTP API 管理用户、重置密码、禁用/启用；不能删除/禁用/降级最后一个启用的管理员。
- 用户管理 UI 页面当前未做；通过 `python -m planttrace user ...` 或 `/api/users/*` 操作。
- 审计：登录/登出、用户管理、运行、验证、导出、校准、构建、manifest 保存、录入、上传、接入、设备增删改写入本地审计表；通过 `python -m planttrace audit` 或管理员 `/api/audit` 查看（当前无专用 UI 页面）。
- 这些是本地账户/会话/审计框架，不包含 SSO、企业目录、多租户或第三方认证。

## 3. 浏览器结构

### 顶部

- 设备组/设备/工作空间选择器来自 registry：5 个设备组 × 3 台 + 1 个公开样本 = 16 个工作空间。
- 当前用户/角色 pill 与退出按钮。
- 模式切换：只读用户不显示；工程师/管理员可在“设备/值班经理视图”和“开发者模式”切换。

### 导航

- 展示模式：概览、设备画像。
- 开发者模式：概览、设备画像、任务中心、运行记录、评分校准、数据与导出、运行记录录入、设备管理、设置。
- 只读用户仅看到概览与设备画像，不能执行写操作（服务端同时校验）。

## 4. 页面

### 4.1 概览

- 当前工作空间标题、设备/设备组、合成或公开数据标识、最近会话。
- 摘要：总点检数、整体通过率、高风险模式数、未覆盖模式数、12 任务通过数、距审核/保养天数。
- 任务状态表；评分校准状态；本周摘要。
- 最近会话按当前 workspace 过滤；摘要不硬编码学科/设备标签。
- 派生设备显示相同的 12 任务结构，但数字/健康基线和保养偏移不同；AI4I 显示公开样本标识和 CC-BY-4.0 许可。

### 4.2 设备画像

- 当前设备名称/型号/线体/审核标题、健康指数条、初始/当前画像、历史/摘要。
- AI4I 显示 5 个模式（刀具磨损失效、散热失效、功率失效、过载失效、随机失效）及故障事件样本说明。

### 4.3 任务中心

- 当前工作空间 12 个任务列表、任务类型/难度/状态、选中任务提示词/上下文/输出/评分规则。
- `运行 ReferenceAgent`；`调用真实 LLM`、`工具循环 LLM`需二次确认，且受网络模型规则约束。
- 最近运行按 workspace 过滤。

### 4.4 运行记录

- 按 workspace 的运行列表；单次运行的检查、轨迹与验证结果。

### 4.5 评分校准

- 当前 workspace 的 12 任务 positive/alternative/wrong/partial 结果；运行 `calibrate` 后刷新。
- 16 个工作空间共用同一套冻结阈值；校准报告按 workspace 独立写入。

### 4.6 数据与导出

- 当前 workspace：12 份 Dataset、12 个 Bench、1 份校准报告、1 份静态报告。
- 全局最终产物：192 Dataset、192 Bench、16 校准、16 静态报告。
- Dataset/Bench/校准/静态报告按 workspace_id、task_id 过滤；AI4I 显示 CC-BY-4.0。
- 包含 provenance/license 一览；无失败案例复核数据。

### 4.7 运行记录录入

- 当前 workspace 设备、日期/班次、点检/保养记录、校验、任务时间窗口对齐与重建。
- 只读用户不可写；工程师/管理员可提交；服务端校验角色与数据契约。

### 4.8 设备管理

- 当前 16 台设备、6 个类别（5 个设备组 + 1 个公开样本）；5 个模板（仅主设备）。
- 11 个派生/公开设备受保护、非模板，不可删除；5 个主设备模板可克隆。
- 克隆模板创建新设备仍支持清空运行记录、重置健康指数、手动 workspace_id、已有/新建设备组。
- 派生设备标为 `derived`，AI4I 标为 `public_ai4i`；仅 `ui_asset` 创建的可删除。

### 4.9 设置

- 提供 LLM profile、工作空间设置等；真实模型需要确认。

## 5. 静态报告

```powershell
python -m planttrace report --workspace cnc_demo --out exports/report/cnc.html
python -m planttrace report --workspace cnc_demo_02 --out exports/report/cnc_demo_02.html
python -m planttrace report --workspace ai4i_2020 --out exports/report/ai4i.html
```

- 16 份静态报告可离线打开，`STATIC` 模式不调用认证 API、不显示开发者/写操作。
- 历史五组截图仍保留。

## 6. API 路由（本地认证后）

- 认证：`POST /api/auth/login`、`POST /api/auth/logout`、`GET /api/auth/me`、`GET /api/auth/status`
- 查看：`GET /api/overview`、`/api/asset`、`/api/tasks`、`/api/runs`、`/api/calibration`、`/api/data`、`/api/settings`、`/api/entry-options`、`/api/asset-admin`、`/api/workspaces`、`/api/manifest`
- 管理：`/api/users`、`/api/users/create`、`/api/users/update`、`/api/users/delete`、`/api/audit`
- 操作：`POST /api/run`、`/api/verify`、`/api/export`、`/api/calibrate`、`/api/build`、`/api/manifest`、`/api/upload`、`/api/entry`、`/api/assets/create|update|delete`
- 工厂数据接入：`POST /api/ingest`（engineer/admin）
- 只读用户和执行操作所需角色由服务端强制校验；用户名/角色/审计写入 SQLite。

## 7. 最终截图

当前版本预期使用 `final16_*.png`：

- `final16_01_login.png`
- `final16_02_overview_derived.png`
- `final16_03_ai4i_overview.png`
- `final16_04_asset_admin.png`
- `final16_05_data_export.png`
- `final16_06_task_center.png`

历史五组/CNC 试点截图保留在 `deliverables/screenshots/final_*.png` 和 `pt_*.png`。
