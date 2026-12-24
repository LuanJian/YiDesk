# 代码审计与完善建议

> 2026-12-23。核实「发现但未修」的遗漏项 + 全代码冗余扫描 + 完善建议。
>
> 本文所有结论都经过命令验证，附文件:行号证据。

---

## 一、「发现但未修」的遗漏项核实

上一轮排查按钮摆放时，发现了几处问题但当时判定「合理差异」或「暂不改」。逐个回查当前代码：

| 项 | 当时判定 | 核实结果 | 是否该修 |
|---|---|---|---|
| `TicketListView.vue:109/115` 批量按钮缺 `filter-action` | 移动端隐藏规则不生效，但场景少 | **仍在**（代码未变） | 建议修 |
| `AssetView.vue:173` 删除按钮在 `.row-actions` 外 | 待设备管理专项处理 | **仍在，实测所有行高 66px（正常 33px）** | **必修** |
| `OpenPlatformSettings.vue:41` 操作列无 `.row-actions` | 未发现 | **4 个按钮裸奔，间距 12px** | 建议修 |
| `TemplateSettings.vue:49` 操作列无 `.row-actions` | 未发现 | **2 个按钮，间距 12px** | 建议修 |
| `TemplateSettings.vue:190` 字段表删除按钮无容器 | 未发现 | 1 个按钮，无视觉影响 | 可选 |
| `SettingsView.vue:566` SLA 表删除按钮无容器 | 未发现 | 1 个按钮，无视觉影响 | 可选 |

### 实测证据：有/无 `.row-actions` 容器的差异

| | 按钮间距 | 首按钮左边距 |
|---|---|---|
| 有 `.row-actions` | **6px** | margin 0 |
| 无 `.row-actions` | **12px** | EP 默认 margin-left |

无容器时靠 Element Plus 自带的 `margin-left: 12px`，比统一规范的 6px 宽一倍。

### 另有新发现（上一轮完全没提）

- **桌面端列宽溢出是「横向滚动」而非「压缩」**（实测：14 列各按 `min-width` 完整渲染，合计 1900px，容器 1220px，`overflow-x: auto` 生效，可横向滚动）
  - 所以溢出本身不是 bug，但**横向滚动 + 操作列在固定右侧**的组合，让用户必须滚动才能看到全部列，体验差
  - `AssetView.vue:1079` / `NetworkDeviceView.vue:444` 的 `overflow-x: hidden` 在 `@media (max-width: 768px)` 内，只影响移动端，桌面端不受影响
- `LicenseView.vue` 软件表：7 列，其中「软件描述」320px，合计约 900px，未溢出但描述列偏宽
- `SettingsView.vue` SLA 表：9 列合计 1014px，操作列仅 80px 无 `fixed`，在窄屏会挤压

---

## 二、全代码冗余扫描结果

### 2.1 后端未使用导入（35 处，已过滤误报）

| 类型 | 数量 | 示例 |
|---|---|---|
| **确认死导入** | 12 处 | `admin.py:7 yaml`、`admin.py:475 _os`、`assets.py:379 _AE`、`auth.py:19 notify_service`、`public.py:147 Path`、`core/permissions.py:17 Session`、`models/ledger.py:5 json`、`analytics_service.py:23 TicketEvent`、`audit_service.py:11 defaultdict`、`audit_service.py:23 User/utcnow`、`backup_service.py:35 timezone`、`card_action_service.py:23 User`、`ledger_service.py:9 timedelta`、`notify_service.py:13 timedelta`、`report_service.py:7/9/13 timezone/BytesIO/func`、`stats_service.py:13 PRIORITY_LABELS`、`v12_service.py:7 json` |
| **有 `# noqa: F401` 注释，保留** | 10 处 | `main.py:314-322`（7 个模型注册）、`org.py:43 Asset`、`feishu.py:19 httpx`、`qr.py:19 MeetingRoom` |
| **误报（`from __future__`）** | 剩余 | 全部 `annotations` |

> 注：`auth.py:19` 的 `notify_service` 虽在函数内重复导入（`auth.py:180 as _ns`），顶层那份确实未使用。

### 2.2 前端未使用变量（2 处）

| 文件 | 行 | 内容 |
|---|---|---|
| `BackupSettings.vue` | 783 | `const { value: confirm }` 解构后未使用 |
| `BackupSettings.vue` | 855 | 同上 |

> 这两处是 `ElMessageBox.prompt` 的返回值解构，注释说「确认口令由后端校验」，但解构出的 `confirm` 完全没用。

### 2.3 重复 CSS 规则（32 组完全相同）

最突出的重复：

