/** 桥内序列化的 Univer mutation 条目（进 Y.Array 的元素形态） */
export interface BridgeMutation {
  /** 幂等去重用 uuid（crypto.randomUUID） */
  id: string
  /** Univer mutation id，如 'sheet.mutation.set-range-values' */
  mutationId: string
  /** mutation params（JSON 可序列化，进桥前已校验） */
  params: Record<string, unknown>
  /** 本地产生时间戳（ms），调试用 */
  ts: number
}

/** Yjs 数据结构名（与规格 §5.1 对齐，勿改） */
export const MUTATIONS_ARRAY_NAME = 'univer-mutations'
export const SNAPSHOT_MAP_NAME = 'univer-snapshot-meta'
