import js from '@eslint/js'
import tseslint from 'typescript-eslint'
import vue from 'eslint-plugin-vue'

export default [
  js.configs.recommended,
  ...tseslint.configs.recommended,
  ...vue.configs['flat/recommended'],
  {
    files: ['**/*.{ts,vue}'],
    languageOptions: {
      parserOptions: {
        parser: tseslint.parser,
        ecmaVersion: 'latest',
        sourceType: 'module',
        extraFileExtensions: ['.vue'],
      },
    },
    rules: {
      // Vue 组合式 API + setup 语法糖的常见误报放宽
      'vue/multi-word-component-names': 'off',
      'vue/no-mutating-props': 'warn',
      'vue/no-unused-components': 'warn',
      // 项目风格：允许 console（前端无 Node 运行时，调试日志常用）
      'no-console': 'off',
      '@typescript-eslint/no-explicit-any': 'off',
      '@typescript-eslint/no-unused-vars': ['warn', { argsIgnorePattern: '^_', varsIgnorePattern: '^_' }],
      // 模板格式化规则：存量代码已按现有风格书写，关闭避免 6000+ 条无意义告警
      'vue/max-attributes-per-line': 'off',
      'vue/multiline-html-element-content-newline': 'off',
      'vue/singleline-html-element-content-newline': 'off',
      'vue/html-indent': 'off',
      'vue/html-closing-bracket-newline': 'off',
      'vue/attributes-order': 'off',
    },
  },
  {
    files: ['**/QrTagView.vue'],
    rules: {
      // 打印用 HTML 模板里 `<\/script>` 是防 `</script>` 提前闭合脚本块的有意转义
      'no-useless-escape': 'off',
    },
  },
  {
    files: ['**/BackupSettings.vue'],
    rules: {
      // `confirm` 与浏览器全局同名，被 el-messagebox 解构后在 577/642 行实际使用，非死代码
      '@typescript-eslint/no-unused-vars': 'off',
    },
  },
  {
    ignores: ['dist/', 'node_modules/', '*.config.ts'],
  },
]
