<template>

  <el-tabs v-model="tab" class="settings">

    <!-- 用户管理 -->

    <el-tab-pane label="用户管理" name="users">      <div class="toolbar">

        <el-input v-model="userQ" placeholder="搜索用户" clearable style="width: 200px" @keyup.enter="loadUsers" @clear="loadUsers" />

        <!--  新增筛选：角色 / 部门 -->

        <el-select v-model="userFilter.role" placeholder="全部角色" clearable style="width: 140px" @change="loadUsers">

          <el-option label="管理员" value="admin" />

          <el-option label="工程师" value="engineer" />

          <el-option label="员工" value="employee" />

        </el-select>

        <el-select v-model="userFilter.department" placeholder="全部部门" clearable filterable style="width: 140px" @change="loadUsers">

          <el-option v-for="d in orgDepts" :key="d" :label="d" :value="d" />

        </el-select>

        <el-button type="primary" plain @click="openUser(null)"><el-icon><Plus /></el-icon>&nbsp;新增用户</el-button>

      </div>

      <!-- 布局对齐操作审计——筛选 toolbar 独立，表格 el-card 外框 -->

      <el-card shadow="never">

      <el-table :data="pagedUsers" v-loading="userLoading" stripe size="small" class="settings-table">

        <!--  列顺序：账户状态 → 账户 → 姓名 → 角色 → 部门 → IM绑定 → 操作 -->

        <el-table-column label="账户状态" width="90" fixed="left">

          <template #default="{ row }">

            <el-tag :type="row.is_active ? 'success' : 'danger'" size="small" effect="plain">{{ row.is_active ? '正常' : '停用' }}</el-tag>

          </template>

        </el-table-column>

        <el-table-column prop="username" label="账户" min-width="120" fixed="left" />

        <!-- 姓名列按四个汉字定宽：4×14 + 单元格内边距 16 = 72，留余量取 80 -->
        <el-table-column v-if="!isMobile" prop="name" label="姓名" width="80" show-overflow-tooltip />

        <el-table-column v-if="!isMobile" label="角色" min-width="90">

          <template #default="{ row }">

            <el-tag :type="({ admin: 'danger', engineer: 'warning', employee: 'info' } as any)[row.role]" size="small">

              {{ ({ admin: '管理员', engineer: '工程师', employee: '员工' } as any)[row.role] }}

            </el-tag>

          </template>

        </el-table-column>

        <!-- 部门列按六个汉字定宽：6×14=84 + 单元格内边距 16 + 省略号余量 2 = 102 -->
        <el-table-column v-if="!isMobile" prop="department" label="部门" width="102" show-overflow-tooltip />

        <el-table-column v-if="!isMobile" label="IM 绑定" min-width="180">

          <template #default="{ row }">

            <el-tag v-if="row.dingtalk_userid" size="small" type="primary" effect="plain">钉钉</el-tag>

            <el-tag v-if="row.feishu_open_id" size="small" type="success" effect="plain">飞书</el-tag>

            <el-tag v-if="row.wecom_userid" size="small" effect="plain">企微</el-tag>

            <span v-if="!row.dingtalk_userid && !row.feishu_open_id && !row.wecom_userid" class="muted">未绑定</span>

          </template>

        </el-table-column>

        <!-- 操作列（桌面端固定四个按钮位：编辑 / 密钥 / 请假 / 删除，不适用的置灰而非隐藏——
             每行按钮数一致、纵向对齐、列内无空白；移动端沿用「隐藏不适用按钮」的紧凑布局） -->

        <el-table-column :width="isMobile ? 110 : 228" fixed="right">

          <template #default="{ row }">

            <div class="row-actions">

              <el-button size="small" @click="openUser(row)">编辑</el-button>

              <!-- 启用状态在「编辑」弹窗内设置（管理员账号不可停用） -->

              <!-- 密钥：仅管理员 / 工程师；移动端隐藏 -->

              <el-button

                v-if="!isMobile"

                size="small" type="primary" plain

                :disabled="!(row.role === 'admin' || row.role === 'engineer')"

                :title="row.role === 'admin' || row.role === 'engineer' ? '' : '仅管理员 / 工程师可设置安全密钥'"

                @click="openGate(row)">密钥</el-button>

              <!-- 请假 / 复工：仅工程师；移动端非工程师不显示 -->

              <el-button

                v-if="!isMobile || row.role === 'engineer'"

                size="small"

                :type="row.status === 'leave' ? 'success' : 'warning'"

                plain

                :disabled="row.role !== 'engineer'"

                :title="row.role === 'engineer' ? '' : '仅工程师支持请假'"

                @click="toggleLeave(row)"

              >{{ row.status === 'leave' ? '复工' : '请假' }}</el-button>

              <!-- 删除（软删除：保留工单历史关联；管理员账号不可删除；移动端隐藏） -->

              <el-button

                v-if="!isMobile"

                size="small" type="danger" plain

                :disabled="row.role === 'admin'"

                :title="row.role === 'admin' ? '管理员账号不可删除' : ''"

                @click="removeUser(row)">删除</el-button>

            </div>

          </template>

        </el-table-column>

      </el-table>

        <el-pagination

          v-model:current-page="userPage"

          :page-size="20"

          :total="users.length"

          layout="total, prev, pager, next"


        />

      </el-card>

      <!-- 每账号安全密钥弹窗（重设计：状态头/密钥块/步骤说明/警示区） -->

      <el-dialog v-model="gateVisible" width="620px" class="gate-dialog">

        <template #header>

          <div class="gd-header">

            <el-icon :size="20" color="#2f6fed"><Key /></el-icon>

            <b>后台访问安全密钥</b>

            <el-tag :type="gateInfo.enabled ? 'success' : 'info'" size="small" effect="plain">

              {{ gateInfo.enabled ? '已启用' : '未生成' }}

            </el-tag>

          </div>

        </template>

        <!-- 账号信息条 -->

        <div class="gd-user" v-if="gateUser">

          <el-icon :size="16"><User /></el-icon>

          <span class="gd-user-name">{{ gateUser.name || gateUser.username }}</span>

          <span class="gd-user-account">@{{ gateUser.username }}</span>

          <el-tag size="small" :type="gateUser.role === 'admin' ? 'danger' : 'warning'" effect="plain">

            {{ gateUser.role === 'admin' ? '管理员' : '工程师' }}

          </el-tag>

        </div>

        <template v-if="gateInfo.enabled">

          <!-- 准入密钥 -->

          <div class="gd-section-title">准入密钥</div>

          <div class="gd-keybox dark">

            <code>{{ gateInfo.key }}</code>

            <el-button size="small" text class="gd-copy" @click="copyGate(gateInfo.key)">

              <el-icon style="margin-right: 3px"><CopyDocument /></el-icon>复制

            </el-button>

          </div>

          <!-- 准入链接 -->

          <div class="gd-section-title">准入链接<span class="gd-section-hint">发给该账号的使用者，访问一次即完成准入</span></div>

          <div class="gd-keybox light">

            <code>{{ gateInfo.gate_url }}</code>

            <el-button size="small" text class="gd-copy" @click="copyGate(gateInfo.gate_url)">

              <el-icon style="margin-right: 3px"><CopyDocument /></el-icon>复制

            </el-button>

          </div>

          <!-- 使用方式 -->

          <div class="gd-steps">

            <div class="gd-step"><span class="gd-step-no">1</span>使用者访问准入链接，自动跳转登录页并记住该设备（30 天内免重复）</div>

            <div class="gd-step"><span class="gd-step-no">2</span>也可在登录页地址后追加 <code class="gd-inline">?k=密钥</code>，随登录提交完成准入</div>

          </div>

          <el-alert
