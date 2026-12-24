<template>

  <div>

    <el-alert
type="warning" :closable="false" show-icon style="margin-bottom: 12px"

      title="备份文件包含全部业务数据与账号信息，请妥善保管。" />

    <!-- 定时备份：定时计划 + 立即备份（手动行）统一管理 -->

    <ModuleCard title="定时备份" hint="立即执行与定时计划统一在此管理；手动行（立即执行）按格式与备份位置单独执行">

      <template #actions>

        <el-button type="primary" plain size="small" @click="openPlan(null)"><el-icon><Plus /></el-icon>&nbsp;新增计划</el-button>

        <el-button size="small" plain @click="openRestore">恢复数据</el-button>

      </template>

      <el-table :data="planRows" size="small" stripe class="plan-table">

        <!-- 状态列前置 -->

        <!-- 状态/名称/格式三列固定宽度，与下方「备份位置」表左缘严格对齐 -->

        <el-table-column label="状态" :width="isMobile ? 70 : 92">

          <template #default="{ row }">

            <el-tag v-if="row.isRun" type="info" size="small">手动</el-tag>

            <el-tag v-else :type="row.enabled ? 'success' : 'info'" size="small">{{ row.enabled ? '启用' : '停用' }}</el-tag>

            <div v-if="row.last_error" class="hint" style="color: #f56c6c">{{ row.last_error }}</div>

          </template>

        </el-table-column>

        <el-table-column prop="name" label="名称" :width="isMobile ? 100 : 135" show-overflow-tooltip />

        <el-table-column v-if="!isMobile" label="格式" width="90">

          <template #default="{ row }">{{ ({ sqlite: '整库 zip', json: 'JSON', csv: 'CSV' } as any)[row.format] }}</template>

        </el-table-column>

        <el-table-column v-if="!isMobile" label="频率" min-width="110">

          <template #default="{ row }">

            <span v-if="row.isRun">-</span>

            <template v-else>

              {{ ({ daily: '每天', weekly: '每周', monthly: '每月' } as any)[row.frequency] }}

              <span v-if="row.frequency === 'weekly'">周{{ '一二三四五六日'[row.weekday] }}</span>

              <span v-if="row.frequency === 'monthly'">每月{{ row.month_day }}日</span>

            </template>

          </template>

        </el-table-column>

        <el-table-column v-if="!isMobile" label="时间" min-width="70">

          <template #default="{ row }">{{ row.isRun ? '-' : row.time }}</template>

        </el-table-column>

        <el-table-column v-if="!isMobile" label="保留份数" min-width="80">

          <template #default="{ row }">{{ row.isRun ? '-' : row.keep_last }}</template>

        </el-table-column>

        <el-table-column v-if="!isMobile" label="下次执行" min-width="150">

          <template #default="{ row }">{{ row.isRun ? '-' : (row.next_run || '-') }}</template>

        </el-table-column>

        <!-- 备份位置：与「备份位置」卡片的「名称」列同口径，只显示位置名称（不再附加协议后缀） -->

        <el-table-column label="备份位置" :min-width="isMobile ? 110 : 140">

          <template #default="{ row }">{{ row.isRun ? row.targetLabel : targetLabelOf(row.target_id) }}</template>

        </el-table-column>

        <el-table-column :width="isMobile ? 150 : 290" fixed="right">

          <template #default="{ row }">

            <div class="row-actions">

              <el-button size="small" type="primary" plain :loading="runningRow === row.key" @click="runRow(row)">立即执行</el-button>

              <!-- 手动行与计划行一致：编辑 / 停用（手动行恒置灰）/ 删除 -->

              <el-button size="small" @click="openPlan(row)">编辑</el-button>

              <el-button v-if="!isMobile" size="small" :disabled="row.isRun || row.frequency === 'manual'" @click="togglePlan(row)">{{ row.enabled ? '停用' : '启用' }}</el-button>

              <el-button v-if="!isMobile" size="small" type="danger" plain @click="removePlan(row)">删除</el-button>

            </div>

          </template>

        </el-table-column>

      </el-table>

    </ModuleCard>

    <!-- 备份位置：本机地址条目 + 远端目标 -->

    <ModuleCard title="备份位置" hint="未配置远端目标时，备份文件默认保存在本机 data/backups/ 目录；配置目标后，立即备份与定时计划可推送（FTPS / SMB3 / SFTP / WebDAV，加密传输）。凭据仅存服务端、不回显。">

      <template #actions>

        <el-button type="primary" plain size="small" @click="openTarget(null)"><el-icon><Plus /></el-icon>&nbsp;新增目标</el-button>

      </template>

      <el-table :data="locationRows" size="small" stripe class="target-table">

        <!-- 列宽与上方「定时备份」表同口径：状态/名称/格式三列固定宽度，保证两表左缘整齐 -->

        <el-table-column label="状态" :width="isMobile ? 70 : 92">

          <template #default="{ row }">

            <el-tag v-if="row.is_local" type="success" size="small">本地</el-tag>

            <template v-else>

              <el-tag :type="row.enabled ? 'success' : 'info'" size="small">{{ row.enabled ? '启用' : '停用' }}</el-tag>

              <div v-if="row.last_error" class="hint" style="color: #f56c6c">{{ row.last_error }}</div>

            </template>

          </template>

        </el-table-column>

        <el-table-column prop="name" label="名称" :width="isMobile ? 100 : 135" show-overflow-tooltip />

        <!-- 协议列固定 90px，与上方「格式」列等宽；长协议名靠省略号 + 悬浮提示 -->

        <el-table-column v-if="!isMobile" label="协议" width="90">

          <template #default="{ row }">

            <span v-if="row.is_local">本地目录</span>

            <el-tooltip v-else :content="`${protocolLabel(row.protocol)}（${protocolHint(row.protocol)}）`" placement="top">

              <span class="proto-name">{{ protocolLabel(row.protocol) }}</span>

            </el-tooltip>

          </template>

        </el-table-column>

        <!-- 备份地址：占据剩余全部宽度，路径不截断、允许折行完整显示 -->

        <el-table-column label="备份地址" min-width="200">

          <template #default="{ row }">

            <span v-if="row.is_local" class="path-text">{{ row.remote_path }}</span>

            <template v-else>

              <span class="path-text">{{ row.host }}<span v-if="row.port">:{{ row.port }}</span><span v-if="row.remote_path && row.remote_path !== '/'"><span class="muted"> · </span>{{ row.remote_path }}</span></span>

            </template>

          </template>

        </el-table-column>

        <!-- 操作列按最宽场景（远端：测试/编辑/停用/删除 四按钮）定宽，其余宽度全部让给备份地址列 -->

        <el-table-column :width="isMobile ? 170 : 240" fixed="right">

          <template #default="{ row }">

            <div v-if="!row.is_local" class="row-actions">

              <el-button size="small" type="primary" plain @click="testTarget(row)">测试</el-button>

              <el-button size="small" @click="openTarget(row)">编辑</el-button>

              <el-button v-if="!isMobile" size="small" @click="toggleTarget(row)">{{ row.enabled ? '停用' : '启用' }}</el-button>

              <el-button v-if="!isMobile" size="small" type="danger" plain @click="removeTarget(row)">删除</el-button>

            </div>

            <div v-else class="row-actions">

              <el-button size="small" @click="openTarget(row)">编辑</el-button>

              <el-button v-if="!isMobile" size="small" type="danger" plain @click="removeTarget(row)">删除</el-button>

            </div>

          </template>

        </el-table-column>

      </el-table>

    </ModuleCard>

    <!-- 备份文件 -->

    <ModuleCard title="备份文件">

      <template #actions>

        <el-button size="small" plain @click="load">刷新</el-button>

      </template>

      <el-table :data="files" size="small" stripe class="file-table">

        <el-table-column prop="filename" label="文件名" :min-width="isMobile ? 130 : 280" show-overflow-tooltip />

        <el-table-column v-if="!isMobile" label="大小" min-width="100">

          <template #default="{ row }">{{ (row.size / 1024).toFixed(0) }} KB</template>

        </el-table-column>

        <el-table-column v-if="!isMobile" label="格式" min-width="90">

          <template #default="{ row }">{{ ({ sqlite: '整库 zip', json: 'JSON', csv: 'CSV' } as any)[row.format] }}</template>

        </el-table-column>

        <el-table-column v-if="!isMobile" label="生成时间" min-width="170">

          <template #default="{ row }">{{ formatDateTime(row.created_at) }}</template>

        </el-table-column>

        <el-table-column :width="isMobile ? 110 : 260" fixed="right">

          <template #default="{ row }">

            <div class="row-actions">

              <el-button size="small" type="primary" plain @click="download(row)">下载</el-button>

              <el-tooltip v-if="row.format === 'csv'" content="CSV 为工单报表留档，不作为恢复源" placement="top">

                <span>

                  <el-button size="small" type="info" disabled>恢复</el-button>

                </span>

              </el-tooltip>

              <el-button

                v-else

                size="small"

                type="warning"

                plain

                @click="restore(row)"

              >恢复</el-button>

              <el-button v-if="!isMobile" size="small" type="danger" plain @click="removeFile(row)">删除</el-button>

            </div>

          </template>

        </el-table-column>

      </el-table>

    </ModuleCard>

    <!-- 计划编辑 -->

    <el-dialog v-model="planVisible" :title="planForm.id ? '编辑计划' : '新增计划'" width="560px">

      <el-form label-width="80px">

        <el-form-item label="名称" required>

          <el-input v-model="planForm.name" placeholder="如：每日整库备份" />

        </el-form-item>

        <el-form-item label="格式">

          <el-radio-group v-model="planForm.format">

            <el-radio-button value="sqlite">整库 zip</el-radio-button>

            <el-radio-button value="json">JSON</el-radio-button>

            <el-radio-button value="csv">CSV</el-radio-button>

          </el-radio-group>

        </el-form-item>

        <el-form-item label="频率">

          <el-select v-model="planForm.frequency" style="width: 110px">

            <el-option label="每天" value="daily" />

            <el-option label="每周" value="weekly" />

            <el-option label="每月" value="monthly" />

            <el-option label="手动" value="manual" />

          </el-select>

          <el-select v-if="planForm.frequency === 'weekly'" v-model="planForm.weekday" style="width: 110px; margin-left: 8px">

            <el-option v-for="(n, i) in ['周一', '周二', '周三', '周四', '周五', '周六', '周日']" :key="i" :label="n" :value="i" />

          </el-select>

          <el-select v-if="planForm.frequency === 'monthly'" v-model="planForm.month_day" style="width: 110px; margin-left: 8px">

            <el-option v-for="i in 28" :key="i" :label="`${i} 日`" :value="i" />

          </el-select>

          <el-time-select v-if="planForm.frequency !== 'manual'" v-model="planForm.time" start="00:00" step="00:30" end="23:30" style="width: 120px; margin-left: 8px" />

          <span v-if="planForm.frequency === 'manual'" class="hint" style="margin-left: 8px">手动：不按时间调度，只在点「立即执行」时备份</span>

        </el-form-item>

        <el-form-item label="保留份数">

          <el-input-number v-model="planForm.keep_last" :min="1" :max="100" />

        </el-form-item>

        <el-form-item label="备份位置">

          <el-select v-model="planForm.target_id" clearable placeholder="不推送（仅本地）" style="width: 180px">

            <el-option v-for="t in targets" :key="t.id" :label="t.name" :value="t.id" />

          </el-select>

        </el-form-item>

        <el-form-item label="启用">

          <el-switch v-model="planForm.enabled" />

        </el-form-item>

      </el-form>

      <template #footer>

        <el-button @click="planVisible = false">取消</el-button>

        <el-button type="primary" @click="savePlan">保存</el-button>

      </template>

    </el-dialog>

    <!-- 恢复数据：从备份文件列表中选择恢复，或上传备份文件恢复（原「上传备份恢复」按钮功能） -->

    <el-dialog v-model="restoreVisible" title="恢复数据" width="480px">

      <el-alert
