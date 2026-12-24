<template>

  <div>

    <!-- 总览 -->

    <el-row :gutter="14">

      <el-col :xs="24" :sm="12" :md="6">

        <el-card shadow="never" class="stat-card">

          <div class="stat-value" :style="{ color: rateColor }">{{ summary.overall_rate != null ? summary.overall_rate + '%' : '—' }}</div>

          <div class="stat-label">整体合规率（按各终端最新检查结果）</div>

        </el-card>

      </el-col>

      <el-col :xs="24" :sm="12" :md="6">

        <el-card shadow="never" class="stat-card">

          <div class="stat-value" style="color: #f56c6c">{{ summary.noncompliant?.length ?? 0 }}</div>

          <div class="stat-label">不合规项（按严重度排序）</div>

        </el-card>

      </el-col>

      <el-col :xs="24" :sm="12" :md="6">

        <el-card shadow="never" class="stat-card">

          <div class="stat-value">{{ summary.terminals_total ?? '—' }}</div>

          <div class="stat-label">已登记终端（来自资产管理）</div>

        </el-card>

      </el-col>

      <el-col :xs="24" :sm="12" :md="6">

        <el-card shadow="never" class="stat-card">

          <el-button type="primary" plain style="width: 100%" @click="scanVisible = true">

            <el-icon><Plus /></el-icon>&nbsp;发起巡检批次

          </el-button>

          <div class="stat-label" style="margin-top: 8px">批次用于组织一轮巡检的记录归档</div>

        </el-card>

      </el-col>

    </el-row>

    <!-- 不合规清单移至上方整行（详情单行完整显示），巡检项合规率移下方并统一 peak-line 图表风格 -->

    <el-row :gutter="14">

      <el-col :span="24">

        <el-card shadow="never" class="block">

          <template #header><b>不合规清单</b></template>

          <el-table :data="pagedNC" size="small" stripe max-height="420" class="nc-table">

            <el-table-column prop="asset_tag" label="终端" min-width="110" />

            <!-- 名称字段已从设备管理移除，此处展示「品牌 型号」 -->
            <el-table-column v-if="!isMobile" prop="asset_name" label="品牌型号" min-width="130" show-overflow-tooltip class-name="col-sm-hide" />

            <el-table-column prop="item_name" label="巡检项" :min-width="isMobile ? 130 : 170" show-overflow-tooltip />

            <el-table-column label="严重度" :min-width="isMobile ? 60 : 75">

              <template #default="{ row }">

                <el-tag size="small" :type="({ 高: 'danger', 中: 'warning', 低: 'info' } as any)[row.severity]">{{ row.severity }}</el-tag>

              </template>

            </el-table-column>

            <el-table-column v-if="!isMobile" prop="detail" label="详情" min-width="360" show-overflow-tooltip class-name="col-sm-hide" />

            <el-table-column label="操作" :width="isMobile ? 90 : 95" fixed="right">

              <template #default="{ row }">

              <div class="row-actions">

                <el-button size="small" type="danger" plain @click="remediate(row)">整改建单</el-button>

              </div>

            </template>

            </el-table-column>

          </el-table>

          <el-pagination

            v-model:current-page="ncPage"

            :page-size="20"

            :total="(summary.noncompliant || []).length"

            layout="total, prev, pager, next"


          />

          <el-empty v-if="!(summary.noncompliant || []).length" description="全部合规 🎉" :image-size="70" />

        </el-card>

      </el-col>

    </el-row>

    <!-- 巡检项配置（管理员；README 宣称「巡检项可配」，此前无前端入口） -->

    <el-card v-if="auth.isAdmin" shadow="never" class="block">

      <template #header>

        <div style="display: flex; align-items: center; gap: 10px">

          <b>巡检项配置</b>

          <div style="flex: 1" />

          <el-button size="small" type="primary" plain @click="openItem(null)"><el-icon><Plus /></el-icon>&nbsp;新增巡检项</el-button>

        </div>

      </template>

      <el-table :data="items" size="small" stripe class="item-table">

        <el-table-column prop="key" label="Key" :min-width="isMobile ? 90 : 110" show-overflow-tooltip />

        <el-table-column prop="name" label="名称" :min-width="isMobile ? 110 : 150" show-overflow-tooltip />

        <el-table-column v-if="!isMobile" prop="category" label="分类" min-width="100" />

        <el-table-column v-if="!isMobile" label="方式" width="110">

          <template #default="{ row }">{{ row.method === 'agent' ? '代理脚本' : '人工' }}</template>

        </el-table-column>

        <el-table-column label="严重度" width="80">

          <template #default="{ row }">

            <el-tag size="small" :type="({ 高: 'danger', 中: 'warning', 低: 'info' } as any)[row.severity]">{{ row.severity }}</el-tag>

          </template>

        </el-table-column>

        <el-table-column v-if="!isMobile" label="启用" width="80">

          <template #default="{ row }">

            <el-tag :type="row.enabled ? 'success' : 'info'" size="small">{{ row.enabled ? '启用' : '停用' }}</el-tag>

          </template>

        </el-table-column>

        <el-table-column :width="isMobile ? 90 : 150" fixed="right">

          <template #default="{ row }">

            <div class="row-actions">

              <el-button size="small" @click="openItem(row)">编辑</el-button>

              <el-button size="small" type="danger" plain @click="removeItem(row)">删除</el-button>

            </div>

          </template>

        </el-table-column>

      </el-table>

    </el-card>

    <!-- 各巡检项合规率（peak-line 风格与会议管理图表统一） -->

    <el-card shadow="never" class="block">

      <template #header>

        <div style="display: flex; align-items: center; gap: 10px; flex-wrap: wrap">

          <b>巡检项合规率</b>

          <div style="flex: 1" />

          <el-button size="small" type="primary" plain @click="openManual()"><el-icon><Plus /></el-icon>&nbsp;手工登记</el-button>

        </div>

      </template>

      <div class="compliance-panel">

        <div v-for="p in summary.per_item || []" :key="p.item_id" class="c-line">

          <span class="c-name">

            <!-- 状态（严重度+方式）前置 -->

            <el-tag size="small" :type="({ 高: 'danger', 中: 'warning', 低: 'info' } as any)[p.severity]" effect="plain">{{ p.severity }}</el-tag>

            <span class="muted">{{ p.method === 'agent' ? '代理' : '人工' }}</span>

            <b :title="p.name">{{ p.name }}</b>

          </span>

          <el-progress

            v-if="p.total"

            :percentage="p.rate ?? 0"

            :stroke-width="8"

            :show-text="false"

            :color="p.rate != null && p.rate >= 90 ? '#67c23a' : p.rate != null && p.rate >= 70 ? '#e6a23c' : '#f56c6c'"

            style="flex: 1"

          />

          <span class="c-num">{{ p.compliant }}/{{ p.total }}</span>

        </div>

        <div v-for="p in (summary.per_item || []).filter(x => !x.total)" :key="'e' + p.item_id" class="muted" style="font-size: 12px">

          「{{ p.name }}」暂无检查记录（等待代理上报或人工登记）

        </div>

        <el-empty v-if="!(summary.per_item || []).length" description="暂无巡检数据，配置 API Key 后用代理脚本上报，或手工登记" :image-size="70" />

      </div>

    </el-card>

    <!-- 巡检项编辑弹窗（管理员） -->

    <el-dialog v-model="itemVisible" :title="itemForm.id ? '编辑巡检项' : '新增巡检项'" width="560px">

      <el-form label-width="80px">

        <el-form-item label="Key" required>

          <el-input v-model="itemForm.key" placeholder="如 virus_db（历史记录按此关联）" :disabled="!!itemForm.id" />

        </el-form-item>

        <el-form-item label="名称" required>

          <el-input v-model="itemForm.name" placeholder="如 病毒库更新" />

        </el-form-item>

        <el-form-item label="分类">

          <el-input v-model="itemForm.category" placeholder="安全基线" />

        </el-form-item>

        <el-form-item label="方式">

          <el-select v-model="itemForm.method" style="width: 100%">

            <el-option v-for="m in METHODS" :key="m.value" :label="m.label" :value="m.value" />

          </el-select>

        </el-form-item>

        <el-form-item label="严重度">

          <el-select v-model="itemForm.severity" style="width: 100%">

            <el-option v-for="s in SEVERITIES" :key="s" :label="s" :value="s" />

          </el-select>

        </el-form-item>

        <el-form-item label="启用">

          <el-switch v-model="itemForm.enabled" />

        </el-form-item>

      </el-form>

      <template #footer>

        <el-button @click="itemVisible = false">取消</el-button>

        <el-button type="primary" @click="saveItem">保存</el-button>

      </template>

    </el-dialog>

    <!-- 代理脚本说明（详细部署步骤移 README，界面留一句指引；字体与全站说明文字统一 12px） -->

    <el-card shadow="never" class="block">

      <template #header><b>终端代理脚本（Windows PowerShell）</b></template>

      <el-alert