type="warning" :closable="false" show-icon class="gd-warn"

            title="重置影响" description="重置后旧密钥与该账号已准入的设备立即失效，需将新链接重新分发给使用者。" />

        </template>

        <template v-else>

          <el-result icon="info" title="该账号尚未生成安全密钥" sub-title="当前可直接登录后台；生成后必须持密钥访问后台（员工账号不使用密钥）">

            <template #extra>

              <el-button type="primary" :loading="gateGenerating" @click="resetGate">生成密钥</el-button>

            </template>

          </el-result>

        </template>

        <template #footer>

          <el-button @click="gateVisible = false">关闭</el-button>

          <el-button v-if="gateInfo.enabled" type="warning" :loading="gateGenerating" @click="resetGate">重置密钥</el-button>

        </template>

      </el-dialog>

    </el-tab-pane>

    <!-- 操作日志：登录记录 + 操作审计合并为一张明细（最新在前）；点击 账号/姓名/IP 直接筛选 -->

    <el-tab-pane label="操作日志" name="loginlogs" lazy>

      <!-- 筛选工具行：列点击筛选标签 + 日期范围 + 类型；统计条靠右，放不下时整条换行 -->

      <div class="toolbar log-toolbar" style="margin-bottom: 10px">

        <!-- 列点击筛选标签（账号/姓名/IP 各自独立 v-if，避免 v-for 整体移除时 EP 过渡钩子卡住） -->

        <el-tag v-if="logQuery.username" closable type="primary" effect="plain" style="height: 32px; padding: 0 10px" @close="clearLogFilter('username')">

          账号：{{ logQuery.username }}

        </el-tag>

        <el-tag v-if="logQuery.name" closable type="primary" effect="plain" style="height: 32px; padding: 0 10px" @close="clearLogFilter('name')">

          姓名：{{ logQuery.name }}

        </el-tag>

        <el-tag v-if="logQuery.ip" closable type="primary" effect="plain" style="height: 32px; padding: 0 10px" @close="clearLogFilter('ip')">

          来源 IP：{{ logQuery.ip }}

        </el-tag>

        <el-date-picker

          v-model="logQuery.range"

          type="daterange"

          value-format="YYYY-MM-DD"

          range-separator="至"

          start-placeholder="开始"

          end-placeholder="结束"

          style="width: 260px"

          @change="loadLogs()"

        />

        <el-select v-model="logQuery.type" placeholder="全部类型" clearable style="width: 140px" @change="loadLogs()">

          <el-option v-for="(label, k) in LOG_TYPES" :key="k" :label="label" :value="k" />

        </el-select>

        <el-button type="primary" @click="loadLogs()">查询</el-button>

        <!-- 统计条（靠右）：仅在选定类型时显示该类型的数量；全部类型时不占位 -->

        <div v-if="logStatGroups.length" class="log-stat-bar">

          <span v-for="g in logStatGroups" :key="g[0]" class="log-stat-item">

            {{ g[0] }} <b :class="{ 'stat-bad': g[2] }">{{ g[1] }}</b>

          </span>

        </div>

      </div>

      <el-card shadow="never">

        <el-table :data="opLogs" size="small" stripe v-loading="logLoading">

          <el-table-column label="类型" width="90">

            <template #default="{ row }">

              <el-tag :type="logTagType(row.type)" size="small" effect="plain">{{ row.type_label }}</el-tag>

            </template>

          </el-table-column>

          <el-table-column prop="created_at" label="时间" width="160">

            <template #default="{ row }">{{ formatDateTime(row.created_at) }}</template>

          </el-table-column>

          <!-- 账号/姓名/来源 IP 列：点击单元格快速筛选（与工单列表分类筛选体验一致）；系统事件无操作人，不可筛选 -->

          <el-table-column prop="username" label="账号" width="110" class-name="col-log-filter">

            <template #default="{ row }">

              <span v-if="row.username" class="log-link" :class="{ active: logQuery.username === row.username }" @click="filterLog('username', row.username)">{{ row.username }}</span>

            </template>

          </el-table-column>

          <el-table-column v-if="!isMobile" prop="name" label="姓名" width="110" class-name="col-log-filter">

            <template #default="{ row }">

              <span v-if="row.name" class="log-link" :class="{ active: logQuery.name === row.name }" @click="filterLog('name', row.name)">{{ row.name }}</span>

              <span v-else class="muted">-</span>

            </template>

          </el-table-column>

          <el-table-column v-if="!isMobile" prop="ip" label="来源 IP" width="130" class-name="col-log-filter">

            <template #default="{ row }">

              <span v-if="row.ip" class="log-link" :class="{ active: logQuery.ip === row.ip }" @click="filterLog('ip', row.ip)">{{ row.ip }}</span>

            </template>

          </el-table-column>

          <!-- 工单：仅操作审计有；点击进入工单详情 -->

          <el-table-column label="工单" width="140">

            <template #default="{ row }">

              <el-link v-if="row.ticket_id" type="primary" :underline="false" @click="$router.push(`/tickets/${row.ticket_id}`)">{{ row.ticket_no }}</el-link>

            </template>

          </el-table-column>

          <el-table-column prop="detail" label="说明" min-width="220" show-overflow-tooltip />

        </el-table>

        <el-pagination

          v-model:current-page="logPage"

          :page-size="20"

          :total="logTotal"

          layout="total, prev, pager, next"

          @current-change="loadLogs(false)"

        />

      </el-card>

    </el-tab-pane>

    <!-- 智能分派：分派规则（DispatchSettings）→ 工单模板 → SLA 规则，均为模块卡片，不再用分隔线单独标注 -->

    <el-tab-pane label="智能分派" name="dispatch" lazy>

      <DispatchSettings />

      <TemplateSettings />

      <!-- SLA 模板：复杂度档位 × 优先级 → 时限 + 计时制 + 里程碑（多维矩阵，取代原按优先级的单维规则） -->

      <ModuleCard title="SLA 模板" hint="按复杂度档位配置响应与解决时限。匹配顺序：阻断性 → 复杂度档位+优先级 → 档位 → 优先级 → 全局默认；剩余 20% 预警">

        <template #actions>

          <!-- 卡片头操作组：与其余 ModuleCard 一致用紧凑间距，不复用表格行内的 .row-actions -->

          <div style="display: flex; gap: 8px">

            <el-button type="primary" plain size="small" @click="addSlaTemplate"><el-icon><Plus /></el-icon>&nbsp;新增模板</el-button>

            <el-button type="primary" size="small" :loading="slaSaving" @click="saveSla">保存模板</el-button>

          </div>

        </template>

        <el-table :data="slaTemplates" size="small" class="sla-table">

          <el-table-column label="模板名称" :min-width="isMobile ? 110 : 140">

            <template #default="{ row }">

              <el-input v-model="row.name" size="small" placeholder="如：疑难攻关" />

            </template>

          </el-table-column>

          <el-table-column label="复杂度档位" :min-width="isMobile ? 90 : 110">

            <template #default="{ row }">

              <el-select v-model="row.complexity_band" size="small" clearable placeholder="不限" style="width: 100%">

                <el-option v-for="b in complexityBands" :key="b.value" :label="b.label" :value="b.value" />

              </el-select>

            </template>

          </el-table-column>

          <el-table-column label="优先级" :min-width="isMobile ? 90 : 110">

            <template #default="{ row }">

              <el-select v-model="row.priority" size="small" clearable placeholder="不限" style="width: 100%">

                <el-option v-for="(label, key) in PRIORITY_LABELS" :key="key" :label="`${PRIORITY_CODES[key]} ${label}`" :value="key" />

              </el-select>

            </template>

          </el-table-column>

          <el-table-column label="响应（分钟）" :min-width="isMobile ? 110 : 130">

            <template #default="{ row }">

              <el-input-number v-model="row.response_minutes" :min="1" :max="10080" size="small" controls-position="right" style="width: 100%" />

            </template>

          </el-table-column>

          <el-table-column label="解决（分钟）" :min-width="isMobile ? 110 : 130">

            <template #default="{ row }">

              <el-input-number v-model="row.resolve_minutes" :min="1" :max="43200" size="small" controls-position="right" style="width: 100%" />

            </template>

          </el-table-column>

          <el-table-column label="计时制" :min-width="isMobile ? 100 : 120">

            <template #default="{ row }">

              <el-select v-model="row.calendar_mode" size="small" style="width: 100%">

                <el-option label="5×8 工作日" value="business" />

                <el-option label="7×24 连续" value="natural" />

              </el-select>

            </template>

          </el-table-column>

          <el-table-column label="里程碑（分钟）" :min-width="isMobile ? 110 : 130">

            <template #default="{ row }">

              <el-input-number v-model="row.milestone_minutes" :min="0" :max="43200" size="small" controls-position="right" style="width: 100%" />

            </template>

          </el-table-column>

          <!-- 超时/里程碑未达标时升级给谁：管理员 or 疑难专家组（管理员 + ops_type=工程师） -->
          <el-table-column label="升级对象" :min-width="isMobile ? 110 : 130">

            <template #default="{ row }">

              <el-select v-model="row.escalate_to" size="small" style="width: 100%">

                <el-option label="管理员" value="admin" />

                <el-option label="疑难专家组" value="expert" />

              </el-select>

            </template>

          </el-table-column>

          <!-- 标签映射：命中的分类直接走本模板，优先级高于档位匹配（用于「某分类强制走某 SLA」） -->
          <el-table-column label="分类映射" :min-width="isMobile ? 150 : 220">

            <template #default="{ row }">

              <el-select

                v-model="row.match_categories"

                size="small" multiple filterable collapse-tags collapse-tags-tooltip

                placeholder="留空 = 不按分类匹配" style="width: 100%"
              >

                <el-option v-for="c in categories" :key="c" :label="c" :value="c" />

              </el-select>

            </template>

          </el-table-column>

          <el-table-column label="启用" width="64">

            <template #default="{ row }"><el-switch v-model="row.enabled" size="small" /></template>

          </el-table-column>

          <el-table-column label="操作" :width="isMobile ? 70 : 80">

            <template #default="{ $index }">

              <div class="row-actions">

                <el-button size="small" type="danger" plain @click="slaTemplates.splice($index, 1)">删除</el-button>

              </div>

            </template>

          </el-table-column>

        </el-table>

      </ModuleCard>

    </el-tab-pane>

    <!-- 数据备份 -->

    <el-tab-pane label="数据备份" name="backup" lazy>

      <BackupSettings />

    </el-tab-pane>

    <!-- 系统信息 -->

    <el-tab-pane label="消息推送" name="system">

      <ModuleCard title="渠道状态" hint="渠道凭据在 config.yaml 中配置，修改后需重启服务生效。三家平台的申请步骤见 docs/DEPLOY.md「三平台接入指引」">

        <el-row :gutter="14">

          <el-col :span="8" v-for="ch in systemInfo.channels" :key="ch.name">

            <el-card shadow="never" class="channel-card">

              <div class="channel-head">

                <b>{{ ch.display_name }}</b>

                <el-tag :type="ch.ready ? 'success' : 'info'" size="small">{{ ch.ready ? '已连接' : '未连接' }}</el-tag>

              </div>

              <div class="muted">{{ ch.mode }}</div>

            </el-card>

          </el-col>

        </el-row>

      </ModuleCard>

      <ModuleCard title="系统信息">

        <el-descriptions :column="2" border size="small">

          <el-descriptions-item label="应用名">{{ systemInfo.app_name }}</el-descriptions-item>

          <el-descriptions-item label="对外地址">{{ systemInfo.public_base_url }}</el-descriptions-item>

          <el-descriptions-item label="数据库">{{ systemInfo.database_url }}</el-descriptions-item>

          <el-descriptions-item label="通知队列">

            <span>{{ systemInfo.outbox?.pending || 0 }} 条待投递 / {{ systemInfo.outbox?.failed || 0 }} 条失败</span>

            <el-button link type="primary" style="margin-left: 8px" @click="openFailedOutbox">查看失败</el-button>

          </el-descriptions-item>

        </el-descriptions>

      </ModuleCard>

      <!-- 邮件推送配置 -->

      <ModuleCard title="邮件推送" hint="未绑定 IM 的用户将通过 SMTP 邮箱接收通知；配置后点击「发送测试」验证">

        <el-form label-width="110px" size="small">

          <!-- SMTP 服务器输入框与下方字段等宽；端口/启用/保存/测试右置同行 -->

          <el-form-item label="SMTP 服务器">

            <div class="smtp-host-row">

              <el-input v-model="mailForm.smtp_host" placeholder="smtp.company.com" style="width: 340px" />

              <el-input-number v-model="mailForm.smtp_port" :min="1" :max="65535" style="width: 130px" controls-position="right" />

              <el-checkbox v-model="mailForm.use_tls">SSL/TLS</el-checkbox>

              <el-divider direction="vertical" />

              <span class="muted">启用邮件</span>

              <el-switch v-model="mailForm.enabled" />

              <el-button type="primary" :loading="mailSaving" @click="saveMail">保存配置</el-button>

              <el-button :loading="mailTesting" @click="testMail">发送测试</el-button>

            </div>

          </el-form-item>

          <el-form-item label="发件账号">

            <el-input v-model="mailForm.username" placeholder="it-helpdesk@company.com" style="width: 340px" />

            <span class="muted" style="margin-left: 10px">登录 SMTP 服务器所用账号，通常为邮箱地址</span>

          </el-form-item>

          <el-form-item label="密码/授权码">

            <el-input v-model="mailForm.password" type="password" show-password :placeholder="mailForm.has_password ? '已配置，留空保留' : '邮箱密码或 SMTP 授权码'" style="width: 340px" />

          </el-form-item>

          <el-form-item label="发件地址">

            <el-input v-model="mailForm.from_addr" placeholder="默认与发件账号相同，可留空" style="width: 340px" />

            <span class="muted" style="margin-left: 10px">收件人看到的发件邮箱（与发件账号不同时才需填写）</span>

          </el-form-item>

        </el-form>

      </ModuleCard>

      <!-- PushPlus 全平台推送配置（自建渠道之外的可选新增渠道，可并存使用） -->

      <ModuleCard title="PushPlus" title-href="https://www.pushplus.plus" hint="一次对接全平台收通知：官网实名认证并获取「一对一推送」的 token 值；接收人邮箱字段填写用户标识，消息额度详见平台官网，请勾选消息推送范围。">

        <el-form label-width="110px" size="small">

          <el-form-item label="Token">

            <div class="smtp-host-row">

              <el-input
