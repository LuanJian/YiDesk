<template>
  <div>
    <!-- 派单路由：直观展示建单后的派单流转顺序与各级命中条件 -->
    <ModuleCard title="派单路由" hint="建单后按以下顺序逐级匹配，命中即指派；全部未命中则按值班分派轮询，值班也无人时全员轮询兜底">
      <el-table :data="dispatchRoutes" size="small" class="dispatch-table">
        <el-table-column prop="step" label="顺序" width="60" />
        <el-table-column prop="name" label="路由环节" min-width="120" />
        <el-table-column prop="match" label="命中条件" min-width="200" />
        <el-table-column prop="action" label="命中后" min-width="200" />
      </el-table>
    </ModuleCard>

    <!-- 分派配置：一名工程师一行，四类规则并列配置 -->
    <ModuleCard title="分派配置" hint="按工程师配置四类规则进行派单，详见派单路由">
      <el-table :data="matrixRows" size="small" class="dispatch-table matrix-table">
        <!-- 列宽按内容定：姓名 4 字、组织 2 个部门（8 字）、分类 3 个分类（12 字），剩余宽度全部给关键词 -->
        <el-table-column label="工程师" fixed="left" width="76">
          <template #default="{ row }"><span class="engineer-name" :title="row.name">{{ row.name }}</span></template>
        </el-table-column>

        <el-table-column label="关键词分派" min-width="200">
          <template #default="{ row }">
            <el-input
              v-model="row.kwText" size="small" placeholder="逗号分隔，如 投屏,投影仪"
              @change="saveEngineerKeywords(row)" />
          </template>
        </el-table-column>

        <!-- 三列标签均为自定义折叠：不足 N 个全显示，超出时第 N 位变成「+M」，不额外预留折叠位 -->
        <!-- 列宽 = 默认显示数的标签宽 + 标签间距 + 下拉框固定开销（8×2 内边距 + 14 箭头 + 4 间距）+ 单元格 16 -->
        <!-- 分类 3×76+2×4+50+16=288；组织 2×76+4+50+16=208（按两个四字部门）；值班 2×52+4+50+16=158 -->
        <el-table-column label="分类分派" width="288">
          <template #default="{ row }">
            <el-select
              v-model="row.categories" multiple size="small" placeholder="选择分类" :disabled="!categories.length"
              style="width: 100%" @change="saveEngineerCategories(row)">
              <template #tag="{ data, deleteTag, selectDisabled }">
                <div v-for="t in foldTags(data, CAT_LIMIT)" :key="t.value" class="el-select__selected-item">
                  <el-tag size="small" :closable="!selectDisabled && !t.isDisabled" disable-transitions @close="deleteTag($event, t)">
                    {{ t.currentLabel }}
                  </el-tag>
                </div>
                <div v-if="data.length > CAT_LIMIT" class="el-select__selected-item">
                  <el-tooltip :content="tagNames(data)" placement="top">
                    <el-tag size="small" type="info" disable-transitions>+{{ data.length - CAT_LIMIT + 1 }}</el-tag>
                  </el-tooltip>
                </div>
              </template>
              <el-option v-for="c in categories" :key="c" :label="c" :value="c" />
            </el-select>
          </template>
        </el-table-column>

        <el-table-column label="组织分派" width="208">
          <template #default="{ row }">
            <el-select
              v-model="row.orgDepts" multiple size="small" placeholder="选择部门" :disabled="!orgDepts.length"
              style="width: 100%" @change="saveEngineerOrg(row)">
              <template #tag="{ data, deleteTag, selectDisabled }">
                <div v-for="t in foldTags(data, ORG_LIMIT)" :key="t.value" class="el-select__selected-item">
                  <el-tag size="small" :closable="!selectDisabled && !t.isDisabled" disable-transitions @close="deleteTag($event, t)">
                    {{ t.currentLabel }}
                  </el-tag>
                </div>
                <div v-if="data.length > ORG_LIMIT" class="el-select__selected-item">
                  <el-tooltip :content="tagNames(data)" placement="top">
                    <el-tag size="small" type="info" disable-transitions>+{{ data.length - ORG_LIMIT + 1 }}</el-tag>
                  </el-tooltip>
                </div>
              </template>
              <el-option v-for="d in orgDepts" :key="d" :label="d" :value="d" />
            </el-select>
          </template>
        </el-table-column>

        <el-table-column label="值班分派" width="158">
          <template #default="{ row }">
            <el-select
              v-model="row.dutyWeeks" multiple size="small" placeholder="选择值班日" style="width: 100%"
              @change="saveEngineerDuty(row)">
              <template #tag="{ data, deleteTag, selectDisabled }">
                <div v-for="t in foldTags(data, DUTY_LIMIT)" :key="t.value" class="el-select__selected-item">
                  <el-tag size="small" :closable="!selectDisabled && !t.isDisabled" disable-transitions @close="deleteTag($event, t)">
                    {{ t.currentLabel }}
                  </el-tag>
                </div>
                <div v-if="data.length > DUTY_LIMIT" class="el-select__selected-item">
                  <el-tooltip :content="tagNames(data)" placement="top">
                    <el-tag size="small" type="info" disable-transitions>+{{ data.length - DUTY_LIMIT + 1 }}</el-tag>
                  </el-tooltip>
                </div>
              </template>
              <el-option v-for="(l, i) in WEEK_LABELS" :key="i" :label="l" :value="i" />
            </el-select>
          </template>
        </el-table-column>
      </el-table>
    </ModuleCard>
  </div>