type="warning" :closable="false" show-icon style="margin-bottom: 12px"

        title="恢复为覆盖式操作，将清空现有数据并以备份重建；整库 zip 恢复后需重启服务生效。" />

      <el-form label-width="90px">

        <el-form-item label="备份文件">

          <el-select v-model="restoreFile" filterable placeholder="选择可恢复的备份文件" style="width: 100%">

            <el-option

              v-for="f in files.filter((x: any) => x.format !== 'csv')"

              :key="f.filename"

              :label="`${f.filename}（${f.format === 'json' ? 'JSON 数据包' : '整库 zip'}）`"

              :value="f.filename"

            />

          </el-select>

          <div v-if="!files.some((x: any) => x.format !== 'csv')" class="hint">暂无可恢复的备份文件（CSV 报表不支持恢复）。</div>

        </el-form-item>

        <el-form-item label="上传恢复">

          <el-upload :show-file-list="false" :http-request="doImport" accept=".json,.zip" style="display: inline-block">

            <el-button type="warning" plain :loading="importing">

              <el-icon style="margin-right: 4px"><Upload /></el-icon>上传备份文件恢复

            </el-button>

          </el-upload>

          <div class="hint" style="width: 100%">.json 在线重建数据（无需重启）；.zip 覆盖整库与附件（需重启服务）</div>

        </el-form-item>

      </el-form>

      <template #footer>

        <el-button @click="restoreVisible = false">取消</el-button>

        <el-button type="primary" :loading="restoring" @click="submitRestore">恢复数据</el-button>

      </template>

    </el-dialog>

    <!-- 远程目标编辑 -->

    <el-dialog v-model="targetVisible" :title="targetForm.id ? '编辑目标' : '新增备份目标'" width="720px">

      <el-alert
