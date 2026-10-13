/**
 * 嵌入页保存守卫：回传去重（内容基线比对）+ 在途合并。
 *
 * 供两个开放 API 嵌入页（EmbedEditorPage / EmbedSheetPage）共用。约束的是用户
 * 主动保存对来源系统的回调：内容没变就不该反复推给对方，连续点击/快捷键也不该
 * 打出多个并发请求。规则：
 * - 打开文档时的内容即初始基线：此后内容与基线一致（没有任何改动，或改动后又
 *   改回原样）时保存不回传，由页面提示「内容无改动」；
 * - 基线只在回传成功时推进，且推进到「本次请求携带的内容」而非响应时刻的实时
 *   内容——在途期间的新编辑仍算未保存，保存完成后可再次保存回传；
 * - 回传失败不推进基线：再保存会重新回传（重试语义）；
 * - 一次保存请求在途期间忽略后续触发（连续点击/快捷键只生效一次），由页面提示
 *   「正在保存中」。
 * 静默自动暂存（notify=false）不回传也不推进基线，但同样受在途合并与无改动跳过
 * 约束，避免把没变过的内容重复落库。
 */
export function useEmbedSaveGuard(getContentKey: () => string) {
  /** 最近一次成功回传的内容指纹；initBaseline 前为空串，此时任何内容都算有改动 */
  let baseline = ''
  /** 在途请求出发时的内容指纹：成功后以此推进基线，而非响应时的实时内容 */
  let sentKey = ''
  let inFlight = false

  /** 会话内容就绪（文档打开）时定格初始基线：此后无改动的保存不回传 */
  function initBaseline() {
    baseline = getContentKey()
  }

  /** 当前内容与最近一次成功回传一致（无改动，可跳过回传） */
  function isUnchanged() {
    return getContentKey() === baseline
  }

  /** 进入保存：在途时返回 false（调用方提示「正在保存中」），否则快照本次携带的内容 */
  function begin(): boolean {
    if (inFlight) return false
    inFlight = true
    sentKey = getContentKey()
    return true
  }

  /** 保存结束。仅 success=true（回传成功）时把基线推进到本次请求携带的内容 */
  function end(success: boolean) {
    if (success) baseline = sentKey
    inFlight = false
  }

  return { initBaseline, isUnchanged, begin, end }
}
