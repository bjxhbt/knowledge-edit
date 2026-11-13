/**
 * 编辑器运行时注入态：水印文字/可见性（应用域 auth 拉取，包内只消费）、
 * 宿主组件注册表（协同域选人对话框等留在应用侧的组件经此注入）。
 * 全部可缺省——缺省时水印不显示、注册组件不渲染。
 */
import { ref, type Component, type Ref } from 'vue'

const _fallbackText = ref('')
const _fallbackVisible = ref(true)

let _watermark: { text: Ref<string>; visible: Ref<boolean>; setVisible: (v: boolean) => void } | null = null

export function configureEditorWatermark(state: {
  text: Ref<string>
  visible: Ref<boolean>
  setVisible: (v: boolean) => void
}): void {
  _watermark = state
}

/** 包内消费的水印态（应用未注入时为空文本/可见开关缺省开） */
export function useEditorWatermark(): {
  watermarkText: Ref<string>
  watermarkVisible: Ref<boolean>
  setWatermarkVisible: (v: boolean) => void
} {
  if (_watermark) {
    return { watermarkText: _watermark.text, watermarkVisible: _watermark.visible, setWatermarkVisible: _watermark.setVisible }
  }
  return { watermarkText: _fallbackText, watermarkVisible: _fallbackVisible, setWatermarkVisible: v => { _fallbackVisible.value = v } }
}

// 当前用户（登录态在应用域，包内消费只读 id/displayName）
let _currentUser: (() => { id?: string; displayName?: string } | null) | null = null

export function configureEditorCurrentUser(fn: () => { id?: string; displayName?: string } | null): void {
  _currentUser = fn
}

export function editorCurrentUser(): { id?: string; displayName?: string } | null {
  return _currentUser ? _currentUser() : null
}

const _components: Record<string, Component> = {}

export function configureEditorComponents(components: Record<string, Component>): void {
  Object.assign(_components, components)
}

export function editorComponent(name: string): Component | undefined {
  return _components[name]
}