type="warning" :closable="false" show-icon class="agent-tip"

        title="部署步骤见 docs/CONFIG.md「台账与合规巡检」章节；脚本自动检查病毒库/补丁/磁盘加密，人工项在上方「手工登记」。" />

    </el-card>

    <!-- 巡检批次历史（此前只有创建入口，看不到历史记录） -->

    <el-card shadow="never" class="block">

      <template #header><b>巡检批次历史</b></template>

      <el-table :data="scans" size="small" stripe empty-text="暂无巡检批次">

        <el-table-column prop="name" label="批次名" min-width="160" show-overflow-tooltip />

        <el-table-column v-if="!isMobile" prop="scope_note" label="范围说明" min-width="180" show-overflow-tooltip />

        <el-table-column label="创建时间" :min-width="isMobile ? 130 : 160">

          <template #default="{ row }">{{ formatDateTime(row.created_at) }}</template>

        </el-table-column>

      </el-table>

    </el-card>

    <!-- 手工登记弹窗：人工项（method=manual）的检查记录入口 -->

    <el-dialog v-model="manualVisible" title="手工登记巡检结果" width="560px">

      <el-form label-width="80px">

        <el-form-item label="终端" required>

          <el-select v-model="manualForm.asset_id" filterable placeholder="按编号 / 品牌 / 型号检索" style="width: 100%">

            <!-- label 由后端统一拼为「资产编号 + 品牌 + 型号」（名称字段已从设备管理移除） -->
            <el-option v-for="a in assetOptions" :key="a.id" :label="a.label || a.asset_tag" :value="a.id" />

          </el-select>

        </el-form-item>

        <el-form-item label="巡检项" required>

          <el-select v-model="manualForm.item_id" filterable placeholder="选择巡检项" style="width: 100%">

            <el-option v-for="i in items.filter(x => x.enabled !== false)" :key="i.id" :label="`${i.name}（${i.method === 'agent' ? '代理' : '人工'}）`" :value="i.id" />

          </el-select>

        </el-form-item>

        <el-form-item label="结果" required>

          <el-radio-group v-model="manualForm.result">

            <el-radio-button value="合规">合规</el-radio-button>

            <el-radio-button value="不合规">不合规</el-radio-button>

            <el-radio-button value="未检">未检</el-radio-button>

          </el-radio-group>

        </el-form-item>

        <el-form-item label="备注">

          <el-input v-model="manualForm.detail" type="textarea" :rows="2" placeholder="如：现场检查补录" />

        </el-form-item>

        <el-form-item label="所属批次">

          <el-select v-model="manualForm.scan_id" clearable placeholder="可选，归档到已有批次" style="width: 100%">

            <el-option v-for="s in scans" :key="s.id" :label="s.name" :value="s.id" />

          </el-select>

        </el-form-item>

      </el-form>

      <template #footer>

        <el-button @click="manualVisible = false">取消</el-button>

        <el-button type="primary" :loading="manualSaving" @click="saveManual">提交</el-button>

      </template>

    </el-dialog>

    <!-- 巡检批次弹窗 -->

    <el-dialog v-model="scanVisible" title="发起巡检批次" width="480px">

      <el-form label-width="80px">

        <el-form-item label="批次名" required>

          <el-input v-model="scanForm.name" placeholder="如：2026Q4 安全巡检" />

        </el-form-item>

        <el-form-item label="范围说明">

          <el-input v-model="scanForm.scope_note" placeholder="如：全部 Windows 终端" />

        </el-form-item>

      </el-form>

      <template #footer>

        <el-button @click="scanVisible = false">取消</el-button>

        <el-button type="primary" @click="createScan">创建</el-button>

      </template>

    </el-dialog>

  </div>