| 规则 | 重复次数 | 出现文件 |
|---|---|---|
| `.filter-card { margin-bottom: 14px }` | **6 次** | AssetView / KnowledgeView / LicenseView / NetworkDeviceView / PublicSoftwaresView / TicketListView |
| `.filters { display: flex; gap: 10px; align-items: center }` | **5 次** | AssetView / KnowledgeView / LicenseView / NetworkDeviceView / PublicSoftwaresView |
| `.filters { flex-wrap: wrap }` | 4 次 | AnalyticsView / AssetView / LicenseView / NetworkDeviceView |
| `.filters > * { flex-shrink: 1; min-width: 0 }` | 3 次 | AssetView / LicenseView / NetworkDeviceView |
| `.stat-label { font-size: 12px; color: #909399; margin-top: 4px }` | 4 次 | AssetView / LicenseView / MeetingManageView / NetworkDeviceView |
| `.stat-value { font-size: 24px; font-weight: 700 }` | 3 次 | AssetView / LicenseView / NetworkDeviceView |
| `.el-dialog { max-width: calc(100vw - 24px) }` | 3 次 | BackupSettings / OpenPlatformSettings / TemplateSettings |
| `.nowrap { white-space: nowrap }` | 3 次 | AssetView / NetworkDeviceView / TicketDetailView |
| `.pre-wrap { white-space: pre-wrap; word-break: break-word }` | 3 次 | KnowledgeView / PublicKnowledgeView / TicketDetailView |

**根因**：`assets/global.css` 里只定义了这些类的**移动端覆盖**（`@media` 块内），基础样式散落在各组件里各写一遍。

### 2.4 发现的一处不一致

`.stat-value` 在 3 个文件是 `font-size: 24px`，在 `ComplianceView` / `MeetingManageView` 是 `26px`。同名类、不同尺寸。

### 2.5 检查后确认「没有问题」的项

| 检查项 | 结果 |
|---|---|
| 后端注释掉的死代码 | **0 处**（很干净） |
| 前端注释掉的死代码 | **0 处** |
| 重复定义的辅助函数 | 无（`utcnow` / `iso_z` / `_loads_ids` / `_page` 各只有一处） |
| 33 个 `to_dict` | 各模型标准序列化，非冗余 |
| 前端协议映射常量 | 只在 `BackupSettings` 定义一处 |
| 资产类型 vs 工单分类 | 两套独立体系，前端硬编码 `TYPE_OPTIONS` 合理 |

---

## 三、完善建议

### P0：影响功能正确性

1. **修复 `AssetView.vue:173` 删除按钮位置**
   把「删除」移进 `.row-actions` 容器。这一个改动同时解决：按钮错位、行高 66px→33px、间距不一致。

2. **处理资产表 14 列的横向滚动问题**
   实测：各列按 `min-width` 完整渲染（合计 1900px），容器 1220px，需横向滚动才能看全。操作列 `fixed="right"` 常驻，其余列需滚动。
   解法：把低频字段（IP 3.5% / 在线 3.5% / 备注 / 品牌 / 型号）移入查看弹窗，减到 8 列后无需滚动。详见 `DEVICE-TABLE-PLAN.md`。
   > 注：`overflow-x: hidden` 在移动端 `@media` 块内，桌面端是 `auto`，不是问题的原因。

### P1：明显冗余，影响可维护性

3. **补全 4 处缺失的 `.row-actions` 容器**
   `OpenPlatformSettings.vue:41`、`TemplateSettings.vue:49/190`、`SettingsView.vue:566`。
   统一按钮间距为 6px，消除与全站其他表格的差异。

4. **清理 12 处后端死导入**
   单行删除，零风险。

5. **清理 2 处前端未使用变量**
   `BackupSettings.vue:783/855` 的 `confirm` 解构改为 `const { } = await ...` 或直接 `await`。

6. **把重复 CSS 上提到 `global.css`**
   `.filter-card` / `.filters` / `.stat-label` / `.stat-value` / `.nowrap` / `.pre-wrap` 这些跨 3-6 个文件重复的规则，提到全局样式表的基础层（非 `@media` 内）。预计可删除约 200 行重复 CSS。

### P2：可选优化

7. **统一 `.stat-value` 尺寸**
   决定用 24px 还是 26px，全站统一。

8. **`TicketListView` 批量按钮补 `filter-action` class**
   让移动端隐藏规则生效。

9. **`BackupSettings` 的 `confirm` 变量**
   如果「后端校验口令」的设计要保留，至少改成 `await ElMessageBox.prompt(...)` 不解构。

### 建议的实施顺序

```
第 1 步（立刻）：P0-1 删除按钮位置 + P0-2 移除 overflow hidden
                 → 设备管理三个页签立刻可用
第 2 步（低风险）：P1-4 死导入 + P1-5 未使用变量
                 → 纯删除，零风险
第 3 步（统一）：P1-3 row-actions 容器 + P1-6 CSS 上提
                 → 视觉统一，需浏览器验证
第 4 步（可选）：P2 各项
```

---

## 四、与设备管理专项方案的关系

`docs/DEVICE-TABLE-PLAN.md` 里的表格瘦身方案（14 列 → 8 列 + 查看弹窗）与本文的 P0-1/P0-2 是**同一批问题的两个层面**：

- 本文 P0：先修「按钮位置错位」这个 bug（最小改动，立刻见效）
- 专项方案：再做「列瘦身 + 查看弹窗」（较大改动，需要确认）

两者不冲突，建议先做本文 P0，再评估是否推进专项方案。
