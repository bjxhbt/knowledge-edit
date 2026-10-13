import { ref } from 'vue'
import { getWatermark } from '../api/modules/auth'
import { isEmbedPath } from '../config/embed'

/**
 * 动态水印 composable：启动调一次 GET /auth/watermark，全局缓存水印文字。
 * 多个 WatermarkOverlay 实例共享同一缓存（模块级 ref + loaded 标记）。
 *
 * 嵌入页不请求：水印文字来自平台登录会话，嵌入页外部访客必然 401
 * （共享实例 401 会清残留登录态），且嵌入页本无水印可言。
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

export function useWatermark() {
  if (!_loaded) {
    if (isEmbedPath()) {
      return { watermarkText, watermarkVisible, setWatermarkVisible }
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
  return { watermarkText, watermarkVisible, setWatermarkVisible }
}
