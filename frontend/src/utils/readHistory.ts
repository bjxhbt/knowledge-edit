import request from '../api/request'

/** 阅读历史记录项 */
export interface ReadHistoryItem {
  id: string
  title: string
  tab_category: string
  time: string // ISO 时间戳
}

interface RawHistoryItem {
  id: string
  article_title: string
  tab_category: string
  accessed_at: string
}

/** 获取阅读历史列表（按时间倒序） */
export async function getReadHistory(limit = 20): Promise<ReadHistoryItem[]> {
  try {
    const res = await request.get<RawHistoryItem[]>('/read-history', { params: { limit } })
    return ((res.data as RawHistoryItem[]) || []).map(item => ({
      id: item.id,
      title: item.article_title,
      tab_category: item.tab_category,
      time: item.accessed_at,
    }))
  } catch {
    return []
  }
}

/** 记录一次阅读 */
export async function addReadHistory(item: Omit<ReadHistoryItem, 'time'>): Promise<void> {
  try {
    await request.post('/read-history', {
      article_id: item.id,
      article_title: item.title,
      tab_category: item.tab_category,
    })
  } catch {
    /* 记录失败不影响主流程 */
  }
}

/** 清空阅读历史 */
export async function clearReadHistory(): Promise<void> {
  try {
    await request.delete('/read-history')
  } catch {
    /* 清空失败不影响主流程 */
  }
}