</template>

<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { ElMessage } from 'element-plus'
import ModuleCard from '@/components/ModuleCard.vue'
import { get, patch, post, put, del } from '@/api/http'

const WEEK_LABELS = ['周一', '周二', '周三', '周四', '周五', '周六', '周日']

// 标签展示上限：不超过上限时全部平铺，超过时最后一个位置变成「+N」。
// 分类 3 个（4 个及以上的第 3 位显示 +N）、组织 2 个、值班 2 个。
const CAT_LIMIT = 3
const ORG_LIMIT = 2
const DUTY_LIMIT = 2

// 未超出时原样返回；超出时只保留前 limit-1 个，腾出最后一个位置给「+N」
function foldTags(data: any[], limit: number): any[] {
  return data.length > limit ? data.slice(0, limit - 1) : data
}

// 折叠标签的悬浮提示：列出全部已选项
function tagNames(data: any[]): string {
  return data.map((d) => d.currentLabel).join('、')
}

const info = ref<any>({})
const categories = ref<string[]>([])
const engineers = ref<any[]>([])
const dispatchRules = ref<any[]>([])
const dutyRules = ref<any[]>([])
const keywordRules = ref<any[]>([])
const deptRoutes = ref<any[]>([])
const orgDepts = ref<string[]>([])

// 派单路由：建单后的派单流转顺序，与后端 pick_assignee / match_keyword_rule 链路一致
const dispatchRoutes = [
  { step: '1', name: '关键词分派', match: '工单标题/描述命中关键词', action: '直派规则指定的工程师，优先于其他规则' },
  { step: '2', name: '分类分派', match: '工单分类命中某工程师负责的分类', action: '在该分类的工程师池内轮询（当班者优先）' },
  { step: '3', name: '组织分派', match: '提单部门命中部门路由', action: '派给该部门配置的工程师池（优先于分类分派）' },
  { step: '4', name: '值班分派', match: '以上规则均未命中', action: '按当日值班工程师轮询' },
  { step: '5', name: '全员兜底', match: '以上规则与值班均无人可派', action: '在全体在职工程师间按顺序轮询，确保每单都有归属' },
]

// ---- 分派配置矩阵：一名工程师一行，聚合四类规则 ----
const matrixRows = ref<any[]>([])