type="warning" :closable="false" show-icon style="margin-bottom: 12px"

        title="凭据仅存服务端、保存后不回显。FTP 走 FTPS（TLS 加密），SMB 走 SMB3 加密共享。" />

      <el-form label-width="90px">

        <el-form-item label="名称" required>

          <el-input v-model="targetForm.name" placeholder="如：NAS 每日备份" />

        </el-form-item>

        <el-form-item label="协议">

          <el-radio-group v-model="targetForm.protocol">

            <el-radio-button value="local">本地目录</el-radio-button>

            <el-radio-button value="ftp">FTPS</el-radio-button>

            <el-radio-button value="smb">SMB（Samba）</el-radio-button>

            <el-radio-button value="sftp">SFTP</el-radio-button>

            <el-radio-button value="webdav">WebDAV</el-radio-button>

          </el-radio-group>

        </el-form-item>

        <template v-if="targetForm.protocol !== 'local'">

          <el-form-item label="主机" required>

            <el-input v-model="targetForm.host" placeholder="如 10.0.0.5 或 nas.example.com" />

          </el-form-item>

          <el-form-item label="端口">

            <el-input v-model="targetForm.port" placeholder="留空用默认（FTPS 21 / SMB 445 / SFTP 22 / WebDAV 443）" />

          </el-form-item>

          <el-form-item label="账号" required>

            <el-input v-model="targetForm.username" placeholder="登录账号" />

          </el-form-item>

          <el-form-item label="口令">

            <el-input v-model="targetForm.password" :placeholder="targetForm.password_set ? '留空保留原口令' : '请输入口令'" autocomplete="new-password" show-password />

          </el-form-item>

        </template>

        <el-form-item :label="targetForm.protocol === 'local' ? '本地地址' : '备份地址'">

          <el-input