</template>

<script setup lang="ts">

import { computed, onMounted, reactive, ref } from 'vue'

import { ElMessage, ElMessageBox } from 'element-plus'

import { del, get, patch, post } from '@/api/http'

import { useAuthStore } from '@/stores/auth'
import { isMobile } from '@/utils/device'
import { formatDateTime } from '@/utils/format'

const auth = useAuthStore()

const ncPage = ref(1)

const pagedNC = computed(() => (summary.value.noncompliant || []).slice((ncPage.value - 1) * 20, ncPage.value * 20))

const summary = ref<any>({})

const scanVisible = ref(false)

const scanForm = reactive({ name: '', scope_note: '' })

const rateColor = computed(() => {

  const r = summary.value.overall_rate

  if (r == null) return '#1d2535'

  return r >= 90 ? '#67c23a' : r >= 70 ? '#e6a23c' : '#f56c6c'

})

onMounted(() => {
  load()
  loadItems()
  loadScans()
  loadAssetOptions()
})

async function load() {

  try {

    summary.value = await get('/api/compliance/summary')

  } catch (e: any) {

    ElMessage.error(e.message)

  }

}

async function createScan() {

  if (!scanForm.name.trim()) return ElMessage.warning('请填写批次名')

  try {

    await post('/api/compliance/scans', scanForm)

    ElMessage.success('批次已创建；代理脚本上报时可携带 scan_id 归档')

    scanVisible.value = false

    await load()

  } catch (e: any) {

    ElMessage.error(e.message)

  }

}