function buildMatrix() {
  const byId = new Map<number, any>()
  for (const e of engineers.value) {
    if (e.is_active === false) continue
    byId.set(e.id, { id: e.id, name: e.name || e.username, kwText: '', categories: [], orgDepts: [], dutyWeeks: [] })
  }
  const ensure = (id: number) => {
    if (!byId.has(id)) byId.set(id, { id, name: `用户 #${id}`, kwText: '', categories: [], orgDepts: [], dutyWeeks: [] })
    return byId.get(id)
  }

  // 分类：DispatchRule(category → engineer_ids)
  for (const r of dispatchRules.value) {
    for (const id of r.engineer_ids || []) ensure(id).categories.push(r.category)
  }
  // 组织：DeptRoute(department → engineer_ids)
  for (const r of deptRoutes.value) {
    for (const id of r.engineer_ids || []) {
      const row = ensure(id)
      if (!row.orgDepts.includes(r.department)) row.orgDepts.push(r.department)
    }
  }
  // 值班：DutyRule(weekday → engineer_ids)
  for (const r of dutyRules.value) {
    for (const id of r.engineer_ids || []) {
      const row = ensure(id)
      if (!row.dutyWeeks.includes(r.weekday)) row.dutyWeeks.push(r.weekday)
    }
  }
  // 关键词：仅直派该工程师的规则，多条合并展示
  for (const r of keywordRules.value) {
    if (!r.target_engineer_id) continue
    const row = ensure(r.target_engineer_id)
    const kws = (r.keywords || []).join(',')
    row.kwText = row.kwText ? `${row.kwText},${kws}` : kws
  }
  matrixRows.value = [...byId.values()].sort((a, b) => a.id - b.id)
}

async function loadKeyword() {
  try {
    keywordRules.value = (await get('/api/admin/dispatch-v2/keyword-rules')).items.map((r: any) => ({
      ...r, keywords_text: (r.keywords || []).join(','), action_type: r.target_engineer_id ? 'engineer' : 'category',
    }))
  } catch (e: any) { ElMessage.error(e.message) }
}

async function loadDeptRoute() {
  try { deptRoutes.value = (await get('/api/admin/dispatch-v2/dept-routes')).items } catch (e: any) { ElMessage.error(e.message) }
  try { orgDepts.value = (await get('/api/org-tags')).depts || [] } catch { /* 部门字典失败不阻塞 */ }
}

async function loadDispatch() {
  try { dispatchRules.value = (await get('/api/admin/dispatch-rules')).items } catch (e: any) { ElMessage.error(e.message) }
}

async function loadDuty() {
  try {
    const items = (await get('/api/admin/duty-rules')).items
    dutyRules.value = items.length
      ? items
      : WEEK_LABELS.map((l, i) => ({ weekday: i, weekday_label: l, engineer_ids: [] }))
  } catch (e: any) { ElMessage.error(e.message) }
}

// ---- A2 关键词分派：每人一条「关键词直派该工程师」规则，空则删除 ----
async function saveEngineerKeywords(row: any) {
  const kws = String(row.kwText || '').split(/[,，]/).map((s: string) => s.trim()).filter(Boolean)
  const mine = keywordRules.value.filter((r) => r.target_engineer_id === row.id)
  try {
    if (!kws.length) {
      for (const r of mine) await del(`/api/admin/dispatch-v2/keyword-rules/${r.id}`)
    } else {
      const body = { name: `${row.name}-关键词直派`, keywords: kws, target_engineer_id: row.id, target_category: null, priority: 100, enabled: true, note: '' }
      if (mine.length) {
        await patch(`/api/admin/dispatch-v2/keyword-rules/${mine[0].id}`, body)
        for (const extra of mine.slice(1)) await del(`/api/admin/dispatch-v2/keyword-rules/${extra.id}`)
      } else {
        await post('/api/admin/dispatch-v2/keyword-rules', body)
      }
    }
    ElMessage.success(`${row.name} 的关键词分派已保存`)
    await loadKeyword()
    buildMatrix()
  } catch (e: any) { ElMessage.error(e.message); await loadKeyword(); buildMatrix() }
}

// ---- A3 分类分派 ----
async function saveEngineerCategories(row: any) {
  try {
    await put('/api/admin/dispatch-v2/category-rules', { engineer_id: row.id, categories: row.categories })
    ElMessage.success(`${row.name} 的分类分派已保存`)
    await loadDispatch()
    buildMatrix()
  } catch (e: any) { ElMessage.error(e.message); await loadDispatch(); buildMatrix() }
}

