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

  // 包边界门禁：workspace 底座包（packages/**）禁止反向依赖应用层 src/——
  // 这是「开源=纯子集」从导出脚本红线升级为依赖图约束的第一步；包需要的
  // 一切要么自带，要么经注入（configureEditor）获得
  {
    files: ['packages/**/*.ts', 'packages/**/*.vue'],
    rules: {
      'no-restricted-imports': [
        'error',
        {
          patterns: [
            {
              regex: '(\.\./)+src/',
              message: '包代码禁止反向依赖应用层 src/（包边界约束：自带或注入，不得直接 import 应用代码）',
            },
          ],
        },
      ],
    },
  },

  // Node 构建脚本（scripts/*.mjs：薄壳构建/registry 发布）用 Node 全局，
  // 其余代码面向浏览器（globals.browser）
  {
    files: ['scripts/**'],
    languageOptions: {
      globals: {
        ...globals.node,
      },
    },
  },

  // 忽略目录
  {
    ignores: ['dist/**', 'node_modules/**', '.venv/**'],
  },
)