v-model="pushplusForm.token" type="password" show-password

                :placeholder="pushplusForm.token_masked ? `已配置：${pushplusForm.token_masked}，留空保留` : 'PushPlus 官网获取'" style="width: 340px" />

              <span class="muted">启用推送</span>

              <el-switch v-model="pushplusForm.enabled" />

              <el-button type="primary" :loading="pushplusSaving" @click="savePushplus">保存配置</el-button>

              <el-button :loading="pushplusTesting" @click="testPushplus">发送测试</el-button>

            </div>

          </el-form-item>

          <el-form-item label="推送范围">

            <el-checkbox-group v-model="pushplusForm.kinds">

              <el-checkbox v-for="k in PUSHPLUS_KINDS" :key="k.key" :value="k.key">{{ k.label }}</el-checkbox>

            </el-checkbox-group>

            <div class="muted" style="width: 100%; font-size: 12px; margin-top: 4px">

              仅勾选的类型会推送（IM/邮件不受影响）；日报、许可预警等运营类消息不推送。默认只推加急与 SLA 超时。

            </div>

          </el-form-item>

          <el-form-item label="推送渠道">

            <div class="channel-groups">

              <div v-for="g in PUSHPLUS_CHANNEL_GROUPS" :key="g.title" class="channel-group">

                <div class="channel-group__title">

                  {{ g.title }}

                  <span v-if="g.note" class="muted" style="font-weight: 400">{{ g.note }}</span>

                </div>

                <el-checkbox-group v-model="pushplusForm.channels" class="channel-group__items">

                  <el-checkbox v-for="c in g.items" :key="c.key" :value="c.key" class="channel-group__item">{{ c.label }}</el-checkbox>

                </el-checkbox-group>

              </div>

            </div>

            <div class="muted" style="width: 100%; font-size: 12px; margin-top: 4px">

              可多选，多渠道经 PushPlus 扇出（按渠道数计请求次数）；企业微信/Webhook/邮箱/QQ 需在 PushPlus
              个人中心「渠道设置」预先创建配置编码并填到下方。

            </div>

          </el-form-item>

          <el-form-item label="渠道编码">

            <el-input v-model="pushplusForm.option" placeholder="cp/webhook/mail/qq 的配置编码；多渠道逗号分隔，不用的留空占位（如 ,config1,）" style="width: 560px" />

          </el-form-item>

          <el-form-item label="内容模板">

            <el-radio-group v-model="pushplusForm.template">

              <el-radio value="html">HTML</el-radio>

              <el-radio value="txt">纯文本</el-radio>

              <el-radio value="markdown">Markdown</el-radio>

              <el-radio value="json">JSON</el-radio>

            </el-radio-group>

          </el-form-item>

        </el-form>

      </ModuleCard>

      <OpenPlatformSettings />

      <!-- 失败通知明细（挂在页签末尾，不影响卡片排版） -->

      <el-dialog v-model="outboxVisible" title="失败通知" :width="isMobile ? '100%' : 880">

        <el-table :data="outboxFailed" v-loading="outboxLoading" size="small" max-height="420" class="outbox-table">

          <el-table-column :width="isMobile ? 150 : 168">

            <template #default="{ row }">{{ formatDateTime(row.created_at) }}</template>

          </el-table-column>

          <el-table-column v-if="!isMobile" prop="channel_label" label="渠道" width="100" />

          <el-table-column v-if="!isMobile" prop="receiver_id" label="接收人" min-width="140" show-overflow-tooltip />

          <el-table-column prop="ticket_no" label="工单" :width="isMobile ? 130 : 150" show-overflow-tooltip />

          <el-table-column prop="title" label="标题" :min-width="isMobile ? 90 : 160" show-overflow-tooltip />

          <el-table-column v-if="!isMobile" prop="attempts" label="次数" width="64" />

          <el-table-column prop="last_error" label="原因" :min-width="isMobile ? 90 : 200" show-overflow-tooltip />

          <el-table-column label="操作" width="80" fixed="right">

            <template #default="{ row }">

                <div class="row-actions">

                <el-button link type="primary" :loading="outboxRetrying === row.id" @click="retryOutbox(row)">重发</el-button>

              </div>

            </template>

          </el-table-column>

        </el-table>

      </el-dialog>

    </el-tab-pane>

    <!-- 部门管理 -->

    <el-tab-pane label="部门管理" name="org" lazy>

      <OrgSettings />

    </el-tab-pane>

  </el-tabs>

  <!-- 用户编辑弹窗 -->

  <el-dialog v-model="userVisible" :title="userForm.id ? '编辑用户' : '新增用户'" width="720px">

    <el-form label-width="96px">

      <el-form-item label="账号" required>

        <el-input v-model="userForm.username" :disabled="!!userForm.id" placeholder="仅字母数字，长度大于 4 字符" />

      </el-form-item>

      <el-form-item label="姓名" required>

        <el-input v-model="userForm.name" maxlength="6" show-word-limit placeholder="最多 6 个汉字" />

      </el-form-item>

      <el-form-item label="角色">

        <el-select v-model="userForm.role" style="width: 100%">

          <el-option label="管理员" value="admin" />

          <el-option label="工程师" value="engineer" />

          <el-option label="普通员工" value="employee" />

        </el-select>

      </el-form-item>

      <el-form-item label="部门">

        <el-select v-model="userForm.department" filterable allow-create default-first-option clearable placeholder="从部门字典选择或输入新增" style="width: 100%">

          <el-option v-for="d in orgDepts" :key="d" :label="d" :value="d" />

        </el-select>

      </el-form-item>

      <el-form-item label="邮箱"><el-input v-model="userForm.email" /></el-form-item>

      <el-form-item label="手机"><el-input v-model="userForm.phone" /></el-form-item>

      <el-form-item v-if="userForm.role === 'employee'" label="部门管理员">

        <el-switch v-model="userForm.dept_admin" />

        <span class="hint">开启后可查看本部门全部工单（仅查看权限）</span>

      </el-form-item>

      <!-- 启用状态：自原行内「停用/启用」按钮移入编辑弹窗（管理员账号后端不可停用，故不展示） -->

      <el-form-item v-if="userForm.role !== 'admin'" label="启用状态">

        <el-switch v-model="userForm.is_active" active-text="正常" inactive-text="停用" style="--el-switch-on-color: #67c23a" />

        <span class="hint">停用后该账号无法登录，历史工单保留</span>

      </el-form-item>

      <el-form-item v-if="userForm.role === 'engineer'" label="岗位">

        <el-radio-group v-model="userForm.ops_type">

          <el-radio-button value="remote">远程运维</el-radio-button>

          <el-radio-button value="field">现场运维</el-radio-button>

          <el-radio-button value="other">其他</el-radio-button>

        </el-radio-group>

        <div class="hint">决定可用的功能模块（远程：软件问题远程处理；现场：设备报修/资产回收等），工单范围由类目权限控制</div>

      </el-form-item>

      <el-form-item v-if="userForm.role === 'engineer'" label="类目权限">

        <el-select

          v-model="userForm.category_scope"

          multiple

          collapse-tags

          clearable

          placeholder="全部类目（不选 = 不限）"

          style="width: 100%"

        >

          <el-option v-for="c in categories" :key="c" :label="c" :value="c" />

        </el-select>

        <div class="hint">限定该工程师可见/可派单的工单类目，留空不限制</div>

      </el-form-item>

      <el-form-item :label="userForm.id ? '重置密码' : '初始密码'">

        <el-input v-model="userForm.password" type="password" show-password :placeholder="userForm.id ? '留空则不修改' : '长度需大于 8 字符，留空则暂不可网页登录'" />

      </el-form-item>

    </el-form>

    <template #footer>

      <el-button @click="userVisible = false">取消</el-button>

      <el-button type="primary" @click="saveUser">保存</el-button>

    </template>

  </el-dialog>