v-model="targetForm.remote_path"

            :placeholder="targetForm.protocol === 'local' ? '如 /path/to/backups（留空用默认 data/backups/）' : targetForm.protocol === 'smb' ? '首段为共享名，如 yidesk/daily' : '远端目录，如 /backups/daily'" />

          <div v-if="targetForm.protocol === 'local'" class="hint">本机磁盘目录；备份文件产出后存放于此，留空用默认 data/backups/</div>

          <div v-else class="hint">SMB：首段填共享名，其余为共享内目录；FTPS/SFTP/WebDAV：填远端目录</div>

        </el-form-item>

        <el-form-item label="启用">

          <el-switch v-model="targetForm.enabled" />

        </el-form-item>

      </el-form>

      <template #footer>

        <el-button @click="targetVisible = false">取消</el-button>

        <el-button type="primary" @click="saveTarget">保存</el-button>

      </template>

    </el-dialog>

  </div>

</template>

<script setup lang="ts">

import { computed, onMounted, ref } from 'vue'

import { ElMessage, ElMessageBox } from 'element-plus'

import { del, get, patch, post } from '@/api/http'

import ModuleCard from '@/components/ModuleCard.vue'
import { isMobile } from '@/utils/device'
import { formatDateTime } from '@/utils/format'

const files = ref<any[]>([])

const plans = ref<any[]>([])

const targets = ref<any[]>([])

// 远程备份协议的展示名与加密口径（均为加密传输，无明文 FTP）

const PROTOCOL_LABELS: Record<string, string> = { ftp: 'FTPS', smb: 'SMB', sftp: 'SFTP', webdav: 'WebDAV' }

const PROTOCOL_HINTS: Record<string, string> = { ftp: 'TLS', smb: 'SMB3', sftp: 'SSH', webdav: 'HTTPS' }

function protocolLabel(p: string): string {

  return PROTOCOL_LABELS[p] || p

}

