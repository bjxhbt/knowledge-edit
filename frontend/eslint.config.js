import js from '@eslint/js'
import tseslint from 'typescript-eslint'
import pluginVue from 'eslint-plugin-vue'
import prettierConfig from 'eslint-config-prettier'
import globals from 'globals'

export default tseslint.config(
  // 基础 JS 推荐规则
  js.configs.recommended,
  // TypeScript 推荐规则
  ...tseslint.configs.recommended,
  // Vue 推荐规则
  ...pluginVue.configs['flat/recommended'],
  // Prettier — 关闭所有与格式化冲突的 ESLint 规则
  prettierConfig,

  // 浏览器全局变量声明（适用于所有文件）
  {
    languageOptions: {
      globals: {
        ...globals.browser,
      },
    },
  },

  // Vue 文件使用 TypeScript parser
  {
    files: ['*.vue', '**/*.vue'],
    languageOptions: {
      parserOptions: {
        parser: tseslint.parser,
      },
    },
  },

  // 全局规则覆盖
  {
    rules: {
      // TS
      '@typescript-eslint/no-unused-vars': ['warn', { argsIgnorePattern: '^_' }],
      '@typescript-eslint/no-explicit-any': 'warn',
      '@typescript-eslint/no-empty-object-type': 'off',
      // Vue
      'vue/multi-word-component-names': 'off',
      'vue/no-v-html': 'off',
      'vue/attributes-order': 'off',
      // 其他
      'no-irregular-whitespace': 'off',
    },
  },

  // 忽略目录
  {
    ignores: ['dist/**', 'node_modules/**', '.venv/**'],
  },
)