</template>

<script setup lang="ts">

import { computed, onMounted, reactive, ref } from 'vue'

import { ElMessage, ElMessageBox } from 'element-plus'

import { del, get, patch, post, put } from '@/api/http'

import DispatchSettings from '@/components/DispatchSettings.vue'

import TemplateSettings from '@/components/TemplateSettings.vue'

import OpenPlatformSettings from '@/components/OpenPlatformSettings.vue'

import BackupSettings from '@/components/BackupSettings.vue'

import ModuleCard from '@/components/ModuleCard.vue'

import OrgSettings from '@/components/OrgSettings.vue'
import { isMobile } from '@/utils/device'
import { formatDateTime, PRIORITY_CODES, PRIORITY_LABELS } from '@/utils/format'

//  部门字典联动：用户编辑部门改为下拉（选项来自「部门与岗位」字典），新部门保存后自动沉淀

const orgDepts = ref<string[]>([])

const userFilter = reactive({ role: '', department: '' })

async function loadOrgDepts() {

  try {

    orgDepts.value = (await get('/api/org-tags')).depts || []

  } catch { /* ignore */ }

}

async function syncOrgDept(department: string) {

  const d = (department || '').trim()

  if (!d || orgDepts.value.includes(d)) return

  try {

    await post('/api/org-tags', { type: 'dept', name: d })

    orgDepts.value.push(d)

  } catch { /* ignore */ }

}