// ---- A4 组织分派：按部门增删该工程师，部门池空则删路由 ----
async function saveEngineerOrg(row: any) {
  const picked: string[] = row.orgDepts
  try {
    const routed = new Set<string>()
    for (const r of deptRoutes.value) {
      routed.add(r.department)
      const ids: number[] = r.engineer_ids || []
      const has = ids.includes(row.id)
      const want = picked.includes(r.department)
      if (want && !has) {
        await patch(`/api/admin/dispatch-v2/dept-routes/${r.id}`, { department: r.department, engineer_ids: [...ids, row.id], enabled: r.enabled })
      } else if (!want && has) {
        const rest = ids.filter((i) => i !== row.id)
        if (rest.length) await patch(`/api/admin/dispatch-v2/dept-routes/${r.id}`, { department: r.department, engineer_ids: rest, enabled: r.enabled })
        else await del(`/api/admin/dispatch-v2/dept-routes/${r.id}`)
      }
    }
    // 勾选的部门若还没有路由，为该部门新建一条（仅含该工程师）
    for (const dept of picked) {
      if (!routed.has(dept)) {
        await post('/api/admin/dispatch-v2/dept-routes', { department: dept, engineer_ids: [row.id], enabled: true })
      }
    }
    ElMessage.success(`${row.name} 的组织分派已保存`)
    await loadDeptRoute()
    buildMatrix()
  } catch (e: any) { ElMessage.error(e.message); await loadDeptRoute(); buildMatrix() }
}

// ---- A5 值班分派：逐日同步该工程师是否在值班名单 ----
async function saveEngineerDuty(row: any) {
  try {
    for (const r of dutyRules.value) {
      const ids: number[] = r.engineer_ids || []
      const has = ids.includes(row.id)
      const want = row.dutyWeeks.includes(r.weekday)
      if (want === has) continue
      const next = want ? [...ids, row.id] : ids.filter((i) => i !== row.id)
      await put('/api/admin/duty-rules', { weekday: r.weekday, engineer_ids: next })
    }
    ElMessage.success(`${row.name} 的值班分派已保存`)
    await loadDuty()
    buildMatrix()
  } catch (e: any) { ElMessage.error(e.message); await loadDuty(); buildMatrix() }
}

onMounted(async () => {
  try { info.value = await get('/api/admin/info'); categories.value = info.value.categories || [] } catch { /* ignore */ }
  try { engineers.value = (await get('/api/users?role=engineer')).items } catch { /* ignore */ }
  await loadDispatch()
  await loadDuty()
  await loadKeyword()
  await loadDeptRoute()
  buildMatrix()
})
</script>

<style scoped>
.muted { font-size: inherit; } /* 颜色走全局 .muted；字号跟随所在单元格，不套全局 12px */

.matrix-table :deep(.el-table__cell) { vertical-align: middle; }
/* 姓名列按 4 字定宽，超出省略（完整姓名看 title 提示） */
.matrix-table .engineer-name { display: block; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
/* 多选下拉收起后只显示若干项，其余以「+N」展示：标签强制单行、不压缩，超宽由列宽保证 */
.matrix-table :deep(.el-select__selection) { flex-wrap: nowrap; overflow: hidden; }
.matrix-table :deep(.el-select__selected-item) { flex-shrink: 0; max-width: 100%; overflow: hidden; }
.matrix-table :deep(.el-select__wrapper) { min-height: 24px; }
.matrix-table :deep(.el-tag) { flex-shrink: 0; max-width: 100%; }
.matrix-table :deep(.el-tag .el-tag__content) { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }

/* 移动端：派单编辑表不强制 720px 最小宽，跟随容器收缩；列内控件自适应 */
@media (max-width: 768px) {
  .dispatch-table :deep(.el-scrollbar__wrap) { overflow-x: hidden !important; }
  .dispatch-table :deep(.el-table-cell) { word-break: break-word; }
}
</style>
