<template>
  <el-card shadow="never" class="module-card">
    <template #header>
      <div class="module-card__head">
        <el-link v-if="titleHref" type="primary" :underline="false" :href="titleHref" target="_blank" rel="noopener">{{ title }}</el-link>
        <b v-else>{{ title }}</b>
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
// titleHref 可选：传了则标题渲染为新窗口打开的官网链接，供需要前往平台的卡片使用。
defineProps<{ title: string; hint?: string; titleHref?: string }>()
</script>

<style scoped>
.module-card { margin-bottom: 14px; }

.module-card__head { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; }

.module-card__hint { color: #909399; font-size: 12px; }
</style>