const tab = ref('users')

// ---- 用户 ----

const users = ref<any[]>([])

const userLoading = ref(false)

const userPage = ref(1)

const pagedUsers = computed(() => users.value.slice((userPage.value - 1) * 20, userPage.value * 20))

const userQ = ref('')

const userVisible = ref(false)

const userForm = reactive<any>({})

const categories = ref<string[]>([])

onMounted(() => {

  loadOrgDepts()

  loadUsers()

  loadSla()

  loadSystem()

  get('/api/admin/info').then((info) => (categories.value = info.categories || [])).catch(() => {})

  loadMail()

  loadPushplus()

  loadLogs()

})

// 操作日志（登录记录 + 操作审计合并为一张明细，最新在前）

const LOG_TYPES: Record<string, string> = {

  login_success: '登录成功', login_fail: '登录失败',

  edit: '编辑工单', assign: '指派/改派', sla_suspend: 'SLA 挂起',

  sla_resume: 'SLA 恢复', merge: '合并', dispatch: '自动派单',

}

const opLogs = ref<any[]>([])

const logTotal = ref(0)

const logPage = ref(1)

const logLoading = ref(false)

const logQuery = reactive<any>({ username: '', name: '', ip: '', range: null, type: '' })

// 统计条：选定类型后该类型的数量就是筛选后的 total（后端已按类型过滤，随日期范围与账号/姓名/IP 筛选变化）；

// reason_stats 为登录记录的原因聚合，选中「登录失败」时用来展开失败原因细分

const logReasonStats = ref<{ reason: string; success: boolean; count: number }[]>([])

function reasonGroup(reason: string, success: boolean): string {

  if (success) return '登录成功'

  if (reason.includes('安全密钥')) return '门禁未通过'

  if (reason.includes('冻结')) return '账户冻结'

  if (reason.includes('锁定')) return '临时锁定'

  if (reason.includes('密码')) return '密码错误'

  if (reason.includes('AD') || reason.includes('域')) return 'AD 认证失败'

  return reason || '其他'

}

// 统计条：[名称, 数量, 是否警示色]。未选类型（全部类型）时不显示；选定类型时只显示该类型的数量

// （随日期范围、账号/姓名/IP 筛选变化），选「登录失败」时附带失败原因细分（按数量降序）

const logStatGroups = computed<[string, number, boolean][]>(() => {

  const t = logQuery.type

  if (!t) return []

  const count = logTotal.value

  const out: [string, number, boolean][] = [[LOG_TYPES[t] || t, count, t === 'login_fail']]

  if (t === 'login_fail') {

    const map = new Map<string, number>()

    for (const it of logReasonStats.value) {

      if (it.success) continue

      const g = reasonGroup(it.reason, false)

      map.set(g, (map.get(g) || 0) + it.count)

    }

    out.push(...[...map.entries()].sort((a, b) => b[1] - a[1]).map(([g, n]) => [g, n, true]))

  }

  return out

})

// 类型标签配色：登录成功/失败沿用绿/红，自动派单属系统行为用灰，其余审计类型默认主色