function protocolHint(p: string): string {

  return PROTOCOL_HINTS[p] || ''

}

// 本机位置的展示名：取「备份位置」卡片里那条本机条目的名称（可被用户改名），没有条目时回退「本机」
// 具体磁盘路径只在下方「备份位置」卡片的备份地址列展示，本表只显示名称
const localTargetName = computed(() => targets.value.find((t) => t.protocol === 'local')?.name || '本机')

const runRows = computed(() => {

  const formats = [

    { key: 'sqlite', label: '整库 zip（含附件）' },

    { key: 'json', label: 'JSON 数据包' },

    { key: 'csv', label: '工单 CSV' },

  ]

  // 本机条目（protocol=local）与 target_id=null 是同一个落点（都写 backup_dir()），
  // 由下方每格式的固定「本机」行代表；若当远端目标再遍历一遍，同一格式会出现两条「本机」路径
  const remoteTargets = targets.value.filter((t) => t.enabled !== false && t.protocol !== 'local')

  const localName = localTargetName.value

  const rows: any[] = []

  for (const f of formats) {

    rows.push({ key: `local-${f.key}`, format: f.key, target_id: null, formatLabel: f.label, targetLabel: localName })

    for (const t of remoteTargets) {

      rows.push({

        key: `${f.key}-t${t.id}`, format: f.key, target_id: t.id, formatLabel: f.label,

        targetLabel: t.name,

      })

    }

  }

  return rows

})

const runningRow = ref<string | null>(null)

// 计划行的备份位置展示：只显示位置名称，与「备份位置」卡片的名称列同口径

function targetLabelOf(targetId: number | null | undefined): string {

  if (targetId === null || targetId === undefined) return localTargetName.value

  const t = targets.value.find((x) => x.id === targetId)

  return t ? t.name : '-'

}

// 定时备份表：定时计划行 + 手动立即备份行合并展示（手动行状态列显示「手动」，频率/时间等列显示 -）

const planRows = computed(() => {

  const rows: any[] = plans.value.map((p: any) => ({ ...p, isRun: false, key: `plan-${p.id}` }))

  for (const r of runRows.value) {

    rows.push({

      key: r.key, isRun: true, name: '立即执行', enabled: true, last_error: null,

      format: r.format, formatLabel: r.formatLabel, target_id: r.target_id, targetLabel: r.targetLabel,

      frequency: '', time: '', keep_last: '', next_run: '',

    })

  }

  return rows

})

// 备份位置表：本机条目（protocol=local，由后端 seed，可编辑/删除）+ 远端目标

const locationRows = computed(() => targets.value.map((t: any) => ({ ...t, is_local: t.protocol === 'local' })))

const restoreVisible = ref(false)

const restoreFile = ref<string>('')

const restoring = ref(false)

const targetVisible = ref(false)

const targetForm = ref<any>({})

const importing = ref(false)

const planVisible = ref(false)

const planForm = ref<any>({})

onMounted(load)

async function load() {

  try {

    const res = await get('/api/admin/backups')

    files.value = res.files

    plans.value = res.plans

    targets.value = res.targets || []

  } catch (e: any) {

    ElMessage.error(e.message)

  }

}

async function runRow(row: any) {

  runningRow.value = row.key

  try {

    const res = await post('/api/admin/backups/run', { format: row.format, target_id: row.target_id || null })

    let tip = `备份完成：${res.filename}`

    if (res.push && res.push.total > 0) {

      tip += `；远程推送 ${res.push.pushed}/${res.push.total}`

      const failed = (res.push.results || []).filter((r: any) => !r.ok).map((r: any) => `${r.name}(${r.error})`)

      if (failed.length) tip += `（失败：${failed.join('；')}）`

    }

    ElMessage.success(tip)

    await load()

  } catch (e: any) {

    ElMessage.error(e.message)

  } finally {

    runningRow.value = null

  }

}

function openRestore() {

  restoreFile.value = ''

  restoreVisible.value = true

}

async function submitRestore() {

  if (!restoreFile.value) return ElMessage.warning('请选择备份文件')

  restoring.value = true

  try {

    const row = files.value.find((f: any) => f.filename === restoreFile.value)

    if (row) await restore(row)

    restoreVisible.value = false

  } catch (e: any) {

    ElMessage.error(e.message)

  } finally {

    restoring.value = false

  }

}

