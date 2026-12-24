<template>

  <div>

    <el-row :gutter="14">

      <el-col :span="6" v-for="c in cards" :key="c.label">

        <el-card shadow="never" class="stat-card">

          <div class="stat-value" :style="{ color: c.color }">{{ c.value }}</div>

          <div class="stat-label">{{ c.label }}</div>

        </el-card>

      </el-col>

    </el-row>

    <el-card shadow="never" class="filter-card">

      <div class="filters">

        <!-- 搜索范围扩展至 编号/名称/IP/位置/品牌/型号 -->

        <el-input v-model="q" placeholder="搜索编号/名称/品牌/型号/IP/位置" clearable style="width: 240px" @keyup.enter="load" @clear="load" />

        <el-select v-model="deviceType" placeholder="类型" clearable style="width: 140px" @change="load">

          <el-option v-for="t in deviceTypes" :key="t" :label="t" :value="t" />

        </el-select>

        <el-select v-model="status" placeholder="状态" clearable style="width: 140px" @change="load">

          <el-option v-for="s in statuses" :key="s" :label="s" :value="s" />

        </el-select>

        <el-button type="primary" @click="load">查询</el-button>

        <div style="flex: 1" />

        <!-- 筛选栏主操作与同排控件统一为默认尺寸（输入框/下拉/查询按钮均 32px），不加 size="small" -->
        <el-button v-if="auth.can('devices.write')" plain :loading="probingAll" @click="probeAll">

          <el-icon style="margin-right: 4px"><Connection /></el-icon>全部探活

        </el-button>

        <el-button v-if="auth.can('devices.write')" type="primary" plain @click="openEditor(null)">

          <el-icon style="margin-right: 4px"><Plus /></el-icon>登记设备

        </el-button>

      </div>

    </el-card>

    <el-card shadow="never">

      <el-table :data="pagedItems" v-loading="loading" stripe class="net-table">

        <!-- 状态列第一列，列序与资产台账一致；名称字段已移除，设备标识为「资产编号 + 品牌 + 型号」
             最近检测 / 保修到期日 / IP 均移入「查看」弹窗 -->

        <el-table-column label="状态" :min-width="isMobile ? 70 : 85">

          <template #default="{ row }">

            <el-tag :type="({ 在线: 'success', 失联: 'danger', 停用: 'info', 备用: '' } as any)[row.status]" size="small">{{ row.status }}</el-tag>

          </template>

        </el-table-column>

        <el-table-column v-if="!isMobile" prop="asset_tag" label="资产编号" min-width="130" show-overflow-tooltip />

        <el-table-column v-if="!isMobile" prop="device_type" label="类型" min-width="100" />

        <el-table-column v-if="!isMobile" label="品牌" min-width="110">

          <template #default="{ row }">{{ row.vendor || '-' }}</template>

        </el-table-column>

        <el-table-column v-if="!isMobile" prop="model" label="型号" min-width="140" show-overflow-tooltip />

        <el-table-column v-if="!isMobile" prop="location" label="位置" min-width="130" show-overflow-tooltip />

        <el-table-column v-if="!isMobile" prop="notes" label="备注" min-width="160" show-overflow-tooltip />

        <el-table-column :width="isMobile ? 130 : 180" fixed="right">

          <template #default="{ row }">

            <div class="row-actions">

              <el-button size="small" type="primary" plain @click="showDetail(row)">查看</el-button>

              <template v-if="auth.can('devices.write')">

                <el-button size="small" @click="openEditor(row)">编辑</el-button>

                <el-button v-if="!isMobile" size="small" type="danger" plain @click="remove(row)">删除</el-button>

              </template>

            </div>

          </template>

        </el-table-column>

      </el-table>

        <el-pagination

          v-model:current-page="netPage"

          :page-size="20"

          :total="items.length"

          layout="total, prev, pager, next"


        />

    </el-card>

    <!-- 查看（只读详情）：承接表格移出的 IP 地址，以及表格未展示的序列号/固件/端口等台账字段 -->

    <el-dialog v-model="detailVisible" :title="detailTitle" width="720px">

      <el-descriptions v-if="detailRow" :column="2" border label-width="96px">

        <el-descriptions-item label="资产编号">{{ detailRow.asset_tag || '-' }}</el-descriptions-item>

        <el-descriptions-item label="类型">{{ detailRow.device_type || '-' }}</el-descriptions-item>

        <el-descriptions-item label="状态">

          <el-tag :type="({ 在线: 'success', 失联: 'danger', 停用: 'info', 备用: '' } as any)[detailRow.status]" size="small">{{ detailRow.status }}</el-tag>

        </el-descriptions-item>

        <el-descriptions-item label="管理 IP">

          <span class="mono">{{ detailRow.ip || '-' }}</span>

        </el-descriptions-item>

        <el-descriptions-item label="探测端口">{{ detailRow.mgmt_port || '-' }}</el-descriptions-item>

        <el-descriptions-item label="品牌">{{ detailRow.vendor || '-' }}</el-descriptions-item>

        <el-descriptions-item label="型号">{{ detailRow.model || '-' }}</el-descriptions-item>

        <el-descriptions-item label="位置">{{ detailRow.location || '-' }}</el-descriptions-item>

        <el-descriptions-item label="序列号">{{ detailRow.serial_no || '-' }}</el-descriptions-item>

        <el-descriptions-item label="固件版本">{{ detailRow.firmware || '-' }}</el-descriptions-item>

        <el-descriptions-item label="自动探活">{{ detailRow.probe_enabled ? '开启' : '关闭' }}</el-descriptions-item>

        <!-- 最近检测格右侧带「立即探活」：只探这一台，结果直接回写状态/在线时间 -->
        <el-descriptions-item label="最近检测">

          <div class="probe-cell">

            <span class="nowrap">{{ formatDateTime(detailRow.last_checked_at, '未检测') }}</span>

            <el-button

              v-if="auth.can('devices.write')"

              size="small" plain type="primary"

              :loading="probingOne === detailRow.id"

              @click="probeDevice(detailRow)"

            ><el-icon style="margin-right: 4px"><Connection /></el-icon>立即探活</el-button>

          </div>

        </el-descriptions-item>

        <el-descriptions-item label="最后在线">

          <span class="nowrap">{{ formatDateTime(detailRow.last_seen_at, '未知') }}</span>

        </el-descriptions-item>

        <el-descriptions-item label="保修到期日">

          <span v-if="detailRow.expire_date" :style="{ whiteSpace: 'nowrap', ...expireStyle(detailRow.expire_date) }">{{ detailRow.expire_date }}</span>

          <span v-else class="muted">-</span>

        </el-descriptions-item>

        <el-descriptions-item label="备注" :span="2">

          <span v-if="detailRow.notes">{{ detailRow.notes }}</span>

          <span v-else class="muted">-</span>

        </el-descriptions-item>

      </el-descriptions>

      <template #footer>

        <el-button @click="detailVisible = false">关闭</el-button>

      </template>

    </el-dialog>

    <el-dialog v-model="visible" :title="form.id ? '编辑设备' : '登记设备'" width="720px">

      <el-form label-width="90px">

        <!-- 资产编号与品牌/型号分列（与资产台账口径一致）；名称字段已移除，品牌与型号为必填 -->

        <el-form-item label="资产编号">

          <el-input v-model="form.asset_tag" placeholder="留空自动生成（如 NET-0001）" />

        </el-form-item>

        <el-form-item label="类型">

          <el-select v-model="form.device_type" style="width: 100%">

            <el-option v-for="t in deviceTypes" :key="t" :label="t" :value="t" />

          </el-select>

        </el-form-item>

        <el-form-item label="品牌" required><el-input v-model="form.vendor" placeholder="如 华为 / H3C / 思科" /></el-form-item>

        <el-form-item label="型号" required><el-input v-model="form.model" placeholder="如 S5731（不含品牌名）" /></el-form-item>

        <el-form-item label="管理 IP" required><el-input v-model="form.ip" placeholder="如 192.168.10.2" /></el-form-item>

        <el-form-item label="探测端口">

          <el-input-number v-model="form.mgmt_port" :min="1" :max="65535" style="width: 160px" placeholder="留空自动尝试常见端口" />

        </el-form-item>

        <el-form-item label="位置"><el-input v-model="form.location" placeholder="如 5F 弱电间" /></el-form-item>

        <el-form-item label="序列号"><el-input v-model="form.serial_no" /></el-form-item>

        <el-form-item label="固件版本"><el-input v-model="form.firmware" /></el-form-item>

        <el-form-item label="状态">

          <el-select v-model="form.status" style="width: 160px">

            <el-option v-for="s in statuses" :key="s" :label="s" :value="s" />

          </el-select>

        </el-form-item>

        <el-form-item label="保修到期">

          <el-date-picker

            v-model="form.expire_date"

            type="date"

            value-format="YYYY-MM-DD"

            placeholder="维保/保修到期日（选填）"

            style="width: 100%"

          />

        </el-form-item>

        <el-form-item label="自动探活"><el-switch v-model="form.probe_enabled" /></el-form-item>

        <el-form-item label="备注"><el-input v-model="form.notes" type="textarea" :rows="2" /></el-form-item>

      </el-form>

      <template #footer>

        <el-button @click="visible = false">取消</el-button>

        <el-button type="primary" @click="save">保存</el-button>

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