function logTagType(type: string) {

  if (type === 'login_success') return 'success'

  if (type === 'login_fail') return 'danger'

  if (type === 'dispatch') return 'info'

  return ''

}

// 列点击筛选：账号/姓名/IP 三列单元格点击 → 精确过滤（再次点击同一值取消）

function filterLog(field: 'username' | 'name' | 'ip', value: string) {

  if (!value) return

  if (logQuery[field] === value) logQuery[field] = ''

  else logQuery[field] = value

  logPage.value = 1

  loadLogs(false)

}

function clearLogFilter(field: 'username' | 'name' | 'ip') {

  logQuery[field] = ''

  logPage.value = 1

  loadLogs(false)

}

function loadLogs(reset = true) {

  if (reset) logPage.value = 1

  logLoading.value = true

  const p = new URLSearchParams()

  p.set('page', String(logPage.value))

  p.set('page_size', '20')

  // 列点击筛选走 username/name/ip 精确匹配字段（仅单一筛选，无需输入框检索）

  if (logQuery.username) p.set('username', logQuery.username.trim())

  if (logQuery.name) p.set('name', logQuery.name.trim())

  if (logQuery.ip) p.set('ip', logQuery.ip.trim())

  if (logQuery.range?.length) {

    p.set('start', logQuery.range[0])

    p.set('end', logQuery.range[1])

  }

  if (logQuery.type) p.set('log_type', logQuery.type)

  get(`/api/admin/audit/operation-logs?${p}`).then((res) => {

    opLogs.value = res.items

    logTotal.value = res.total

    logReasonStats.value = res.reason_stats || []

  }).catch((e: any) => ElMessage.error(e.message)).finally(() => (logLoading.value = false))

}

// 后台访问安全密钥（每账号一枚）

const gateVisible = ref(false)

const gateUser = ref<any>(null)

const gateInfo = ref<any>({ enabled: false, key: '', gate_url: '' })

const gateGenerating = ref(false)

function openGate(row: any) {

  gateUser.value = row

  gateInfo.value = { enabled: false, key: '', gate_url: '' }

  gateVisible.value = true

  get(`/api/users/${row.id}/gate-key`).then((res) => (gateInfo.value = res)).catch((e: any) => ElMessage.error(e.message))

}

async function resetGate() {

  if (!gateUser.value) return

  const verb = gateInfo.value.enabled ? '重置' : '生成'

  try {

    await ElMessageBox.confirm(

      `${verb}后${gateInfo.value.enabled ? '旧密钥与该账号已准入设备立即失效，' : ''}请将新准入链接分发给「${gateUser.value.name || gateUser.value.username}」。确定${verb}？`,

      `${verb}安全密钥`, { type: 'warning', confirmButtonText: `确定${verb}` },

    )

  } catch { return }

  gateGenerating.value = true

  try {

    const res = await post(`/api/users/${gateUser.value.id}/gate-key/reset`, {})

    gateInfo.value = res

    ElMessage.success(`密钥已${verb}，请复制准入链接分发给该账号使用者`)

  } catch (e: any) {

    ElMessage.error(e.message)

  } finally {

    gateGenerating.value = false

  }

}

async function copyGate(text: string) {

  try {

    await navigator.clipboard.writeText(text)

    ElMessage.success('已复制')

  } catch {

    ElMessage.warning('复制失败，请手动选择复制')

  }

}

// ---- 邮件推送配置 ----

const mailForm = reactive<any>({ enabled: false, smtp_host: '', smtp_port: 465, username: '', password: '', use_tls: true, from_addr: '', has_password: false })

const mailSaving = ref(false)

const mailTesting = ref(false)

async function loadMail() {

  try {

    const res = await get('/api/admin/mail-config')

    Object.assign(mailForm, { ...res, password: '' })

  } catch { /* ignore */ }

}

async function saveMail() {

  if (!mailForm.smtp_host.trim()) return ElMessage.warning('请填写 SMTP 服务器地址')

  mailSaving.value = true

  try {

    await put('/api/admin/mail-config', {

      enabled: mailForm.enabled,

      smtp_host: mailForm.smtp_host,

      smtp_port: mailForm.smtp_port,

      username: mailForm.username,

      password: mailForm.password || '',

      use_tls: mailForm.use_tls,

      from_addr: mailForm.from_addr,

    })

    ElMessage.success('邮件推送配置已保存（密码留空则保留原值）')

    mailForm.password = ''

    await loadMail()

  } catch (e: any) {

    ElMessage.error(e.message)

  } finally {

    mailSaving.value = false

  }

}

async function testMail() {

  mailTesting.value = true

  try {

    // 先保存再测试（确保最新配置被使用）

    await put('/api/admin/mail-config', {

      enabled: true, smtp_host: mailForm.smtp_host, smtp_port: mailForm.smtp_port,

      username: mailForm.username, password: mailForm.password || '', use_tls: mailForm.use_tls, from_addr: mailForm.from_addr,

    })

    await post('/api/admin/mail-config/test')

    ElMessage.success('测试邮件已发送，请查收')

  } catch (e: any) {

    ElMessage.error(e.message || '发送失败')

  } finally {

    mailTesting.value = false

  }

}

// ---- PushPlus 微信推送配置 ----

const PUSHPLUS_KINDS = [

  { key: 'urgent', label: '加急提醒' },

  { key: 'sla', label: 'SLA 预警/超时（含资产到期·许可预警·账户冻结）' },

  { key: 'status_change', label: '状态变更' },

  { key: 'urge', label: '催办提醒' },

] as const

// 官方渠道枚举（2026-11 文档口径）；webhook 一项覆盖钉钉/飞书/bark/Gotify 等；按 免费/付费 分组展示

const PUSHPLUS_CHANNEL_GROUPS: { title: string; note?: string; items: { key: string; label: string }[] }[] = [

  {

    title: '免费渠道',

    items: [

      { key: 'wechat', label: '微信公众号' },

      { key: 'app', label: '手机App' },

      { key: 'extension', label: '浏览器插件/桌面端' },

      { key: 'webhook', label: 'Webhook（钉钉/飞书/bark 等）' },

      { key: 'cp', label: '企业微信应用' },

      { key: 'qq', label: 'QQ 机器人' },

      { key: 'mail', label: '邮箱' },

      { key: 'clawbot', label: '微信 ClawBot' },

      { key: 'cmcc', label: '移动 ClawBot' },

    ],

  },

  {

    title: '付费渠道',

    note: '按条计费，谨慎勾选',

    items: [

      { key: 'sms', label: '短信' },

      { key: 'voice', label: '语音' },

    ],

  },

] as const

const pushplusForm = reactive<any>({ enabled: false, token: '', has_token: false, template: 'html', kinds: ['urgent', 'sla'], channels: ['wechat'], option: '' })

const pushplusSaving = ref(false)

const pushplusTesting = ref(false)

async function loadPushplus() {

  try {

    const res = await get('/api/admin/pushplus-config')

    Object.assign(pushplusForm, { ...res, token: '', kinds: res.kinds?.length ? res.kinds : [], channels: res.channels?.length ? res.channels : ['wechat'], option: res.option || '' })

  } catch { /* ignore */ }

}