async function doImport(opt: any) {

  try {

    // 确认口令由后端校验（配置下发，前端不写死字面量，避免与服务端配置不一致）

    const { value: confirm } = await ElMessageBox.prompt(

      '恢复为覆盖式操作，将清空现有数据并以备份重建。输入确认口令：',

      '上传备份恢复', {

        inputPlaceholder: '确认口令',

        confirmButtonText: '恢复', cancelButtonText: '取消', type: 'warning',

      },

    )

  } catch {

    return

  }

  importing.value = true

  try {

    const fd = new FormData()

    fd.append('file', opt.file)

    fd.append('confirm', confirm)

    const token = localStorage.getItem('itops_token') || ''

    const resp = await fetch('/api/admin/backups/import', {

      method: 'POST', headers: { Authorization: `Bearer ${token}` }, body: fd,

    })

    const data = await resp.json().catch(() => ({}))

    if (!resp.ok) throw new Error(data.detail || '导入失败')

    if (data.restart_required) {

      await ElMessageBox.alert('整库恢复完成，请重启服务后生效。', '恢复完成', { type: 'success' })

    } else {

      ElMessage.success(`数据恢复完成（工单 ${data.ticket_count} 条）`)

    }

    await load()

  } catch (e: any) {

    ElMessage.error(e.message || '导入失败')

  } finally {

    importing.value = false

  }

}

async function restore(row: any) {

  try {

    // 确认口令由后端校验（配置下发，前端不写死字面量，避免与服务端配置不一致）

    const { value: confirm } = await ElMessageBox.prompt(

      `从「${row.filename}」恢复为覆盖式操作，将清空现有数据。输入确认口令：`,

      '恢复备份', {

        inputPlaceholder: '确认口令',

        confirmButtonText: '恢复', cancelButtonText: '取消', type: 'warning',

      },

    )

  } catch {

    return

  }

  try {

    const res = await post(`/api/admin/backups/restore/${row.filename}`, { confirm })

    if (res.restart_required) {

      await ElMessageBox.alert('整库恢复完成，请重启服务后生效。', '恢复完成', { type: 'success' })

    } else {

      ElMessage.success(`数据恢复完成（工单 ${res.ticket_count} 条）`)

    }

    await load()

  } catch (e: any) {

    ElMessage.error(e.message)

  }

}

async function download(row: any) {

  try {

    const token = localStorage.getItem('itops_token') || ''

    const resp = await fetch(`/api/admin/backups/${row.filename}/download`, {

      headers: { Authorization: `Bearer ${token}` },

    })

    if (!resp.ok) throw new Error('下载失败')

    const blob = await resp.blob()

    const url = URL.createObjectURL(blob)

    const a = document.createElement('a')

    a.href = url

    a.download = row.filename

    a.click()

    URL.revokeObjectURL(url)

  } catch (e: any) {

    ElMessage.error(e.message || '下载失败')

  }

}

async function removeFile(row: any) {

  await ElMessageBox.confirm(`确认删除备份「${row.filename}」？`, '删除确认', { type: 'warning' })

  try {

    await del(`/api/admin/backups/${row.filename}`)

    await load()

  } catch (e: any) {

    ElMessage.error(e.message)

  }

}

function openTarget(row: any) {

  targetForm.value = row

    ? { ...row, password: '' }  // 编辑时口令留空=保留原值

    : { id: null, name: '', protocol: 'local', host: '', port: '', username: '', password: '', remote_path: '', enabled: true }

  targetVisible.value = true

}


async function saveTarget() {

  const f = targetForm.value

  if (!f.name.trim()) return ElMessage.warning('请填写名称')

  const isLocal = f.protocol === 'local'

  if (!isLocal) {

    if (!f.host.trim()) return ElMessage.warning('请填写远端主机')

    if (!f.username.trim()) return ElMessage.warning('请填写登录账号')

    if (!f.password && !f.password_set) return ElMessage.warning('请填写口令')

  }

  const payload: any = {

    name: f.name.trim(), protocol: f.protocol,

    host: isLocal ? '' : f.host.trim(),

    username: isLocal ? '' : f.username.trim(),

    remote_path: (f.remote_path || '').trim(), enabled: f.enabled,

  }

  // 端口留空=用协议默认；非空转数字（本地条目无端口）

  if (!isLocal && f.port !== '' && f.port !== null && f.port !== undefined) payload.port = Number(f.port)

  if (isLocal) payload.port = null

  if (!isLocal && f.password) payload.password = f.password  // 留空不改口令

  try {

    if (f.id) await patch(`/api/admin/backups/targets/${f.id}`, payload)

    else await post('/api/admin/backups/targets', payload)

    ElMessage.success('已保存')

    targetVisible.value = false

    await load()

  } catch (e: any) {

    ElMessage.error(e.message)

  }

}


