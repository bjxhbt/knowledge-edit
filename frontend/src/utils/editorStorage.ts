/**
 * 编辑器页签的 localStorage 键（EditorPage 与 DocumentListPanel 共享）
 *
 * ACTIVE_DOC_KEY 是「续开指针」：在文档中直接点出「文档写作」再进来时恢复该文档；
 * 一旦返回过列表即清除——回过列表后再进来就落在列表，不再自动续开。
 * LAST_EDITED_DOC_KEY 是「最近编辑」标记：返回列表时写入，列表页据此给该文档打标。
 */
export const ACTIVE_DOC_KEY = 'gov-editor-active-doc'
export const LAST_EDITED_DOC_KEY = 'gov-editor-last-edited-doc'