function pushplusPayload() {

  return {

    enabled: pushplusForm.enabled, token: pushplusForm.token || '',

    template: pushplusForm.template, kinds: pushplusForm.kinds,

    channels: pushplusForm.channels, option: pushplusForm.option || '',

  }

}

async function savePushplus() {

  if (pushplusForm.enabled && !pushplusForm.token && !pushplusForm.has_token) return ElMessage.warning('请填写 PushPlus Token')

  pushplusSaving.value = true

  try {

    await put('/api/admin/pushplus-config', pushplusPayload())

    ElMessage.success('PushPlus 配置已保存（token 留空则保留原值）')

    pushplusForm.token = ''

    await loadPushplus()

    await loadSystem()  // 刷新顶部渠道卡片（启用后立即显示「已连接」与推送渠道）

  } catch (e: any) {

    ElMessage.error(e.message)

  } finally {

    pushplusSaving.value = false

  }

}

async function testPushplus() {

  pushplusTesting.value = true

  try {

    // 先保存再测试（确保最新配置被使用；测试消息强制启用，避免未开开关时误报）

    await put('/api/admin/pushplus-config', { ...pushplusPayload(), enabled: true })

    await post('/api/admin/pushplus-config/test')

    ElMessage.success('测试消息已发送，请在微信里查收')

  } catch (e: any) {

    ElMessage.error(e.message || '发送失败')

  } finally {

    pushplusTesting.value = false

  }

}

async function loadUsers() {

  userLoading.value = true

  try {

    const parts: string[] = []

    if (userQ.value) parts.push(`q=${encodeURIComponent(userQ.value)}`)

    if (userFilter.role) parts.push(`role=${userFilter.role}`)

    const qs = parts.length ? `?${parts.join('&')}` : ''

    const all = (await get(`/api/users${qs}`)).items

    // 部门为前端过滤（后端无对应参数）

    users.value = all.filter((u: any) => {

      if (userFilter.department && (u.department || '') !== userFilter.department) return false

      return true

    })

  } catch (e: any) {

    ElMessage.error(e.message)

  } finally {

    userLoading.value = false

  }

}

function openUser(row: any) {

  Object.assign(userForm, row

    ? { id: row.id, username: row.username, name: row.name, role: row.role, department: row.department, email: row.email, phone: row.phone, password: '', category_scope: row.category_scope || [], ops_type: row.ops_type || 'other', dept_admin: !!row.dept_admin, is_active: row.is_active !== false }

    : { id: null, username: '', name: '', role: 'employee', department: '', email: '', phone: '', password: '', category_scope: [], ops_type: 'remote', dept_admin: false, is_active: true })

  userVisible.value = true

}

async function saveUser() {

  if (!userForm.username.trim() || !userForm.name.trim()) return ElMessage.warning('请填写账号和姓名')

  try {

    if (userForm.id) {

      // 类目权限仅工程师生效，其他角色不带该字段

      const payload: any = { ...userForm }

      if (userForm.role !== 'engineer') {

        delete payload.category_scope

        delete payload.ops_type

      }

      if (userForm.role !== 'employee') delete payload.dept_admin

      await patch(`/api/users/${userForm.id}`, payload)

    } else {

      await post('/api/users', userForm)

    }

    await syncOrgDept(userForm.department)

    ElMessage.success('已保存')

    userVisible.value = false

    await loadUsers()

  } catch (e: any) {

    ElMessage.error(e.message)

  }

}

async function toggleLeave(row: any) {

  const toLeave = row.status !== 'leave'

  try {

    await ElMessageBox.confirm(

      toLeave

        ? `将「${row.name}」标记为请假？请假期间不再参与自动分派，也无法被手动指派。`

        : `将「${row.name}」恢复为在岗？`,

      '在岗状态', { type: 'warning' },

    )

    await patch(`/api/users/${row.id}`, { status: toLeave ? 'leave' : 'on_duty' })

    ElMessage.success(toLeave ? '已标记请假' : '已恢复在岗')

    await loadUsers()

  } catch (e: any) {

    if (e !== 'cancel' && e?.message) ElMessage.error(e.message)

  }

}

/** 删除账户（软删除）：账号置停用，保留工单历史关联；管理员账号后端拒绝 */

async function removeUser(row: any) {

  try {

    await ElMessageBox.confirm(

      `删除账户「${row.username}（${row.name || ''}）」？账号将停用，其名下工单与历史记录保留。`,

      '删除账户',

      { confirmButtonText: '确认删除', cancelButtonText: '取消', type: 'warning' },

    )

  } catch {

    return

  }

  try {

    await del(`/api/users/${row.id}`)

    ElMessage.success('账户已删除（软删除，历史保留）')

    await loadUsers()

  } catch (e: any) {

    ElMessage.error(e.message)

  }

}

// ---- SLA 模板（复杂度矩阵） ----

const slaTemplates = ref<any[]>([])

const slaSaving = ref(false)

// 复杂度档位字典（后端 /api/admin/info 提供，失败时用内置兜底）
const complexityBands = ref<{ value: string; label: string }[]>([
  { value: 'simple', label: '简单' },
  { value: 'normal', label: '常规' },
  { value: 'complex', label: '复杂' },
  { value: 'hard', label: '疑难' },
])

async function loadSla() {

  try {

    const info = await get('/api/admin/info')

    if (info.complexity_bands?.length) complexityBands.value = info.complexity_bands

    slaTemplates.value = (await get('/api/admin/sla-templates')).items

  } catch (e: any) {

    ElMessage.error(e.message)

  }

}

function addSlaTemplate() {

  slaTemplates.value.push({
    id: null, name: '', complexity_band: '', priority: '', response_minutes: 30, resolve_minutes: 240,
    calendar_mode: 'business', milestone_minutes: 0, escalate_to: 'admin',
    match_categories: [], enabled: true,
  })

}

async function saveSla() {

  const bad = slaTemplates.value.find((t) => !String(t.name || '').trim())
  if (bad) return ElMessage.warning('请填写模板名称')

  slaSaving.value = true

  try {

    await put('/api/admin/sla-templates', slaTemplates.value.map((t) => ({
      id: t.id || null,
      name: t.name,
      complexity_band: t.complexity_band || '',
      priority: t.priority || '',
      response_minutes: t.response_minutes,
      resolve_minutes: t.resolve_minutes,
      calendar_mode: t.calendar_mode || 'business',
      milestone_minutes: t.milestone_minutes || 0,
      escalate_to: t.escalate_to || 'admin',
      match_categories: t.match_categories || [],
      enabled: t.enabled,
    })))

    ElMessage.success('SLA 模板已保存')

    await loadSla()

  } catch (e: any) {

    ElMessage.error(e.message)

  } finally {

    slaSaving.value = false

  }

}

// ---- 失败通知 ----

