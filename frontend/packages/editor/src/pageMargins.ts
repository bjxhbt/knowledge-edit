export interface PageMargins {
  top: number
  right: number
  bottom: number
  left: number
}

// WPS/Word 新建文档默认：上下 2.54cm、左右 3.17cm（全局默认；general 文体组同值）
export const DEFAULT_MARGINS: PageMargins = { top: 25.4, right: 31.7, bottom: 25.4, left: 31.7 }

// GB/T 9704-2012 公文版式：上37mm 右26mm 下35mm 左28mm（公文文体预设用，非全局默认）
export const GB_T_MARGINS: PageMargins = { top: 37, right: 26, bottom: 35, left: 28 }

// 通用商务文稿（general 文体组默认）：与全局默认同值（历史导出保留，避免改动调用方）
export const GENERAL_MARGINS: PageMargins = { ...DEFAULT_MARGINS }
