<template>
  <el-card shadow="never" class="module-card">
    <template #header>
      <div class="module-card__head">
        <b>{{ title }}</b>
        <span v-if="hint" class="module-card__hint">{{ hint }}</span>
        <slot name="actions" />
      </div>
    </template>
    <slot />
  </el-card>
</template>

<script setup lang="ts">
// 设置页各功能模块的统一外框：标题在卡片头部，说明与操作按钮紧跟标题（窄屏自动换行）。
// 此前同一版式在智能分派 / 数据备份 / 消息推送里各写一套（.block + .row / .card-head），统一收口到这里。
defineProps<{ title: string; hint?: string }>()
</script>

<style scoped>
.module-card { margin-bottom: 14px; }

.module-card__head { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; }

.module-card__hint { color: #909399; font-size: 12px; }
</style>
