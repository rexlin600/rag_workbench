import js from '@eslint/js'
import vueTsConfig from '@vue/eslint-config-typescript'
import vuePlugin from 'eslint-plugin-vue'
import tsPlugin from 'typescript-eslint'

export default [
  // 忽略文件
  {
    ignores: ['dist', 'node_modules', '*.config.js', '*.config.ts', '*.config.mjs'],
  },
  // JavaScript 推荐配置
  js.configs.recommended,
  // TypeScript 配置
  ...tsPlugin.configs.recommended,
  // Vue 配置
  ...vuePlugin.configs['flat/essential'],
  // Vue TypeScript 配置
  ...vueTsConfig(),
  // 自定义规则
  {
    rules: {
      'vue/multi-word-component-names': 'off',
      '@typescript-eslint/no-explicit-any': 'warn',
      '@typescript-eslint/no-unused-vars': ['warn', {
        argsIgnorePattern: '^_',
        caughtErrorsIgnorePattern: '^_'
      }],
      'no-useless-escape': 'warn',
      'no-case-declarations': 'warn',
      'vue/require-toggle-inside-transition': 'warn',
    },
  },
]