const loading = ref(false)

const probingAll = ref(false)


const items = ref<any[]>([])

const netPage = ref(1)

const pagedItems = computed(() => items.value.slice((netPage.value - 1) * 20, netPage.value * 20))

const summary = ref<any>({})

const deviceTypes = ref<string[]>([])

const statuses = ref<string[]>([])

const q = ref('')

const deviceType = ref('')

const status = ref('')

const visible = ref(false)

// 查看弹窗（只读详情）：承接表格移出的 IP 地址与未上表的台账字段

const detailVisible = ref(false)

const detailRow = ref<any>(null)

// 设备标识：名称字段已从设备管理移除，统一显示「资产编号 品牌 型号」（与后端 display_label 同口径）

function deviceLabel(row: any): string {

  return [row?.asset_tag, row?.vendor, row?.model].filter(Boolean).join(' ')

}

const detailTitle = computed(() => (detailRow.value ? `设备详情 · ${deviceLabel(detailRow.value)}` : '设备详情'))

function showDetail(row: any) {

  detailRow.value = row

  detailVisible.value = true

}

const form = reactive<any>({})

const cards = computed(() => [

  { label: '设备总数', value: summary.value.total ?? '—', color: '#1d2535' },

  { label: '在线', value: summary.value.by_status?.在线 ?? 0, color: '#67c23a' },

  { label: '失联', value: summary.value.by_status?.失联 ?? 0, color: '#f56c6c' },

  { label: '类型分布', value: Object.keys(summary.value.by_type || {}).length, color: '#2f6fed' },

])

