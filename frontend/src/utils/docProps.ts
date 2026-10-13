/**
 * 文档属性面板的兜底字段推导。
 *
 * 文档 metadata 里混有大量系统内部键（版式、协同、开放 API 标记等）：
 * 元数据没有 _schema 时，面板按此规则把「用户可见的属性键」还原成表单
 * 字段。内部键与非原始值一律不渲染——历史上 openapi_source（对象）曾以
 * `[object Object]` 形态漏到属性面板给用户看。
 */

/** 系统内部键：永不作为用户属性展示 */
const INTERNAL_METADATA_KEYS = new Set(['_schema', 'format_rules', 'format_template_id', 'numbering_mode', 'page_margins', 'page_layout', 'doc_title', 'openapi_source'])

/** 已知用户属性键的中文标签（兜底展示时不裸露英文键名） */
const PROP_FIELD_LABELS: Record<string, string> = {
  recipient: '主送机关',
  sender: '发文机关',
  date: '发文日期',
  key_points: '内容要点',
}

export interface DerivedPropField {
  name: string
  label: string
  type: 'string' | 'textarea' | 'date'
}

/** 过滤属性字段：内部键、下划线约定键一律剔除。
 *  _schema 是历史快照——曾从被污染的兜底字段序列化而来（如 openapi_source），
 *  解析后必须消毒，否则每次加载都会把垃圾字段渲染回界面。 */
export function sanitizePropFields<T extends { name: string }>(fields: T[]): T[] {
  return fields.filter(field => !INTERNAL_METADATA_KEYS.has(field.name) && !field.name.startsWith('_'))
}

export function derivePropFieldsFromMetadata(meta: Record<string, unknown>): DerivedPropField[] {
  const fields: DerivedPropField[] = []
  for (const key of Object.keys(meta)) {
    // 下划线前缀是系统内部约定（_schema/_title/_collab_* 等）
    if (INTERNAL_METADATA_KEYS.has(key) || key.startsWith('_')) continue
    const value = meta[key]
    // 只渲染原始值：对象/数组是内部结构，字符串化只会得到 [object Object]
    if (!['string', 'number', 'boolean'].includes(typeof value)) continue
    fields.push({
      name: key,
      label: PROP_FIELD_LABELS[key] ?? key,
      type: key === 'date' ? 'date' : 'string',
    })
  }
  return fields
}
