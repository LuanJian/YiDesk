<template>
  <el-card shadow="never" class="module-card">
    <template #header>
      <div class="module-card__head">
        <b v-if="!titleHref">{{ title }}</b>
        <el-link v-else type="primary" :underline="false" :href="titleHref" target="_blank" rel="noopener">{{ title }}</el-link>
        <span v-if="hint" class="module-card__hint">{{ hint }}</span>
        <!-- 操作按钮组恒靠右：说明文字再长也只在本行内换行，不会把按钮挤到文字结尾处 -->
        <div v-if="$slots.actions" class="module-card__actions">
          <slot name="actions" />
        </div>
      </div>
    </template>
    <slot />
  </el-card>
</template>

<script setup lang="ts">
// 设置页各功能模块的统一外框：标题在卡片头部左侧，操作按钮靠右，说明文字在两者之间（窄屏自动换行）。
// 此前同一版式在智能分派 / 数据备份 / 消息推送里各写一套（.block + .row / .card-head），统一收口到这里。
// titleHref 可选：传了则标题渲染为新窗口打开的官网链接，供需要前往平台的卡片使用。
defineProps<{ title: string; hint?: string; titleHref?: string }>()
</script>

<style scoped>
.module-card { margin-bottom: 14px; }

/* 标题与说明靠左、操作组靠右：hint 用 flex:1 吃掉中间剩余空间，把 actions 推到最右 */
.module-card__head { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; }

.module-card__hint { color: #909399; font-size: 12px; flex: 1; min-width: 0; }

/* 无 hint 时（只有标题 + 按钮）也要把按钮顶到右边 */
.module-card__head > b, .module-card__head > .el-link { flex-shrink: 0; }

.module-card__actions { display: flex; gap: 8px; align-items: center; flex-shrink: 0; margin-left: auto; }
</style>