onMounted(load)

async function load() {

  loading.value = true

  try {

    const params = new URLSearchParams()

    if (q.value) params.set('q', q.value)

    if (deviceType.value) params.set('device_type', deviceType.value)

    if (status.value) params.set('status', status.value)

    const res = await get(`/api/network-devices?${params}`)

    items.value = res.items

    summary.value = res.summary

    deviceTypes.value = res.device_types

    statuses.value = res.statuses

  } catch (e: any) {

    ElMessage.error(e.message)

  } finally {

    loading.value = false

  }

}

async function probeAll() {

  probingAll.value = true

  try {

    const r = await post('/api/network-devices/probe-all')

    ElMessage.success(`探活完成：在线 ${r.online}，失联 ${r.offline}`)

    await load()

  } catch (e: any) {

    ElMessage.error(e.message)

  } finally {

    probingAll.value = false

  }

}

/** 查看弹窗里的单台探活：只探当前这一台，状态与在线时间由后端写回 */
const probingOne = ref<number | null>(null)

async function probeDevice(row: any) {

  if (!row || probingOne.value) return

  probingOne.value = row.id

  try {

    const r = await post(`/api/network-devices/${row.id}/probe`)

    ElMessage.success(`探活完成：${r.status}`)

    await load()

    // 列表重载后 detailRow 指向旧对象，按 id 换成新行，弹窗里的状态/在线时间才会刷新

    const fresh = items.value.find((x: any) => x.id === row.id)

    if (fresh) detailRow.value = fresh

  } catch (e: any) {

    ElMessage.error(e.message)

  } finally {

    probingOne.value = null

  }

}

