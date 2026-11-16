import { ref } from 'vue'
import { getWatermark } from '../api/modules/auth'
import { isEmbedPath } from '../config/embed'
import { STORAGE_KEYS } from '../config/storage'

/**
 * 动态水印 composable：首次调用时拉一次 GET /auth/watermark，全局缓存水印文字。
 * 多个 WatermarkOverlay 实例共享同一缓存（模块级 ref + loaded 标记）。
 *
 * 两类路径不请求（水印文字来自平台登录会话，无会话必 401）：
 * - 嵌入页：外部访客无账号体系，401 还会清残留登录态，且嵌入页本无水印可言；
 * - 匿名态（登录页/注册前）：启动装配（editorBootstrap）会先调到本函数，此时
 *   无 token 不打请求。SPA 会话内登录成功后的补拉由路由 afterEach 兜底（见
 *   loadWatermarkOnce）。
 */
const watermarkText = ref('')
let _loaded = false

const WATERMARK_VISIBLE_KEY = 'gov-editor-watermark-visible'

/** 水印可见性（模块级共享）：工具栏「水印」加/去开关的落点，本地记忆。 */
const watermarkVisible = ref(localStorage.getItem(WATERMARK_VISIBLE_KEY) !== '0')

function setWatermarkVisible(visible: boolean) {
  watermarkVisible.value = visible
  try {
    localStorage.setItem(WATERMARK_VISIBLE_KEY, visible ? '1' : '0')
  } catch {
    /* 隐私模式等存储失败不阻断 */
  }
}

/** 惰性加载一次水印文字（幂等）：有 token 才拉，失败允许下次再试。
 *  两个触发点：启动装配（useWatermark 首调）与路由收尾（登录 SPA 进入后补拉——
 *  登录页启动时匿名跳过，会话内没有任何消费方会再次调用本函数，靠 afterEach
 *  兜住「登录前跳过、登录后补拉」的时序）。 */
export function loadWatermarkOnce() {
  if (_loaded || isEmbedPath()) {
    return
  }
  if (!localStorage.getItem(STORAGE_KEYS.token)) {
    return
  }
  _loaded = true
  getWatermark()
    .then(res => {
      watermarkText.value = res.data?.text || ''
    })
    .catch(() => {
      _loaded = false // 失败则允许下次重试
    })
}

export function useWatermark() {
  loadWatermarkOnce()
  return { watermarkText, watermarkVisible, setWatermarkVisible }
}
