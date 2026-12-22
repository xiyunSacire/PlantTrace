# PlantTrace 数据许可与来源（5 组 × 3 设备 + AI4I 2020）

## 1. 当前版本

- **代码许可**：MIT；见根目录 [LICENSE](<LICENSE>)。
- **15 个合成设备工作空间**：CC0-1.0（公共领域贡献）。
  - 5 个设备组 × 3 台设备（1 台主设备 + 2 台派生设备）。
  - 每工作空间：8 个故障模式、48 个点检项、96 条点检日志、15 条保养记录、2 版设备周报、12 条待质检原始日志。
  - 15 个工作空间合计：120 个模式节点、720 个点检项、1,440 条日志、225 条保养记录、30 版报告、180 条 incoming 日志。
  - 来源：`tools/build_plant_demo.py` 确定性标准库生成器；主设备随机种子 1000–1007，派生设备 2000–2007 / 3000–3007。
- **AI4I 2020 独立公开工作空间**：`ai4i_2020`，1 个工作空间。
  - 来源：UCI Machine Learning Repository，dataset 601，AI4I 2020 Predictive Maintenance Dataset。
  - 引用：AI4I 2020 Predictive Maintenance Dataset [Dataset]. (2020). UCI Machine Learning Repository. https://doi.org/10.24432/C5HS5C.
  - 许可：**CC BY 4.0**（必须署名、保留许可和更改说明）：https://creativecommons.org/licenses/by/4.0/
  - 原始 CSV：`workspaces/ai4i_2020/raw/ai4i2020.csv`（10,000 行；来源/许可说明见 `raw/SOURCE.md`）。
  - AI4I 本身是合成工业预测性维护基准数据，不是真实工厂数据。
  - 使用方式：保留五模式列中任一为 1 的全部 348 行，形成**故障事件增强样本**；不是代表性故障率样本。TWF/HDF/PWF/OSF/RNF 标签来自原始数据；日期、点检/工单 ID、检查项、保养、报告、画像和 incoming 行是 PlantTrace 合成任务覆盖层（MIT）。
  - 原始 CSV 许可 CC BY 4.0；该工作空间的 PlantTrace 任务覆盖层和派生结构按 MIT/CC0 兼容方式提供。导出 Dataset/Bench/校准/静态报告标注 `license: CC-BY-4.0` 并保留 provenance。

## 2. 溯源与许可证据

每个工作空间的 `provenance.json`（例如 `workspaces/cnc_demo/provenance.json`、`workspaces/ai4i_2020/provenance.json`）登记：

- `workspace_id`、`version`、`synthetic`、`license`；
- 生成器/来源、随机种子或源数据选择方法；
- 派生工作空间的 `derived_from` 与 `derivation` 说明；
- AI4I 的源 URL、引用、原始 CSV 位置、样本选择方法和许可 URL；
- 无真实企业/员工/生产数据的隐私声明与免责声明。

每个 `workspace_manifest.json` 的 `license` 与 `source` 字段指向同一许可/溯源；任务 JSON、Dataset、Bench、校准报告和静态报告继承对应许可。

## 3. 再分发与使用边界

- 合成数据可按 CC0-1.0 使用；请保留 provenance 与 `raw/SOURCE.md`，避免被误认为真实设备数据。
- AI4I 数据再分发请保留 CC BY 4.0 署名、来源/许可链接和改动说明（本样本为故障事件增强子集，并叠加合成任务层）。
- 当前不含真实企业数据、真实员工个人信息、真实工厂接口或公开工业数据之外的其他数据源。
- 用户库（`.planttrace/auth.sqlite3`）是本地账户/会话/审计数据库，不是数据许可材料，且已加入 `.gitignore`。
- 旧教育版本和旧公开数据集派生资产保存在本地 `studytrace-education-snapshot` tag 与仓库外归档中，不在当前版本分发。
- 派生设备不是独立的现实设备；其文件体现同一设备组的合成设计变体。

## 4. 当前限制

- 15 个合成工作空间和 AI4I 样本均不能用于真实设备维护决策、客户审核或生产质量认证。
- AI4I 是公开基准的增强故障样本，不代表真实工厂运行分布；不得把它描述为“真实工厂数据”。
- 生产级认证、真实工厂接入、企业 SSO/多租户和正式渗透测试未完成；本地多用户/权限/审计框架不等同于第三方认证。
- 工厂数据接入仅提供标准 schema 的 CSV/JSONL 框架，实际工厂字段映射、授权和隐私评估由用户/后续适配器完成。

## 5. 历史许可材料

- CNC 试点阶段旧文档与旧样例仍保留在 `deliverables/` 的 CNC 试点复核材料中，供追溯。
- 旧教育/旧公开数据集派生数据的许可说明随旧版本归档；当前 `README`、`DATA_LICENSES` 和注册表不引用它们。