async function toggleTarget(row: any) {

  try {

    await patch(`/api/admin/backups/targets/${row.id}`, { enabled: !row.enabled })

    await load()

  } catch (e: any) {

    ElMessage.error(e.message)

  }

}


async function removeTarget(row: any) {

  await ElMessageBox.confirm(`确认删除备份目标「${row.name}」？已配置该目标的计划将不再推送。`, '删除确认', { type: 'warning' })

  try {

    await del(`/api/admin/backups/targets/${row.id}`)

    await load()

  } catch (e: any) {

    ElMessage.error(e.message)

  }

}


async function testTarget(row: any) {

  try {

    const res = await post(`/api/admin/backups/targets/${row.id}/test`)

    ElMessage.success(res.message || '连通性测试通过')

    await load()

  } catch (e: any) {

    ElMessage.error(e.message)

  }

}


function openPlan(row: any) {

  // 手动行（isRun：前端虚拟的立即备份行）编辑时转为「手动计划」：无 id，保存后新建 manual 计划

  planForm.value = row && !row.isRun

    ? { ...row }

    : row && row.isRun

      ? { id: null, name: row.name || '立即执行', format: row.format, frequency: 'manual', time: '', weekday: null, month_day: null, keep_last: 10, target_id: row.target_id, enabled: true }

      : { id: null, name: '', format: 'sqlite', frequency: 'monthly', time: '02:00', weekday: null, month_day: 1, keep_last: 10, target_id: null, enabled: true }

  planVisible.value = true

}

async function savePlan() {

  const f = planForm.value

  if (!f.name.trim()) return ElMessage.warning('请填写名称')

  try {

    if (f.id) await patch(`/api/admin/backups/plans/${f.id}`, f)

    else await post('/api/admin/backups/plans', f)

    ElMessage.success('已保存')

    planVisible.value = false

    await load()

  } catch (e: any) {

    ElMessage.error(e.message)

  }

}

async function togglePlan(row: any) {

  try {

    await patch(`/api/admin/backups/plans/${row.id}`, { enabled: !row.enabled })

    await load()

  } catch (e: any) {

    ElMessage.error(e.message)

  }

}

async function removePlan(row: any) {

  // 手动行（isRun，前端虚拟）：删除 = 移除同格式的手动计划（若已保存过）；否则仅提示

  if (row.isRun) {

    const manual = plans.value.find((p: any) => p.frequency === 'manual' && p.format === row.format)

    if (!manual) return ElMessage.info('该手动备份尚未保存为计划，无需删除')

    await ElMessageBox.confirm(`确认删除手动计划「${manual.name}」？`, '删除确认', { type: 'warning' })

    try {

      await del(`/api/admin/backups/plans/${manual.id}`)

      await load()

    } catch (e: any) {

      ElMessage.error(e.message)

    }

    return

  }

  await ElMessageBox.confirm(`确认删除计划「${row.name}」？`, '删除确认', { type: 'warning' })

  try {

    await del(`/api/admin/backups/plans/${row.id}`)

    await load()

  } catch (e: any) {

    ElMessage.error(e.message)

  }

}

</script>

<style scoped>

.row { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; }

.hint { color: #909399; font-size: 12px; margin-top: 6px; }

/* 备份地址：完整显示路径，超宽时折行而不是截断 */

.target-table :deep(.path-text) { display: block; word-break: break-all; line-height: 1.5; }

/* 协议名固定列内单行省略，完整文案走 tooltip */

.target-table :deep(.proto-name) { display: block; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }

/* 操作按钮统一靠右 */

/* 移动端：计划/文件/目标表不强制 720px 最小宽，跟随容器收缩 */
@media (max-width: 768px) {

.plan-table :deep(.el-scrollbar__wrap) { overflow-x: hidden !important; }

.file-table :deep(.el-scrollbar__wrap) { overflow-x: hidden !important; }

.target-table :deep(.el-scrollbar__wrap) { overflow-x: hidden !important; }

.el-dialog { max-width: calc(100vw - 24px) !important; }

}

</style>
