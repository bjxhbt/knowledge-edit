import { cjkNumber } from './cjkNumber'
import type { FormatStyleRules } from '../../../api/modules/formatTemplate'

export interface HeadingNum {
  level: 2 | 3 | 4 | 5
  num: string
}

/** 编号格式类型 */
export type NumberingFormat = 'none' | 'cjk-comma' | 'cjk-paren' | 'arabic-period' | 'arabic-paren' | 'zh-chapter' | 'zh-article'

/** 各标题级别的编号格式配置 */
export type NumberingConfig = Partial<Record<2 | 3 | 4 | 5, NumberingFormat>>

/** 默认编号格式（GB/T 9704-2012） */
export const DEFAULT_NUMBERING: NumberingConfig = {
  2: 'cjk-comma',
  3: 'cjk-paren',
  4: 'arabic-period',
  5: 'arabic-paren',
}

/**
 * 从格式模板规则推导 h2-h5 编号格式（缺省/空值回落 GB/T 默认）。
 * 这是标题编号的唯一事实源：大纲（OutlinePanel）、编辑器正文 CSS 计数器、
 * 导出/复制拼号（getNumberedHtml）、打印计数样式（printUtils）四个表面
 * 统一走这一份推导——此前正文与打印各自硬编码 GB/T，模板里选「无编号」
 * 只有大纲响应，正文/导出/打印编号纹丝不动。
 */
export function numberingConfigFromRules(rules?: FormatStyleRules | null): NumberingConfig {
  const fmt = (level: 2 | 3 | 4 | 5) => (rules?.[`h${level}` as keyof FormatStyleRules] as { numbering?: string } | undefined)?.numbering || DEFAULT_NUMBERING[level] || 'none'
  return { 2: fmt(2), 3: fmt(3), 4: fmt(4), 5: fmt(5) } as NumberingConfig
}

/** 编号格式 → CSS counter 的 content 表达式（编辑器正文与打印共用同一映射）。
 *  返回 'none' 表示不显示编号（CSS content: none）。 */
export function numberingContentCss(format: NumberingFormat, counter: string): string {
  switch (format) {
    case 'cjk-comma':
      return `counter(${counter}, cjk-ideographic) "、"`
    case 'cjk-paren':
      return `"（" counter(${counter}, cjk-ideographic) "）"`
    case 'arabic-period':
      return `counter(${counter}) "."`
    case 'arabic-paren':
      return `"（" counter(${counter}) "）"`
    case 'zh-chapter':
      return `"第" counter(${counter}, cjk-ideographic) "章　"`
    case 'zh-article':
      return `"第" counter(${counter}, cjk-ideographic) "条　"`
    default:
      return 'none'
  }
}

/** 根据 FORMAT 类型生成编辑器/打印用的 CSS 类名后缀（num-h2-none 等）。 */
export function numberingClassSuffix(level: 2 | 3 | 4 | 5, config: NumberingConfig): string {
  return `num-h${level}-${config[level] ?? DEFAULT_NUMBERING[level] ?? 'none'}`
}

/** 根据格式和序号生成编号字符串 */
export function formatNumber(format: NumberingFormat, n: number): string {
  switch (format) {
    case 'none':
      return ''
    case 'cjk-comma':
      return `${cjkNumber(n)}、`
    case 'cjk-paren':
      return `（${cjkNumber(n)}）`
    case 'zh-chapter':
      return `第${cjkNumber(n)}章　`
    case 'zh-article':
      return `第${cjkNumber(n)}条　`
    case 'arabic-period':
      return `${n}.`
    case 'arabic-paren':
      return `（${n}）`
    default:
      return ''
  }
}

/**
 * Compute heading numbering using a configurable format map.
 * Returns a Map<h2-h5 element, numbering string>.
 */
export function computeHeadingNumbering(container: HTMLElement, mode: 'restart' | 'continue', config?: NumberingConfig): Map<Element, HeadingNum> {
  const result = new Map<Element, HeadingNum>()
  const headings = container.querySelectorAll('h2, h3, h4, h5')
  const restart = mode !== 'continue'

  let h2 = 0,
    h3 = 0,
    h4 = 0,
    h5 = 0

  headings.forEach(el => {
    const tag = el.tagName.toLowerCase()
    const level = Number(tag[1]) as 2 | 3 | 4 | 5
    const fmt: NumberingFormat = config?.[level] ?? DEFAULT_NUMBERING[level] ?? 'none'

    if (level === 2) {
      h2++
      if (restart) {
        h3 = 0
        h4 = 0
        h5 = 0
      }
    } else if (level === 3) {
      h3++
      if (restart) {
        h4 = 0
        h5 = 0
      }
    } else if (level === 4) {
      h4++
      if (restart) {
        h5 = 0
      }
    } else if (level === 5) {
      h5++
    }

    const num = formatNumber(fmt, level === 2 ? h2 : level === 3 ? h3 : level === 4 ? h4 : h5)
    result.set(el, { level, num })
  })

  return result
}