async function remediate(row: any) {

  try {

    await post('/api/compliance/remediation-ticket', {

      asset_id: row.asset_id,

      record_ids: [row.record_id],

    })

    ElMessage.success(`已创建整改工单（${row.asset_tag} · ${row.item_name}），可在工单台查看`)

  } catch (e: any) {

    ElMessage.error(e.message)

  }

}

// ---- 巡检项配置（管理员；README 宣称「巡检项可配」） ----

const items = ref<any[]>([])

const itemVisible = ref(false)

const itemForm = reactive<any>({ id: null, key: '', name: '', category: '安全基线', method: 'agent', severity: '中', description: '', enabled: true })

const SEVERITIES = ['高', '中', '低']

const METHODS = [

  { label: '代理脚本自动巡检', value: 'agent' },

  { label: '人工登记', value: 'manual' },

]

async function loadItems() {

  try {

    items.value = (await get('/api/compliance/items')).items

  } catch (e: any) {

    ElMessage.error(e.message)

  }

}

// ---- 手工登记与批次历史 ----

const manualVisible = ref(false)

const manualSaving = ref(false)

const assetOptions = ref<any[]>([])

const scans = ref<any[]>([])

const manualForm = reactive({ asset_id: null as number | null, item_id: null as number | null, result: '合规', detail: '', scan_id: null as number | null })

