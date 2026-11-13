/**
 * 应用侧 → 编辑器底座包（@zhishu/editor）的装配点（DI 缝）。
 * main.ts 在挂载应用前 import 本文件：包内 api 模块的 HTTP/fetch 客户端
 * 是应用域职责（认证拦截、401 跳转、SSE 包装），经此注入。
 */
import request from './api/request'
import { fetchWithAuth } from './api/request'
import { useWatermark } from './composables/useWatermark'
import CollaboratorSelector from './components/collab/CollaboratorSelector.vue'
import { configureEditorHttp, configureEditorFetch, configureEditorWatermark, configureEditorComponents } from '@zhishu/editor'

configureEditorHttp(request)
configureEditorFetch(fetchWithAuth)

// 水印文字由应用登录态拉取（auth 域），编辑器包内只消费展示
const wm = useWatermark()
configureEditorWatermark({ text: wm.watermarkText, visible: wm.watermarkVisible, setVisible: wm.setWatermarkVisible })

// 协同域选人对话框留在应用侧（依赖 document/collab 域 api），经注册表注入审阅面板
configureEditorComponents({ CollaboratorSelector })
