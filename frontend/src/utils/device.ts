// 全局断点 768px，与 global.css 的移动端媒体查询一致。
// 仅在组件挂载时求值一次；需要随窗口尺寸联动（侧栏折叠、布局切换）的页面仍用 ref(window.innerWidth < 768)。
export const isMobile = typeof window !== 'undefined' && window.matchMedia('(max-width: 768px)').matches