async function loadScans() {

  try { scans.value = (await get('/api/compliance/scans')).items } catch { /* 历史加载失败不阻塞主流程 */ }

}

async function loadAssetOptions() {

  try { assetOptions.value = (await get('/api/assets/options')).items } catch { /* 同上 */ }

}

function openManual() {

  Object.assign(manualForm, { asset_id: null, item_id: null, result: '合规', detail: '', scan_id: null })

  manualVisible.value = true

}

async function saveManual() {

  if (!manualForm.asset_id) return ElMessage.warning('请选择终端')

  if (!manualForm.item_id) return ElMessage.warning('请选择巡检项')

  manualSaving.value = true

  try {

    await post('/api/compliance/records/manual', { ...manualForm })

    ElMessage.success('巡检结果已登记')

    manualVisible.value = false

    await load()

  } catch (e: any) { ElMessage.error(e.message) } finally { manualSaving.value = false }

}

function openItem(row: any) {

  Object.assign(itemForm, row ? { ...row } : { id: null, key: '', name: '', category: '安全基线', method: 'agent', severity: '中', description: '', enabled: true })

  itemVisible.value = true

}

async function saveItem() {

  if (!itemForm.key.trim()) return ElMessage.warning('请填写巡检项 key')

  if (!itemForm.name.trim()) return ElMessage.warning('请填写巡检项名称')

  try {

    if (itemForm.id) await patch(`/api/compliance/items/${itemForm.id}`, itemForm)

    else await post('/api/compliance/items', itemForm)

    ElMessage.success('巡检项已保存')

    itemVisible.value = false

    await loadItems()

    await load()

  } catch (e: any) {

    ElMessage.error(e.message)

  }

}

async function removeItem(row: any) {

  try {

    await ElMessageBox.confirm(`确认删除巡检项「${row.name}」？历史记录中该项仍保留。`, '删除确认', { type: 'warning' })

    await del(`/api/compliance/items/${row.id}`)

    ElMessage.success('巡检项已删除')

    await loadItems()

    await load()

  } catch (e: any) {

    if (e !== 'cancel' && e?.message) ElMessage.error(e.message)

  }

}

</script>

<style scoped>

.stat-card { margin-bottom: 14px; min-height: 96px; }

.stat-value { font-size: 26px; font-weight: 700; }

.stat-label { font-size: 12px; color: #909399; margin-top: 4px; line-height: 1.6; }

.block { margin-bottom: 14px; }

/* 巡检项合规率行样式（与会议管理 peak-line 图表风格统一） */

.compliance-panel { background: #fafbfc; border: 1px solid #f0f2f5; border-radius: 8px; padding: 14px 16px; }

.c-line { display: flex; align-items: center; gap: 10px; margin-bottom: 10px; }

.c-line:last-child { margin-bottom: 0; }

.c-name { flex-shrink: 0; width: 300px; display: flex; align-items: center; gap: 6px; overflow: hidden; font-size: 12px; }

/* 移动端：不合规清单表不强制 720px 最小宽；巡检项合规率 .c-name 自适应；巡检项配置表同理 */
@media (max-width: 768px) {

.nc-table :deep(.el-scrollbar__wrap),
.item-table :deep(.el-scrollbar__wrap) { overflow-x: hidden !important; }

.c-name { width: min(300px, 40vw); }

}

.c-name .muted { white-space: nowrap; }

.c-name b { white-space: nowrap; overflow: hidden; text-overflow: ellipsis; font-size: 12px; font-weight: 500; }

.c-num { flex-shrink: 0; white-space: nowrap; font-size: 12px; color: #5a6478; width: 52px; text-align: right; }

/* 部署信息字体与全站说明文字统一（12px） */

.agent-tip :deep(.el-alert__title) { font-size: 12px; line-height: 1.6; }

</style>