function openEditor(row: any) {

  Object.assign(form, row

    ? { ...row, asset_tag: row.asset_tag || '', expire_date: row.expire_date || null }

    : { id: null, device_type: '交换机', vendor: '', model: '', ip: '', mgmt_port: null, location: '', serial_no: '', firmware: '', status: '备用', probe_enabled: true, asset_tag: '', expire_date: null, notes: '' })

  visible.value = true

}

// 到期日红标样式（30 天内临期橙、已过期红），与资产台账一致

function expireStyle(d: string) {

  const days = Math.round((new Date(d + 'T00:00:00').getTime() - new Date(new Date().toLocaleDateString('sv-SE') + 'T00:00:00').getTime()) / 86400000)

  if (days < 0) return { color: '#f56c6c', fontWeight: 600 }

  if (days <= 30) return { color: '#e6a23c', fontWeight: 600 }

  return { color: '#606266' }

}

async function save() {

  // 品牌与型号为必填（名称字段已移除）；资产编号留空由后端自动生成（NET- 前缀取现存最大序号 +1，避免前端按总数猜测撞号）
  if (!form.vendor.trim()) return ElMessage.warning('请填写品牌')

  if (!form.model.trim()) return ElMessage.warning('请填写型号')

  if (!form.ip.trim()) return ElMessage.warning('请填写管理 IP')

  try {

    if (form.id) await patch(`/api/network-devices/${form.id}`, form)

    else await post('/api/network-devices', form)

    ElMessage.success('已保存')

    visible.value = false

    await load()

  } catch (e: any) {

    ElMessage.error(e.message)

  }

}

async function remove(row: any) {

  await ElMessageBox.confirm(`确认删除设备「${deviceLabel(row)}」？`, '删除确认', { type: 'warning' })

  try { await del(`/api/network-devices/${row.id}`); await load() } catch (e: any) { ElMessage.error(e.message) }

}

</script>

<style scoped>

.stat-card { margin-bottom: 14px; text-align: center; }

.stat-value { font-size: 24px; font-weight: 700; }

.stat-label { font-size: 12px; color: #909399; margin-top: 4px; }

.filter-card { margin-bottom: 14px; }

.filters { display: flex; gap: 10px; align-items: center; }

.mono { font-family: Menlo, Consolas, monospace; font-size: 12px; }

.nowrap { white-space: nowrap; }

/* 查看弹窗的最近检测格：检测时间 + 立即探活按钮同一行 */
.probe-cell { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }

/* 移动端：设备表不强制 720px 最小宽，跟随容器收缩；筛选行折行 */
@media (max-width: 768px) {

.net-table :deep(.el-scrollbar__wrap) { overflow-x: hidden !important; }

.filters { flex-wrap: wrap; }

.filters > * { flex-shrink: 1; min-width: 0; }

.filters :deep(.el-input), .filters :deep(.el-select) { width: auto !important; flex: 1 1 140px; }

}

</style>