const outboxVisible = ref(false)

const outboxFailed = ref<any[]>([])

const outboxLoading = ref(false)

const outboxRetrying = ref<number | null>(null)

const OUTBOX_CHANNEL: Record<string, string> = {

  dingtalk: '钉钉', feishu: '飞书', wecom: '企业微信', mail: '邮件', pushplus: 'PushPlus',

}

async function openFailedOutbox() {

  outboxVisible.value = true

  outboxLoading.value = true

  try {

    const res = await get('/api/admin/outbox?status=failed')

    outboxFailed.value = (res.items || []).map((row: any) => ({

      ...row,

      channel_label: OUTBOX_CHANNEL[row.channel] || row.channel,

    }))

  } catch (e: any) {

    ElMessage.error(e.message || '加载失败通知失败')

  } finally {

    outboxLoading.value = false

  }

}

async function retryOutbox(row: any) {

  outboxRetrying.value = row.id

  try {

    const res = await post(`/api/admin/outbox/${row.id}/retry`, {})

    if (res.status === 'failed') ElMessage.error(res.last_error || '重发仍失败')

    else ElMessage.success(res.status === 'sent' ? '已重新送达' : '已放回队列，稍后自动投递')

    await openFailedOutbox()

    await loadSystem()

  } catch (e: any) {

    ElMessage.error(e.message || '重发失败')

  } finally {

    outboxRetrying.value = null

  }

}

// ---- 系统 ----

const systemInfo = ref<any>({})

async function loadSystem() {

  try {

    systemInfo.value = await get('/api/admin/info')

  } catch { /* ignore */ }

}

</script>

<style scoped>

.hint { font-size: 12px; color: #909399; margin-top: 2px; }

.settings { background: #fff; padding: 14px 18px; border-radius: 4px; }

.toolbar { display: flex; gap: 10px; margin-bottom: 12px; }

/* 用户管理操作列：固定四个按钮位（编辑/密钥/请假/删除），不适用的置灰而非隐藏——
   每行按钮数一致、列内无空白；间距由 flex gap 控制（须清除 EP 按钮自带的 12px 左边距）。
   注意：必须放在顶层，不能放进文件末尾的移动端 @media 块，否则桌面端不生效 */

/* 操作日志归类统计条 */

/* 操作日志筛选行：放不下时统计条整条换行；统计条始终靠右（同排时靠右，换行后也在行尾） */

.log-toolbar { flex-wrap: wrap; }

.log-stat-bar {
  margin-left: auto;
  display: flex; gap: 14px; flex-wrap: wrap; align-items: center;

  background: #f5f6f8; border-radius: 6px; padding: 6px 12px;

  font-size: 12px; color: #5a6478;

}

.log-stat-item b { font-weight: 600; color: #303133; margin-left: 2px; }

.log-stat-item b.stat-bad { color: #e6a23c; }

/* 列点击筛选（账号/姓名/IP）：可点反馈 + 激活态高亮，与工单列表分类筛选体验一致 */

.col-log-filter .cell { cursor: pointer; }

.col-log-filter .log-link { display: block; width: 100%; padding: 0 8px; cursor: pointer; color: #303133; transition: color 0.15s; }

.col-log-filter .log-link:hover { color: #2f6fed; }

.col-log-filter .log-link.active { color: #2f6fed; font-weight: 600; }

.channel-card { margin-bottom: 8px; }

.channel-head { display: flex; justify-content: space-between; align-items: center; margin-bottom: 6px; }

/* 后台访问安全密钥 */

/* 安全密钥弹窗（重设计） */

.gd-header { display: flex; align-items: center; gap: 8px; }

.gd-user {

  display: flex; align-items: center; gap: 8px;

  background: #f0f7ff; border: 1px solid #d6e8ff; border-radius: 8px;

  padding: 9px 14px; margin-bottom: 16px; color: #303133; font-size: 13px;

}

.gd-user-name { font-weight: 600; }

.gd-user-account { color: #8a93a6; }

.gd-section-title { font-size: 13px; font-weight: 600; color: #303133; margin: 4px 0 8px; }

.gd-section-hint { font-size: 12px; color: #909399; font-weight: 400; margin-left: 10px; }

.gd-keybox {

  display: flex; align-items: center; justify-content: space-between; gap: 10px;

  border-radius: 8px; padding: 11px 14px; margin-bottom: 14px;

}

.gd-keybox code {

  font-family: Menlo, Consolas, monospace; font-size: 13px;

  white-space: nowrap; overflow-x: auto; line-height: 1.6; flex: 1;

}

.gd-keybox .gd-copy { flex-shrink: 0; }

.gd-keybox.dark { background: #1d2535; border: 1px solid #2a3550; }

.gd-keybox.dark code { color: #7fd7a4; }

.gd-keybox.dark .gd-copy { color: #aeb6c5; }

.gd-keybox.light { background: #f0f7ff; border: 1px solid #d6e8ff; }

.gd-keybox.light code { color: #2f6fed; }

.gd-steps { display: flex; flex-direction: column; gap: 8px; margin-bottom: 14px; }

.gd-step { display: flex; align-items: flex-start; gap: 8px; font-size: 12px; color: #5a6478; line-height: 1.7; }

.gd-step-no {

  flex-shrink: 0; width: 18px; height: 18px; border-radius: 50%;

  background: #2f6fed; color: #fff; font-size: 11px;

  display: flex; align-items: center; justify-content: center; margin-top: 2px;

}

.gd-inline { font-family: Menlo, Consolas, monospace; background: #f4f4f5; padding: 1px 6px; border-radius: 4px; color: #303133; }

.gd-warn { margin-bottom: 4px; }

/* 邮件推送表单 */

.smtp-host-row { display: flex; align-items: center; gap: 10px; width: 100%; }

/* 推送渠道：免费/付费两列列表，每列渠道逐行竖排；移动端堆叠 */

.channel-groups { display: flex; gap: 24px; align-items: flex-start; }

.channel-group { display: flex; flex-direction: column; gap: 4px; min-width: 0; }

.channel-group__title { font-weight: 600; font-size: 13px; margin-bottom: 2px; }

.channel-group__items { display: flex; flex-direction: column; gap: 6px; }

.channel-group__item { width: 100%; }

/* 移动端：工具行折行、设置模块表格去最小宽、弹窗收至屏宽 */
@media (max-width: 768px) {

  .settings { padding: 10px; }

  .channel-groups { flex-direction: column; gap: 14px; }

  .toolbar { flex-wrap: wrap; }

  .toolbar > * { flex-shrink: 1; }

  .toolbar :deep(.el-input),
  .toolbar :deep(.el-select) { width: auto !important; flex: 1 1 140px; }

  /* 设置模块表格不强制全局 720px 最小宽，跟随容器收缩 */
  .settings-table :deep(.el-scrollbar__wrap) { overflow-x: hidden !important; }

  :deep(.el-dialog) { max-width: calc(100vw - 24px) !important; }

}
</style>
