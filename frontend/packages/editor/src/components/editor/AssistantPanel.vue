<template>
  <aside class="assistant-panel" :class="{ collapsed: !visible }">
    <div v-if="visible" class="assistant-content">
      <div class="assistant-body">
        <!-- Tab: AI Rewrite -->
        <div v-if="pane === 'rewrite'" class="tab-pane rewrite-pane">
          <div class="rewrite-input-area">
            <div class="rewrite-tip">输入改写要求后，AI 将根据指令改写全文内容</div>

            <!-- Quick prompt list -->
            <div class="quick-prompts">
              <button v-for="item in QUICK_PROMPTS" :key="item.text" class="quick-chip" :class="{ active: rewriteInstruction.includes(item.text) }" :disabled="disabled || rewriteState === 'streaming'" @click="insertPrompt(item.text)">
                {{ item.label }}
              </button>
            </div>

            <!-- Textarea with autosize -->
            <el-input ref="textareaRef" v-model="rewriteInstruction" type="textarea" :autosize="{ minRows: 4, maxRows: 12 }" :disabled="disabled || rewriteState === 'streaming'" placeholder="输入改写要求，例如：&#10;- 精简第二段&#10;- 将语气改为更正式&#10;- 补充数据支撑" class="rewrite-textarea" />

            <!-- Action buttons -->
            <div class="rewrite-actions">
              <el-button type="primary" :loading="rewriteState === 'streaming'" :disabled="disabled || !rewriteInstruction.trim() || rewriteState === 'streaming'" @click="handleRewrite">
                {{ rewriteState === 'streaming' ? '正在改写...' : '开始改写' }}
              </el-button>
              <el-button :loading="optimizing" :disabled="disabled || !rewriteInstruction.trim() || rewriteState === 'streaming' || optimizing" @click="handleOptimizePrompt" title="让 AI 润色你的改写指令，使其更具体清晰">
                {{ optimizing ? '优化中...' : '优化提示词' }}
              </el-button>
              <el-button v-if="rewriteState !== 'streaming'" @click="resetRewrite">重新输入</el-button>
            </div>
            <div class="rewrite-options">
              <el-checkbox v-model="lockOutline" label="保持大纲不变" title="AI 不会修改任何标题层级，只改写正文内容" />
              <el-checkbox v-model="keepLength" label="保持篇幅不变" title="AI 改写后篇幅与原文基本一致，不会大幅增减字数" />
            </div>
          </div>

          <!-- Streaming / Result Preview -->
          <div class="rewrite-preview-area">
            <div v-if="rewriteError" class="preview-empty-wrap">
              <BaseInlineError title="AI 改写失败" :description="rewriteError">
                <el-button type="primary" size="small" :disabled="disabled || !rewriteInstruction.trim()" @click="handleRewrite">重试</el-button>
              </BaseInlineError>
            </div>
            <div v-else-if="rewriteState === 'idle' && !streamedContent" class="preview-empty-wrap">
              <BaseEmptyState compact title="等待改写结果" description="输入改写要求后开始改写，结果会显示在这里" />
            </div>
            <template v-else>
              <div class="preview-header">
                <el-icon v-if="rewriteState === 'streaming'" class="is-loading"><Loading /></el-icon>
                <span v-if="rewriteState === 'streaming'">AI 正在改写...</span>
                <span v-else-if="rewriteState === 'done'" class="preview-done">改写完成，请在编辑器中查看 diff</span>
              </div>
              <div class="preview-content">{{ streamedContent }}</div>
            </template>
          </div>
        </div>

        <!-- Tab: 格式排版 -->
        <div v-if="pane === 'props'" class="tab-pane props-pane">
          <div class="props-form">
            <!-- ── 格式属性（排版模板 + 逐元素编辑） ── -->
            <el-divider content-position="left" class="section-divider">格式属性</el-divider>

            <!-- Template preset：点击打开预览弹窗选择（仿 WPS 模板库） -->
            <div class="doc-type-selector">
              <label class="doc-type-label">排版模板</label>
              <button class="tpl-entry" :disabled="disabled" @click="templatePickerVisible = true">
                <div class="tpl-entry-thumb">
                  <div class="tpl-entry-scale">
                    <h1 :style="entryMap.h1">文档标题</h1>
                    <h2 :style="entryMap.h2">{{ entryH2Prefix }}标题</h2>
                    <p :style="entryMap.p">正文内容示例，展示当前排版。</p>
                  </div>
                </div>
                <div class="tpl-entry-info">
                  <span class="tpl-entry-name">{{ currentTemplateName }}</span>
                  <span class="tpl-entry-hint">点击预览并选择模板</span>
                </div>
              </button>
              <div v-if="isCustomized" class="customized-hint">当前格式已修改，与模板不同</div>
            </div>

            <FormatTemplatePickerDialog v-model:visible="templatePickerVisible" :templates="formatTemplates" :current-id="pickedTemplateId || undefined" @select="handleTemplatePick" />

            <!-- 一键排版以所选模板为底板（须先选模板）；保存为模板按文档当前实际
                 格式存档、不依赖所选模板——导入文档直接识别/改判/存自定义模板即可，
                 不必为解锁功能先选模板（选模板会用模板规则覆盖文档样式） -->
            <div class="format-action-row">
              <el-button v-if="pickedTemplateId" type="primary" plain style="flex: 1" :disabled="disabled || !formatRules" @click="$emit('apply-format')"><span>一键排版</span></el-button>
              <el-button plain style="flex: 1" :disabled="disabled" @click="openSaveTemplateDialog"><span>保存为模板</span></el-button>
            </div>

            <div v-if="!pickedTemplateId" class="format-template-hint">未选择模板：当前按文档实际格式编辑，识别文本块后即可保存为自定义模板；如需一键套用模板，点击上方卡片选择。</div>
            <!-- 识别文本块是搭自定义模板的手段：结果按成分标注到下方各元素段，
                 就地核对/改判（改判立即按新成分重排），确认后保存为模板（已选
                 模板时也可一键排版）。识别采样文档实际样式，与是否选模板无关 -->
            <div class="format-recog">
              <el-button link type="primary" :disabled="disabled" @click="recognizeLocally">
                <el-icon v-if="structureLoading"><Loading /></el-icon>
                <span>{{ structurePreview?.length || localPreview.length ? '重新识别文本块' : '识别文本块' }}</span>
              </el-button>
              <span class="format-recog__hint">{{ recogHint }}</span>
            </div>

            <!-- Per-element format editing -->
            <el-collapse v-model="activeFormatSections" class="format-collapse">
              <el-collapse-item v-for="section in formatSections" :key="section.key" :title="sectionTitle(section.key)" :name="section.key">
                <!-- 识别结果：归属该元素的文本块，可改判到其他成分 -->
                <div v-if="blocksBySection[section.key]?.length" class="section-blocks">
                  <div v-for="b in blocksBySection[section.key]" :key="b.index" class="section-block" :title="`第 ${b.index + 1} 块 · 置信度 ${Math.round(b.confidence * 100)}%`">
                    <span v-if="b.role !== SECTION_PRIMARY_ROLE[section.key]" class="section-block__tag">{{ b.roleLabel }}</span>
                    <span class="section-block__text">{{ b.text || '（空）' }}</span>
                    <el-select :model-value="b.role" size="small" style="width: 108px; flex: none" @change="(v: string) => $emit('reassign-component', { index: b.index, role: v })">
                      <el-option label="跟随识别" value="auto" />
                      <el-option v-for="opt in GOV_ROLE_OPTIONS" :key="opt.value" :label="opt.label" :value="opt.value" />
                    </el-select>
                  </div>
                </div>
                <div class="format-field-row">
                  <label>字体</label>
                  <el-select v-model="sectionEdits[section.key].fontFamily" clearable placeholder="默认" style="width: 100%" @change="commitSectionEdit(section.key)">
                    <el-option v-for="f in FONT_OPTIONS" :key="f.value" :label="f.label" :value="f.value" />
                  </el-select>
                </div>
                <div class="format-field-row">
                  <label>字号</label>
                  <el-select v-model="sectionEdits[section.key].fontSize" clearable filterable allow-create default-first-option placeholder="默认" style="width: 100%" @change="(v: string | number | undefined) => handleFontSizeInput(section.key, v)">
                    <el-option v-for="s in FONT_SIZE_OPTIONS" :key="s.value" :label="s.label" :value="s.value">
                      <span>{{ s.label }}</span>
                      <span v-if="s.alias" class="font-size-alias">{{ s.alias }}</span>
                    </el-option>
                  </el-select>
                </div>
                <div class="format-field-row">
                  <label>行距类型</label>
                  <el-select :model-value="lhSelectValue(section.key)" placeholder="默认" style="width: 100%" @update:model-value="(k: string) => onLhKind(section.key, k)">
                    <el-option label="单倍行距" value="single" />
                    <el-option label="1.5 倍行距" value="1.5" />
                    <el-option label="2 倍行距" value="2" />
                    <el-option label="多倍行距" value="custom" />
                    <el-option label="固定值（磅）" value="exact" />
                  </el-select>
                </div>
                <div v-if="lhSelectValue(section.key) !== 'single'" class="format-field-row">
                  <label>设置值</label>
                  <el-input-number :model-value="lhUi[section.key]?.val ?? 1" :min="0" :step="lhUi[section.key]?.kind === 'exact' ? 1 : 0.5" :precision="2" style="width: 100%" @update:model-value="(v: number | undefined) => onLhVal(section.key, v ?? 1)" />
                  <span class="lh-unit">{{ lhUi[section.key]?.kind === 'exact' ? '磅' : '倍' }}</span>
                </div>
                <div v-if="!isListOrTable(section.key)" class="format-field-row">
                  <label>首行缩进</label>
                  <el-select v-model="sectionEdits[section.key].textIndent" clearable placeholder="默认" style="width: 100%" @change="commitSectionEdit(section.key)">
                    <el-option v-for="i in TEXT_INDENT_OPTIONS" :key="i.value" :label="i.label" :value="i.value" />
                  </el-select>
                </div>
                <div v-if="section.key !== 'table'" class="format-field-row">
                  <label>对齐方式</label>
                  <el-select v-model="sectionEdits[section.key].textAlign" clearable placeholder="默认" style="width: 100%" @change="commitSectionEdit(section.key)">
                    <el-option value="left" label="左对齐" />
                    <el-option value="center" label="居中" />
                    <el-option value="right" label="右对齐" />
                    <el-option value="justify" label="两端对齐" />
                  </el-select>
                </div>
                <div v-if="!isListOrTable(section.key)" class="format-field-row">
                  <label>段前间距</label>
                  <el-select v-model="sectionEdits[section.key].marginTop" clearable placeholder="默认" style="width: 100%" @change="commitSectionEdit(section.key)">
                    <el-option v-for="sp in SPACING_OPTIONS" :key="sp.value" :label="sp.label" :value="sp.value" />
                  </el-select>
                </div>
                <div v-if="!isListOrTable(section.key)" class="format-field-row">
                  <label>段后间距</label>
                  <el-select v-model="sectionEdits[section.key].marginBottom" clearable placeholder="默认" style="width: 100%" @change="commitSectionEdit(section.key)">
                    <el-option v-for="sp in SPACING_OPTIONS" :key="sp.value" :label="sp.label" :value="sp.value" />
                  </el-select>
                </div>
                <div v-if="/^h[2-5]$/.test(section.key)" class="format-field-row">
                  <label>编号方式</label>
                  <el-select v-model="sectionEdits[section.key].numbering" clearable placeholder="默认" style="width: 100%" @change="commitSectionEdit(section.key)">
                    <el-option v-for="n in NUMBERING_FORMAT_OPTIONS" :key="n.value" :label="n.label" :value="n.value" />
                  </el-select>
                </div>
              </el-collapse-item>
            </el-collapse>

            <!-- ── 版式属性（编号 + 页边距） ── -->
            <el-divider content-position="left" class="section-divider">版式属性</el-divider>

            <div class="doc-type-selector">
              <label class="doc-type-label">标题编号方式</label>
              <el-select :model-value="numberingMode" size="default" :disabled="disabled" style="width: 100%" @change="handleNumberingModeChange">
                <el-option value="restart" label="按章节重排编号" />
                <el-option value="continue" label="全篇连续编号" />
              </el-select>
            </div>

            <div class="doc-type-selector">
              <label class="doc-type-label">页边距（厘米）</label>
              <div class="margin-grid">
                <div class="margin-field">
                  <span class="margin-label">上</span>
                  <el-input-number :model-value="cmMargins.top" :disabled="disabled" :min="0" :max="55.8" :step="0.1" :precision="2" size="default" controls-position="right" aria-label="上边距（厘米）" @update:model-value="onMarginInput('top', $event)" />
                  <span class="margin-unit">cm</span>
                </div>
                <div class="margin-field">
                  <span class="margin-label">下</span>
                  <el-input-number :model-value="cmMargins.bottom" :disabled="disabled" :min="0" :max="55.8" :step="0.1" :precision="2" size="default" controls-position="right" aria-label="下边距（厘米）" @update:model-value="onMarginInput('bottom', $event)" />
                  <span class="margin-unit">cm</span>
                </div>
                <div class="margin-field">
                  <span class="margin-label">左</span>
                  <el-input-number :model-value="cmMargins.left" :disabled="disabled" :min="0" :max="55.8" :step="0.1" :precision="2" size="default" controls-position="right" aria-label="左边距（厘米）" @update:model-value="onMarginInput('left', $event)" />
                  <span class="margin-unit">cm</span>
                </div>
                <div class="margin-field">
                  <span class="margin-label">右</span>
                  <el-input-number :model-value="cmMargins.right" :disabled="disabled" :min="0" :max="55.8" :step="0.1" :precision="2" size="default" controls-position="right" aria-label="右边距（厘米）" @update:model-value="onMarginInput('right', $event)" />
                  <span class="margin-unit">cm</span>
                </div>
              </div>
              <div v-if="isGovDocType(props.selectedDocType)" class="numbering-hint">默认 GB/T 9704-2012：上3.7 下3.5 左2.8 右2.6</div>
              <div v-else class="numbering-hint">通用文稿默认：上下 2.54 / 左右 3.17（cm）</div>
            </div>
          </div>
        </div>

        <!-- Tab: 版本历史 -->
        <div v-if="pane === 'versions'" class="tab-pane versions-pane">
          <div v-if="!docId" class="version-empty-wrap">
            <BaseEmptyState compact title="暂无文档" description="打开文档后查看版本历史" />
          </div>
          <div v-else-if="versionLoading" class="version-empty-wrap">
            <BaseLoading label="加载中..." />
          </div>
          <div v-else-if="versionError" class="version-empty-wrap">
            <BaseInlineError title="加载失败" :description="versionError">
              <el-button type="primary" size="small" @click="loadVersionList">重试</el-button>
            </BaseInlineError>
          </div>
          <div v-else-if="!versionList.length" class="version-empty-wrap">
            <BaseEmptyState compact title="暂无版本历史" description="保存文档后将自动创建版本记录" />
          </div>
          <template v-else>
            <div v-if="compareSelected.length" class="compare-bar">
              <span>已选 {{ compareSelected.length }}/2 个版本</span>
              <el-button type="primary" size="small" :disabled="compareSelected.length !== 2" @click="handleCompareVersions">对比</el-button>
              <el-button size="small" @click="compareSelected = []">取消</el-button>
            </div>
            <div class="version-list">
              <div v-for="ver in versionList" :key="ver.id" class="version-item" :class="{ selected: compareSelected.includes(ver.version_number) }">
                <div class="version-header">
                  <div class="version-info">
                    <span class="version-number">v{{ ver.version_number }}</span>
                    <el-tag :type="changeTypeTag(ver.change_type)" size="small">{{ changeTypeLabel(ver.change_type) }}</el-tag>
                  </div>
                  <div class="version-time">{{ formatVersionTime(ver.created_at) }}</div>
                </div>
                <div v-if="ver.change_summary?.restored_from" class="version-summary">恢复自 v{{ ver.change_summary.restored_from }}</div>
                <div class="version-actions">
                  <el-button link type="primary" size="small" @click="handleViewVersion(ver)">查看</el-button>
                  <el-button v-if="props.isOwner" link type="warning" size="small" @click="handleRestoreVersion(ver)">恢复</el-button>
                  <el-checkbox :model-value="compareSelected.includes(ver.version_number)" :disabled="compareSelected.length >= 2 && !compareSelected.includes(ver.version_number)" @change="toggleCompareSelect(ver.version_number)"> 对比 </el-checkbox>
                </div>
              </div>
            </div>
          </template>
          <!-- Version preview dialog -->
          <el-dialog v-model="previewVisible" :title="`版本 v${previewVer?.version_number} 预览`" width="700px" destroy-on-close>
            <div class="version-preview gov-doc-content" v-html="previewContent" />
            <template #footer>
              <el-button @click="previewVisible = false">关闭</el-button>
              <el-button v-if="props.isOwner" type="primary" @click="handleRestoreFromPreview">恢复此版本</el-button>
            </template>
          </el-dialog>
        </div>
      </div>
    </div>
    <button v-else class="assistant-handle" @click="$emit('toggle')" title="展开助手面板 Ctrl+.">助 手</button>

    <!-- Save as template dialog -->
    <el-dialog v-model="saveTemplateVisible" title="保存为自定义模板" width="480px" destroy-on-close :append-to-body="true">
      <el-form label-position="top">
        <el-form-item label="模板名称">
          <el-input v-model="saveTemplateName" placeholder="输入模板名称" />
        </el-form-item>
        <el-form-item label="描述">
          <el-input v-model="saveTemplateDesc" type="textarea" :rows="2" placeholder="可选，简要说明模板用途" />
        </el-form-item>
        <el-form-item label="文体结构分型">
          <el-radio-group v-model="saveTemplateProfile">
            <el-radio value="gov">公文（识别主送/落款/成文日期等）</el-radio>
            <el-radio value="general">通用（标题 + 阿拉伯层级 1. / 1.1）</el-radio>
            <el-radio value="academic">论文（通用 + 摘要/关键词/参考文献）</el-radio>
          </el-radio-group>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="saveTemplateVisible = false">取消</el-button>
        <el-button type="primary" :loading="saveTemplateSaving" :disabled="!saveTemplateName.trim()" @click="handleSaveTemplate"><span>保存</span></el-button>
      </template>
    </el-dialog>
  </aside>
</template>

<script setup lang="ts">
import { ref, watch, computed, getCurrentInstance } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Loading } from '@element-plus/icons-vue'
import BaseEmptyState from '@zhishu/editor/ui/BaseEmptyState.vue'
import BaseLoading from '@zhishu/editor/ui/BaseLoading.vue'
import BaseInlineError from '@zhishu/editor/ui/BaseInlineError.vue'
import { generateStream } from '../../api/modules/generation'
import { listVersions, getVersion, restoreVersion, type VersionItem, type VersionDetail } from '../../api/modules/version'
import { docTypeGroup, docTypeName, isGovDocType } from '@zhishu/editor/utils/docTypes'

interface PropField {
  name: string
  label: string
  type: string
}

import type { PageMargins } from '@zhishu/editor'
import type { FormatStyleRules, ElementStyle, FormatTemplate, GovStructureProfile } from '../../api/modules/formatTemplate'
import { FONT_OPTIONS, FONT_SIZE_OPTIONS, TEXT_INDENT_OPTIONS, NUMBERING_FORMAT_OPTIONS, SPACING_OPTIONS, normalizeFontSize, createUserFormatTemplate, structureProfileOf } from '../../api/modules/formatTemplate'
import { GOV_ROLE_OPTIONS, govRoleRuleKey, type GovComponentRole } from './govDocStructure'
import { defaultFormatRulesForGroup } from './shared/govStyles'
import { buildInlineStyleMap } from './shared/templateCssBuilder'
import { formatNumber, numberingConfigFromRules } from '@zhishu/editor'
import FormatTemplatePickerDialog from './FormatTemplatePickerDialog.vue'

// 排版编辑的合并基底按文体组：通用写作=商务风默认，公文/事务=GB/T 9704
const groupBaseRules = computed<FormatStyleRules>(() => defaultFormatRulesForGroup(docTypeGroup(props.selectedDocType)))

const props = defineProps<{
  visible: boolean
  /** 当前展示的功能视图（无页签：由右侧栏切换） */
  pane?: 'rewrite' | 'props' | 'versions'
  contentHtml: string
  docId: string
  docTitle: string
  numberingMode: 'restart' | 'continue'
  pageMargins: PageMargins
  formatRules: FormatStyleRules | undefined
  formatTemplates: FormatTemplate[]
  selectedDocType: string | null
  propFields: PropField[]
  propData: Record<string, string>
  isOwner?: boolean
  disabled?: boolean
  /** 成分识别与改判：识别结果列表（ Gov 识别引擎输出）与识别中状态 */
  structurePreview?: Array<{ index: number; text: string; role: string; confidence: number }>
  structureLoading?: boolean
  /** 宿主记录的本文档显式选择的模板 id（持久化于 metadata.format_template_id）：
   *  重开文档时恢复元素编辑区与卡片选中态 */
  selectedTemplateId?: string
}>()

const emit = defineEmits<{
  (e: 'toggle'): void
  /** 识别后请求宿主收起并重开本面板：以最新数据整体重挂载（增量渲染在该链路不可靠） */
  (e: 'recycle-panel'): void
  (e: 'rewrite-generated', html: string, options?: { lockOutline?: boolean }): void
  (e: 'update:numberingMode', mode: 'restart' | 'continue'): void
  (e: 'update:pageMargins', margins: PageMargins): void
  (e: 'update:formatRules', rules: FormatStyleRules | undefined): void
  (e: 'apply-format'): void
  (e: 'restore-version'): void
  (e: 'compare-versions', versionA: number, versionB: number): void
  (e: 'templates-updated'): void
  /** 用户在模板选择器中选定模板（含模板 id）：格式校验以此为基准 */
  (e: 'template-selected', id: string): void
  (e: 'refresh-structure'): void
  /** 打开存模板对话框前请求宿主采样文档实际样式：存模板不依赖先识别，模板始终反映文档所见 */
  (e: 'sync-actual-styles'): void
  (e: 'reassign-component', payload: { index: number; role: string }): void
}>()

const pane = computed(() => props.pane || 'rewrite')
// 兼容内部对 activeTab 的引用：统一指向 pane
const activeTab = pane

const instance = getCurrentInstance()

/** 识别文本块（面板内闭环）：经 parent 链直取 GovTiptapEditor 暴露方法，
 *  同步拿识别块 + 采样实际样式，本地落态。随后短暂收起再展开面板——
 *  activeRightPanel 的写入必然引发宿主重渲染，面板以最新数据重挂载
 *  （跨插槽 props 的增量渲染在该链路上不可靠，重挂载是经验证可靠的通路）。 */
function recognizeLocally() {
  const rail = instance && instance.parent
  const gt = rail && rail.parent
  const exposed = gt && gt.exposed
  const preview = (exposed && exposed.getStructurePreview ? exposed.getStructurePreview() : []) || []
  const styles = (exposed && exposed.getElementStylesFromContent ? exposed.getElementStylesFromContent() : null) || null
  localPreview.value = preview
  if (styles && Object.keys(styles).length) {
    const merged = { ...(props.formatRules || {}), ...styles } as FormatStyleRules
    emit('update:formatRules', merged)
    syncSectionEditsFromRules(merged)
  }
  emit('refresh-structure')
  emit('recycle-panel')
}

function applyRecognitionResult(payload: { preview?: Array<{ index: number; text: string; role: string; confidence: number }>; styles?: FormatStyleRules | null }) {
  if (payload.preview) localPreview.value = payload.preview
  if (payload.styles && Object.keys(payload.styles).length) {
    const merged = { ...(props.formatRules || {}), ...payload.styles } as FormatStyleRules
    emit('update:formatRules', merged)
    syncSectionEditsFromRules(merged)
  }
  const rail = instance && instance.parent
  if (rail && typeof rail.update === 'function') rail.update()
  if (instance && typeof instance.update === 'function') instance.update()
}

defineExpose({
  /** 面板切换由右侧栏（pane prop）驱动；切到版本视图时按需加载版本列表 */
  refreshVersions() {
    if (activeTab.value === 'versions') {
      loadVersionList()
    }
  },
  /** 宿主侧识别完成后的直传入口（面板自身识别走 recognizeLocally） */
  applyRecognitionResult,
})

function handleNumberingModeChange(mode: string | number | boolean) {
  if (mode === 'restart' || mode === 'continue') {
    emit('update:numberingMode', mode)
  }
}

// ---- Page margins ----
// 输入框以厘米为草稿态（precision=2 固定两位小数），存储仍是毫米。
// 不依赖 el-input-number 的原生 change 提交：type=number 下 change 在 Enter /
// 粘贴 / 非法中间态时经常不触发，导致输入的两位小数在失焦时被组件打回旧值；
// 改挂 @update:model-value，每次合法值立即换算毫米向外提交（同工具栏口径）。
const cmMargins = ref<PageMargins>({ top: 0, right: 0, bottom: 0, left: 0 })
watch(
  () => props.pageMargins,
  m => {
    cmMargins.value = { top: cmFromMm(m.top), right: cmFromMm(m.right), bottom: cmFromMm(m.bottom), left: cmFromMm(m.left) }
  },
  { immediate: true },
)

function cmFromMm(mm: number) {
  return Math.round((mm / 10) * 100) / 100
}
function onMarginInput(side: keyof PageMargins, cm: number | null) {
  if (cm === null || Number.isNaN(cm) || cm < 0) return
  cmMargins.value = { ...cmMargins.value, [side]: cm }
  emit('update:pageMargins', {
    top: Math.round(cmMargins.value.top * 100) / 10,
    right: Math.round(cmMargins.value.right * 100) / 10,
    bottom: Math.round(cmMargins.value.bottom * 100) / 10,
    left: Math.round(cmMargins.value.left * 100) / 10,
  })
}

// ── Format rules editing ──

const formatSections = [
  { key: 'h1', label: '文档标题' },
  { key: 'h2', label: '一级标题' },
  { key: 'h3', label: '二级标题' },
  { key: 'h4', label: '三级标题' },
  { key: 'h5', label: '四级标题' },
  { key: 'p', label: '正文' },
  { key: 'li', label: '列表项' },
  { key: 'table', label: '表格' },
]

/** 列表/表格段位：缩进与段距不适用（对齐对表格不适用），模板只配字体/字号/行高 */
function isListOrTable(key: string) {
  return key === 'li' || key === 'table'
}

const activeFormatSections = ref<string[]>([])

// ── 成分识别结果：按成分档位归入下方各元素段，就地核对与改判 ──
// 各元素段的主要成分（段内非主要成分的识别块带成分标签，如正文段里的主送机关）
const SECTION_PRIMARY_ROLE: Record<string, string> = { h1: 'title', h2: 'heading1', h3: 'heading2', h4: 'heading3', h5: 'heading4', p: 'body' }

// 识别结果本地态：宿主经 exposed.applyRecognitionResult 直传（props 链路经
// 多层插槽中转，在部分场景下渲染不跟随，本地态保证识别结果所见即所得）
const localPreview = ref<Array<{ index: number; text: string; role: string; confidence: number }>>([])
const activePreview = computed(() => (localPreview.value.length ? localPreview.value : props.structurePreview))

const recogBlocks = computed(() =>
  (activePreview.value || []).map(b => ({
    ...b,
    roleLabel: GOV_ROLE_OPTIONS.find(o => o.value === b.role)?.label || b.role,
    section: govRoleRuleKey(b.role as GovComponentRole) || 'p',
  })),
)
const blocksBySection = computed<Record<string, typeof recogBlocks.value>>(() => {
  const out: Record<string, typeof recogBlocks.value> = {}
  for (const b of recogBlocks.value) (out[b.section] ||= []).push(b)
  return out
})

function sectionTitle(key: string) {
  const label = formatSections.find(s => s.key === key)?.label || key
  const n = blocksBySection.value[key]?.length
  return n ? `${label}（识别 ${n} 块）` : label
}

const recogHint = computed(() => {
  if (props.structureLoading) return '识别中…'
  const n = activePreview.value?.length || 0
  if (!n) return '识别全文成分并标注到下方各元素，元素属性同步为文档实际样式'
  const action = pickedTemplateId.value ? '可一键排版或保存为模板' : '即可保存为自定义模板'
  return `已标注 ${n} 个文本块，元素属性已同步为文档实际样式；改判立即重排，${action}`
})

// 首次识别完成：自动展开有识别结果的元素段，结果就近可见（改判后的
// 重识别数量不变，不重复抢开用户手动收起的段）
watch(
  () => activePreview.value?.length || 0,
  (n, old) => {
    if (n > 0 && !old) {
      const keys = formatSections.filter(s => blocksBySection.value[s.key]?.length).map(s => s.key)
      activeFormatSections.value = Array.from(new Set([...activeFormatSections.value, ...keys]))
    }
  },
)

// Local editable copies of each element's style
const sectionEdits = ref<Record<string, ElementStyle>>({})

// Sync from prop → local edits when formatRules / 文体组默认变化
function syncSectionEditsFromRules(rules?: FormatStyleRules) {
  const edits: Record<string, ElementStyle> = {}
  const base = groupBaseRules.value
  for (const s of formatSections) {
    const defaults = base[s.key as keyof FormatStyleRules] as ElementStyle | undefined
    const src = rules?.[s.key as keyof FormatStyleRules] as ElementStyle | undefined
    if (src) {
      edits[s.key] = {
        ...defaults,
        ...src,
        fontSize: normalizeFontSize(src.fontSize),
      }
    } else if (defaults) {
      edits[s.key] = { ...defaults, fontSize: normalizeFontSize(defaults.fontSize) }
    } else {
      edits[s.key] = {}
    }
  }
  sectionEdits.value = edits
  // 行距 UI 态：把原始行高拆为类型（单倍/倍数/固定值磅）+ 设置值
  const lh: Record<string, LhUi> = {}
  for (const s of formatSections) {
    lh[s.key] = lhDecompose(edits[s.key]?.lineHeight)
  }
  lhUi.value = lh
}

// 行距 UI 态：类型（单倍/1.5 倍/2 倍/多倍/固定值磅）+ 设置值，与 sectionEdits.lineHeight 原始值互转
type LhKind = 'single' | 'multiple' | 'exact'
type LhUi = { kind: LhKind; val: number }
const lhUi = ref<Record<string, LhUi>>({})
function lhDecompose(raw?: string): LhUi {
  const v = String(raw || '')
    .trim()
    .toLowerCase()
  if (!v || v === 'normal' || v === '1') return { kind: 'single', val: 1 }
  if (v === '1.5') return { kind: 'multiple', val: 1.5 }
  if (v === '2') return { kind: 'multiple', val: 2 }
  if (v.endsWith('pt')) return { kind: 'exact', val: Math.round((parseFloat(v) || 0) * 10) / 10 }
  const n = parseFloat(v)
  return Number.isFinite(n) ? { kind: 'multiple', val: n } : { kind: 'single', val: 1 }
}
function lhCompose(kind: LhKind, val: number): string {
  if (kind === 'exact') return `${Math.round(val * 100) / 100}pt`
  return String(Math.round(val * 100) / 100)
}
/** 行距类型下拉的选中值：整倍数命中预设档，其余归「多倍行距」 */
function lhSelectValue(key: string): string {
  const ui = lhUi.value[key]
  if (!ui) return 'single'
  if (ui.kind === 'exact') return 'exact'
  if (ui.val === 1) return 'single'
  if (ui.val === 1.5) return '1.5'
  if (ui.val === 2) return '2'
  return 'custom'
}
function onLhKind(key: string, option: string) {
  const prev = lhUi.value[key] || { kind: 'single' as LhKind, val: 1 }
  if (option === 'single') {
    lhUi.value[key] = { kind: 'single', val: 1 }
  } else if (option === '1.5') {
    lhUi.value[key] = { kind: 'multiple', val: 1.5 }
  } else if (option === '2') {
    lhUi.value[key] = { kind: 'multiple', val: 2 }
  } else if (option === 'custom') {
    lhUi.value[key] = { kind: 'multiple', val: prev.val > 0 ? prev.val : 1.98 }
  } else {
    // 固定值（磅）：把当前倍率按块字号折算成磅（字号面板值为 pt）
    const fontPt = parseFloat(String(sectionEdits.value[key]?.fontSize || '')) || 12
    const ptVal = Math.round((prev.kind === 'exact' ? prev.val : prev.val * fontPt) * 100) / 100
    lhUi.value[key] = { kind: 'exact', val: ptVal }
  }
  if (sectionEdits.value[key]) {
    sectionEdits.value[key].lineHeight = lhCompose(lhUi.value[key].kind, lhUi.value[key].val)
    commitSectionEdit(key)
  }
}
function onLhVal(key: string, val: number) {
  const ui = lhUi.value[key]
  if (!ui || !sectionEdits.value[key]) return
  ui.val = val
  sectionEdits.value[key].lineHeight = lhCompose(ui.kind, val)
  commitSectionEdit(key)
}

watch(
  [() => props.formatRules, groupBaseRules],
  ([rules]) => {
    syncSectionEditsFromRules(rules)
  },
  { immediate: true },
)

function commitSectionEdit(key: string) {
  // Build a complete rules object: 文体组默认（通用=商务风/公文=GB/T）作为
  // fallback，overlay with existing formatRules, then replace the active
  // section with edits.
  const current: Record<string, ElementStyle> = {}
  const base = groupBaseRules.value as Record<string, ElementStyle>
  const allKeys = new Set<string>([...Object.keys(base), ...Object.keys(props.formatRules || {})])
  for (const k of allKeys) {
    const src = (props.formatRules as Record<string, ElementStyle>)?.[k]
    current[k] = src ? { ...src } : { ...base[k] }
  }
  const edited = sectionEdits.value[key]
  // Only keep non-empty properties
  const cleaned: ElementStyle = {}
  for (const [k, v] of Object.entries(edited)) {
    if (v !== undefined && v !== '') {
      ;(cleaned as Record<string, string>)[k] = v
    }
  }
  current[key] = cleaned
  emit('update:formatRules', current as FormatStyleRules)
}

/** 字号输入验证：只允许纯数字（含小数），非法值清空 */
function handleFontSizeInput(key: string, val: string | number | undefined) {
  if (val === undefined || val === '') {
    sectionEdits.value[key].fontSize = undefined
    commitSectionEdit(key)
    return
  }
  const str = String(val)
  if (!/^\d+(\.\d+)?$/.test(str)) {
    // 非法输入：回退为旧值或清空
    sectionEdits.value[key].fontSize = undefined
    commitSectionEdit(key)
    return
  }
  sectionEdits.value[key].fontSize = str
  commitSectionEdit(key)
}

// ── Template selection tracking ──
// pickedTemplateId 只由用户在模板弹窗中显式点选写入（handleTemplatePick），
// 或由宿主按文档恢复（prop selectedTemplateId）：它是「一键排版」与卡片选中态
// 的依据。规则恰好等于某已知模板时仅做展示层匹配（卡片显示模板名），不代表
// 用户选择过——格式校验必须先显式选模板。

const pickedTemplateId = ref<string>('')
const isCustomized = ref(false)
const templatePickerVisible = ref(false)

// 宿主文档切换/重开时同步显式选择的模板 id（含新建文档复位为空）
watch(
  () => props.selectedTemplateId,
  id => {
    pickedTemplateId.value = id || ''
  },
  { immediate: true },
)

// 入口卡迷你预览：优先显示面板暂存规则，未选时按文体组默认
// （与编辑器 applyFormatTemplate 的兜底口径一致）
const entryRules = computed<FormatStyleRules>(() => props.formatRules || groupBaseRules.value)
const entryMap = computed(() => buildInlineStyleMap(entryRules.value))
const entryH2Prefix = computed(() => {
  const config = numberingConfigFromRules(entryRules.value)
  const prefix = formatNumber(config[2] ?? 'none', 1)
  return prefix ? prefix + ' ' : ''
})

/** 卡片名称的模板解析：显式选择优先；未选择时按核心档位宽松匹配已知模板
 *  （如自动套用通用默认/重载恢复的 format_rules），都不中则「自定义模板」 */
const currentTemplateName = computed(() => matchedTemplate.value?.name || '自定义模板')

const MATCH_SECTIONS = ['h1', 'h2', 'h3', 'p'] as const
const MATCH_KEYS = ['fontFamily', 'fontSize', 'lineHeight', 'textIndent', 'textAlign', 'fontWeight']
function sameSection(a: unknown, b: unknown): boolean {
  const x = (a || {}) as Record<string, string | undefined>
  const y = (b || {}) as Record<string, string | undefined>
  const num = (v: string | undefined) => (v ? (/(-?[\d.]+)/.exec(v)?.[1] ?? v.trim()) : '')
  const fam = (v: string | undefined) => (v ? v.split(',')[0].replace(/["']/g, '').trim() : '')
  return MATCH_KEYS.every(k => {
    if (k === 'fontFamily') return fam(x[k]) === fam(y[k])
    if (k === 'fontSize' || k === 'lineHeight' || k === 'textIndent') return num(x[k]) === num(y[k])
    return (x[k] ?? '').trim() === (y[k] ?? '').trim()
  })
}

const matchedTemplate = computed<FormatTemplate | null>(() => {
  const templates = props.formatTemplates
  if (!templates?.length) return null
  const explicit = templates.find(t => t.id === pickedTemplateId.value)
  if (explicit) return explicit
  if (!props.formatRules) return null
  const rulesRec = props.formatRules as Record<string, unknown>
  return (
    templates.find(t => {
      const sr = (t.style_rules || {}) as Record<string, unknown>
      return MATCH_SECTIONS.every(k => sameSection(sr[k], rulesRec[k]))
    }) || null
  )
})

/** 预览弹窗选择模板：更新面板规则并立即应用排版（仿 WPS 选中即用） */
function handleTemplatePick(tpl: FormatTemplate) {
  templatePickerVisible.value = false
  pickedTemplateId.value = tpl.id
  isCustomized.value = false
  emit('update:formatRules', { ...tpl.style_rules })
  // 格式校验以所选模板为基准：把选择同步给宿主（Gov 经 props 感知）
  emit('template-selected', tpl.id)
  emit('apply-format')
}

// 显式选择后监听规则改动，更新「当前格式已修改，与模板不同」提示；
// 未显式选择时提示不出现（此时仅按 matchedTemplate 展示模板名）
watch([() => props.formatRules, () => props.formatTemplates], ([rules]) => {
  if (!pickedTemplateId.value) {
    isCustomized.value = false
    return
  }
  const tpl = props.formatTemplates?.find(t => t.id === pickedTemplateId.value)
  isCustomized.value = tpl ? JSON.stringify(rules) !== JSON.stringify(tpl.style_rules) : false
})

// ── Save as template dialog ──

const saveTemplateVisible = ref(false)
const saveTemplateName = ref('')
const saveTemplateDesc = ref('')
const saveTemplateSaving = ref(false)
// 文体结构分型：默认继承当前模板，可改——决定一键排版的成分识别范围
// 与格式校验的基准（gov=公文全成分 / general=通用 / academic=论文）
const saveTemplateProfile = ref<GovStructureProfile>('general')

function openSaveTemplateDialog() {
  // 先让宿主把文档实际样式采样进规则：存模板不依赖先点「识别文本块」，
  // 打开对话框即按文档所见存档（识别只是提前预览成分，不是存模板的前置）
  emit('sync-actual-styles')
  // 默认名「自定义模板」：可直接保存，也可改名（如「××部门通用」）
  saveTemplateName.value = '自定义模板'
  saveTemplateDesc.value = ''
  saveTemplateProfile.value = structureProfileOf(props.formatRules)
  saveTemplateVisible.value = true
}

async function handleSaveTemplate() {
  if (!saveTemplateName.value.trim()) return
  saveTemplateSaving.value = true
  try {
    // Merge with 文体组默认 so all sections are present（文档样式缺失时以组默认兜底，绝不静默失败）
    const fullRules = { ...groupBaseRules.value, ...(props.formatRules || {}), structure: { profile: saveTemplateProfile.value } } as FormatStyleRules
    await createUserFormatTemplate({
      name: saveTemplateName.value.trim(),
      description: saveTemplateDesc.value.trim(),
      style_rules: fullRules,
    })
    ElMessage.success('模板保存成功')
    saveTemplateVisible.value = false
    // Refresh template list in parent
    emit('templates-updated')
  } catch {
    ElMessage.error('保存模板失败')
  } finally {
    saveTemplateSaving.value = false
  }
}

// Build context string from current metadata for rewrite
function buildMetadataContext(): string {
  const parts: string[] = []
  if (props.docTitle) {
    parts.push(`【文档标题】${props.docTitle}`)
  }
  if (props.selectedDocType) {
    parts.push(`【文档类型】${docTypeName(props.selectedDocType)}`)
  }
  const attrLines: string[] = []
  for (const field of props.propFields) {
    const val = props.propData[field.name]
    if (val) {
      attrLines.push(`${field.label}：${val}`)
    }
  }
  if (attrLines.length > 0) {
    parts.push('【文档属性】\n' + attrLines.join('\n'))
  }
  return parts.length > 0 ? parts.join('\n') + '\n\n' : ''
}

// ---- Version history ----
const versionLoading = ref(false)
const versionError = ref('')
const versionList = ref<VersionItem[]>([])
const compareSelected = ref<number[]>([])
const previewVisible = ref(false)
const previewVer = ref<VersionDetail | null>(null)
const previewContent = ref('')

// immediate：面板可能带着已激活的 versions 页签整体重挂载（返回列表会卸载
// editor-workspace，再进文档时 activeRightPanel 仍为 versions），挂载时无变更
// 可触发 watch，版本列表会停留在“暂无版本历史”。
watch(
  [() => activeTab.value, () => props.docId],
  async ([tab, id]) => {
    if (tab === 'versions' && id) {
      await loadVersionList()
    }
  },
  { immediate: true },
)

async function loadVersionList() {
  if (!props.docId) return
  versionLoading.value = true
  versionError.value = ''
  try {
    const res = await listVersions(props.docId)
    versionList.value = res.data
  } catch {
    versionError.value = '加载版本历史失败，请重试'
  } finally {
    versionLoading.value = false
  }
}

async function handleViewVersion(ver: VersionItem) {
  try {
    const res = await getVersion(props.docId, ver.version_number)
    previewVer.value = res.data
    previewContent.value = res.data.content_html || ''
    previewVisible.value = true
  } catch {
    ElMessage.error('获取版本详情失败')
  }
}

async function handleRestoreVersion(ver: VersionItem) {
  if (!props.isOwner) return
  try {
    await ElMessageBox.confirm(`确定恢复到版本 v${ver.version_number}？当前内容将被保存为新版本。`, '确认恢复', { type: 'warning' })
    await restoreVersion(props.docId, ver.version_number)
    ElMessage.success('已恢复')
    emit('restore-version')
    await loadVersionList()
  } catch {
    /* cancelled */
  }
}

async function handleRestoreFromPreview() {
  if (!props.isOwner || !previewVer.value) return
  try {
    await ElMessageBox.confirm(`确定恢复到版本 v${previewVer.value.version_number}？`, '确认恢复', { type: 'warning' })
    await restoreVersion(props.docId, previewVer.value.version_number)
    ElMessage.success('已恢复')
    previewVisible.value = false
    emit('restore-version')
    await loadVersionList()
  } catch {
    /* cancelled */
  }
}

function toggleCompareSelect(num: number) {
  const idx = compareSelected.value.indexOf(num)
  if (idx >= 0) {
    compareSelected.value.splice(idx, 1)
  } else if (compareSelected.value.length < 2) {
    compareSelected.value.push(num)
  }
}

function handleCompareVersions() {
  if (compareSelected.value.length !== 2) return
  const [a, b] = compareSelected.value.sort((x, y) => x - y)
  emit('compare-versions', a, b)
  compareSelected.value = []
}

function changeTypeTag(type: string): string {
  const map: Record<string, string> = { save: 'info', manual_save: 'primary', auto_checkpoint: 'info', import: 'success', ai_generate: 'warning', restore: 'info', accept_changes: 'success', reject_changes: 'danger', track_save: 'warning', proofread: 'success' }
  return map[type] || 'info'
}

function changeTypeLabel(type: string): string {
  const map: Record<string, string> = { save: '保存', manual_save: '手动保存', auto_checkpoint: '自动版本', import: '导入', ai_generate: 'AI 生成', restore: '恢复', accept_changes: '接受修订', reject_changes: '拒绝修订', track_save: '修订稿', proofread: '校对', collab_save: '来源于协同办公', collab_import: '从原文档导入' }
  return map[type] || type
}

function formatVersionTime(t: string) {
  return new Date(t).toLocaleString('zh-CN', { month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit', second: '2-digit' })
}

// ---- Quick prompt presets ----
const QUICK_PROMPTS = [
  { label: '精简内容', text: '精简冗余表述，保留核心要点' },
  { label: '更正式', text: '将语气调整为更正式的书面用语' },
  { label: '扩充细节', text: '在现有基础上扩充细节，增加具体数据和论据支撑' },
  { label: '优化结构', text: '优化段落结构和逻辑顺序，使层次更加清晰' },
  { label: '统一用语', text: '统一全文用语风格，消除前后表述不一致的地方' },
  { label: '加强说服力', text: '增强论证的说服力，补充政策依据和事实支撑' },
]

const rewriteInstruction = ref('')
const rewriteState = ref<'idle' | 'streaming' | 'done'>('idle')
const streamedContent = ref('')
const rewriteError = ref('')
const optimizing = ref(false)
const lockOutline = ref(true)
const keepLength = ref(true)

function insertPrompt(text: string) {
  if (rewriteState.value === 'streaming') return
  if (!rewriteInstruction.value.trim()) {
    rewriteInstruction.value = text
  } else if (rewriteInstruction.value.includes(text)) {
    rewriteInstruction.value = rewriteInstruction.value.replace(new RegExp(`\\n?${escapeRegExp(text)}`), '').trim()
  } else {
    rewriteInstruction.value = rewriteInstruction.value.trimEnd() + '\n' + text
  }
}

function escapeRegExp(s: string): string {
  return s.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')
}

function resetRewrite() {
  rewriteState.value = 'idle'
  streamedContent.value = ''
  rewriteInstruction.value = ''
}

// ---- Prompt optimization ----
async function handleOptimizePrompt() {
  if (!rewriteInstruction.value.trim() || optimizing.value) return

  optimizing.value = true
  let optimized = ''

  try {
    const response = await generateStream('optimize_prompt', {
      raw_prompt: rewriteInstruction.value,
    })

    const reader = response.body?.getReader()
    const decoder = new TextDecoder()

    if (!reader) return

    while (true) {
      const { done, value } = await reader.read()
      if (done) break
      const text = decoder.decode(value)
      const lines = text.split('\n')
      for (const line of lines) {
        if (line.startsWith('data: ') && line !== 'data: [DONE]') {
          optimized += line.slice(6)
        }
      }
    }

    if (optimized.trim()) {
      rewriteInstruction.value = optimized.trim()
      ElMessage.success('提示词已优化')
    }
  } catch {
    ElMessage.error('提示词优化失败')
  } finally {
    optimizing.value = false
  }
}

// ---- Rewrite ----
async function handleRewrite() {
  if (!rewriteInstruction.value.trim()) return

  rewriteError.value = ''
  rewriteState.value = 'streaming'
  streamedContent.value = ''

  const div = document.createElement('div')
  div.innerHTML = props.contentHtml || ''
  const plainText = div.textContent || div.innerText || ''

  try {
    const contextPrefix = buildMetadataContext()
    const constraints: string[] = []
    if (lockOutline.value) constraints.push('必须严格保持原文的所有标题层级（一级标题、二级标题等）文字完全不变，只修改正文段落内容。')
    if (keepLength.value) {
      const charCount = plainText.length
      constraints.push(`原文约${charCount}字。改写后总字数必须控制在${Math.round(charCount * 0.9)}~${Math.round(charCount * 1.1)}字以内，不得超出此范围。`)
    }
    const constraintPrefix = constraints.length ? `【改写约束】${constraints.join('')}\n\n` : ''
    const response = await generateStream('rewrite', {
      instruction: contextPrefix + constraintPrefix + rewriteInstruction.value,
      content: props.contentHtml,
    })

    const reader = response.body?.getReader()
    const decoder = new TextDecoder()

    if (!reader) return

    let accumulated = ''
    let buffer = ''

    const handleLine = (line: string) => {
      if (!line.startsWith('data: ') || line === 'data: [DONE]') return
      const payload = line.slice(6)
      if (!payload) return
      // Try JSON-encoded SSE chunks (current backend format)
      try {
        const parsed = JSON.parse(payload)
        // Backend post-processing: replace entire accumulated content
        if (parsed.type === 'replace_all' && parsed.content !== undefined) {
          accumulated = parsed.content
          streamedContent.value = accumulated.replace(/<[^>]+>/g, '')
          return
        }
        // Skip usage events
        if (parsed.type === 'usage') return
        // OpenAI-compatible chunk format
        const content = parsed?.choices?.[0]?.delta?.content
        if (content) {
          accumulated += content
          streamedContent.value = accumulated.replace(/<[^>]+>/g, '')
        }
        return
      } catch {
        /* not JSON */
      }
      // Fallback: raw text (legacy / edge case)。残留 JSON（如截断的 usage
      // 事件）不属于正文，一律丢弃。
      if (/^\s*\{/.test(payload)) return
      if (payload.startsWith('__REPLACE_ALL__')) {
        accumulated = payload.slice('__REPLACE_ALL__'.length)
        streamedContent.value = accumulated.replace(/<[^>]+>/g, '')
        return
      }
      accumulated += payload
      streamedContent.value = accumulated.replace(/<[^>]+>/g, '')
    }

    while (true) {
      const { done, value } = await reader.read()
      if (done) break
      // SSE 事件行可能被网络 chunk 截断，缓冲到完整行再解析，
      // 避免截半的 usage 等 JSON 事件被当作正文拼入改写结果。
      buffer += decoder.decode(value, { stream: true })
      const lines = buffer.split('\n')
      buffer = lines.pop() ?? ''
      for (const line of lines) handleLine(line)
    }
    // flush：流结束时若服务端最后一行未以 \n 结尾，补处理残留行。
    // 先 decoder.decode() 无参 flush，把 chunk 边界截断的多字节字符补全。
    buffer += decoder.decode()
    if (buffer.trim()) handleLine(buffer)

    rewriteState.value = 'done'
    emit('rewrite-generated', accumulated, { lockOutline: lockOutline.value })
  } catch {
    rewriteState.value = 'idle'
    rewriteError.value = '改写失败，请稍后重试'
  }
}
</script>

<style scoped>
/* ---- Panel shell ---- */
.assistant-panel {
  flex-shrink: 0;
  background: var(--color-surface);
  border-left: 1px solid var(--color-border);
  display: flex;
  overflow: hidden;
  transition: width var(--transition-base);
}

.assistant-panel.collapsed {
  width: 28px;
}

.assistant-content {
  width: 360px;
  display: flex;
  flex-direction: column;
  height: 100%;
}

/* ---- Header with tabs ---- */
.assistant-header {
  height: 40px;
  padding: 0 var(--space-2) 0 0;
  display: flex;
  align-items: center;
  justify-content: space-between;
  border-bottom: 1px solid var(--color-border-light);
  flex-shrink: 0;
}

.tab-bar {
  display: flex;
  height: 100%;
}

.tab-btn {
  padding: 0 var(--space-3);
  border: none;
  background: transparent;
  font-size: var(--font-size-sm);
  font-weight: 500;
  color: var(--color-text-secondary);
  cursor: pointer;
  position: relative;
  transition: color var(--transition-fast);
}

.tab-btn:hover {
  color: var(--color-text-primary);
}

.tab-btn.active {
  color: var(--color-primary);
  font-weight: 600;
}

.tab-btn.active::after {
  content: '';
  position: absolute;
  bottom: 0;
  left: var(--space-3);
  right: var(--space-3);
  height: 2px;
  background: var(--color-primary);
  border-radius: 1px;
}

.close-x {
  font-size: 18px;
  line-height: 1;
  color: var(--color-text-secondary);
}

/* ---- Body ---- */
.assistant-body {
  flex: 1;
  min-height: 0;
  overflow: hidden;
}

.tab-pane {
  height: 100%;
  display: flex;
  flex-direction: column;
}

/* ---- Rewrite pane ---- */
.rewrite-pane {
  height: 100%;
}

.rewrite-input-area {
  padding: var(--space-3);
  display: flex;
  flex-direction: column;
  flex-shrink: 0;
  border-bottom: 1px solid var(--color-border-light);
  max-height: 60%;
  overflow-y: auto;
}

.rewrite-input-area > * + * {
  margin-top: var(--space-2);
}

/* Quick prompt chips */
.rewrite-tip {
  font-size: 12px;
  color: var(--color-primary);
  background: var(--color-primary-lighter);
  padding: 6px 10px;
  border-radius: var(--radius-md);
  line-height: 1.5;
}

.rewrite-tip strong {
  font-weight: 600;
}
.quick-prompts {
  display: flex;
  flex-wrap: wrap;
}

.quick-prompts > * + * {
  margin-left: 6px;
}

.quick-chip {
  display: inline-block;
  padding: 3px 10px;
  border: 1px solid var(--color-border);
  border-radius: 12px;
  background: var(--color-surface);
  font-size: 12px;
  color: var(--color-text-secondary);
  cursor: pointer;
  transition: all var(--transition-fast);
  white-space: nowrap;
  line-height: 1.6;
}

.quick-chip:hover {
  border-color: var(--color-primary);
  color: var(--color-primary);
  background: var(--color-primary-lighter);
}

.quick-chip.active {
  border-color: var(--color-primary);
  background: var(--color-primary-lighter);
  color: var(--color-primary);
  font-weight: 500;
}

.quick-chip:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

/* Textarea */
.rewrite-textarea :deep(.el-textarea__inner) {
  min-height: 72px !important;
  line-height: 1.6;
}

/* Action buttons */
.rewrite-actions {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
}

.rewrite-actions > * + * {
  margin-left: var(--space-2);
}

.rewrite-options {
  display: flex;
  margin-top: var(--space-1);
}

.rewrite-options > * + * {
  margin-left: var(--space-3);
}

/* ---- Preview area ---- */
.rewrite-preview-area {
  flex: 1;
  min-height: 0;
  display: flex;
  flex-direction: column;
  overflow: hidden;
}

.preview-empty-wrap {
  flex: 1;
  display: flex;
  align-items: center;
  justify-content: center;
  padding: var(--space-3);
}

.preview-header {
  display: flex;
  align-items: center;
  padding: var(--space-2) var(--space-3);
  background: var(--color-primary-lighter);
  font-size: var(--font-size-xs);
  color: var(--color-primary);
  flex-shrink: 0;
}

.preview-header > * + * {
  margin-left: 6px;
}

.preview-done {
  color: var(--color-success);
}

.preview-content {
  flex: 1;
  min-height: 0;
  padding: var(--space-3);
  overflow-y: auto;
  font-size: 13px;
  line-height: 1.8;
  white-space: pre-wrap;
  color: var(--color-text-primary);
}

/* ---- Props pane ---- */
.props-pane {
  padding: var(--space-3);
  overflow-y: auto;
}

.props-pane > * + * {
  margin-top: var(--space-3);
}

.props-form {
  padding: var(--space-3);
  border-radius: var(--radius-md);
}

.props-form :deep(.el-form-item) {
  margin-bottom: 12px;
}

.props-form :deep(.el-form-item__label) {
  font-size: 13px;
  padding-bottom: 4px;
}

.doc-type-selector {
  margin-bottom: var(--space-3);
}

.doc-type-label {
  display: block;
  font-size: 13px;
  font-weight: 500;
  color: var(--color-text-secondary);
  margin-bottom: 4px;
}

/* ── 排版模板入口卡：左侧迷你纸片预览 + 右侧名称/提示 ── */
.tpl-entry {
  display: flex;
  align-items: stretch;
  gap: var(--space-2);
  width: 100%;
  padding: var(--space-2);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-md);
  background: var(--color-surface);
  cursor: pointer;
  transition: all var(--transition-fast);
  text-align: left;
}

@supports not (gap: 1px) {
  /* ── 排版模板入口卡：左侧迷你纸片预览 + 右侧名称/提示 ── */
  .tpl-entry > * + * {
    margin-left: var(--space-2);
  }
}

.tpl-entry:hover:not(:disabled) {
  border-color: var(--color-primary);
  box-shadow: 0 2px 8px rgba(0, 0, 0, 0.06);
}

.tpl-entry:disabled {
  cursor: not-allowed;
  opacity: 0.6;
}

.tpl-entry-thumb {
  width: 72px;
  flex-shrink: 0;
  aspect-ratio: 210 / 250;
  background: #fff;
  border: 1px solid var(--color-border-light);
  border-radius: 3px;
  overflow: hidden;
  padding: 4px;
}

/* 缩略预览：原始宽度布局后 transform 整体缩放（zoom+width 补偿在标准
   zoom 语义下会撑破容器导致标题偏移，transform 不参与布局故对齐保持） */
.tpl-entry-scale {
  --pv-scale: 0.34;
  width: calc(100% / var(--pv-scale));
  transform: scale(var(--pv-scale));
  transform-origin: top left;
  color: #303133;
}

.tpl-entry-scale h1,
.tpl-entry-scale h2,
.tpl-entry-scale p {
  margin: 0;
  overflow: hidden;
  white-space: nowrap;
  text-overflow: ellipsis;
}

.tpl-entry-info {
  display: flex;
  flex-direction: column;
  justify-content: center;
  gap: 4px;
  min-width: 0;
}

@supports not (gap: 1px) {
  .tpl-entry-info > * + * {
    margin-top: 4px;
  }
}

.tpl-entry-name {
  font-size: var(--font-size-base);
  font-weight: 600;
  color: var(--color-text-primary);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.tpl-entry-hint {
  font-size: var(--font-size-xs);
  color: var(--color-text-placeholder);
}

.numbering-hint {
  font-size: 12px;
  color: var(--color-text-placeholder);
  line-height: 1.5;
  margin-top: 4px;
}

.section-divider :deep(.el-divider__text) {
  font-size: 13px;
  font-weight: 600;
  color: var(--color-text-secondary);
}

.margin-grid {
  display: grid;
  grid-template-columns: 1fr 1fr;
  grid-column-gap: 8px;
  grid-row-gap: 8px;
}

/* 页边距框：cm 单位盖在输入框内右缘（避开步进箭头），同工具栏做法；
   field 按内容收缩，绝对定位的 right 锚点才对齐输入框边缘 */
.margin-field {
  position: relative;
  display: flex;
  align-items: center;
  width: fit-content;
}

.margin-field > * + * {
  margin-left: 6px;
}

.margin-field .el-input-number {
  width: 112px;
}

.margin-field .el-input-number :deep(.el-input__inner) {
  padding-left: 4px !important;
  padding-right: 24px !important;
  text-align: left !important;
}

.margin-label {
  font-size: 13px;
  color: var(--color-text-secondary);
  min-width: 14px;
}

.margin-unit {
  position: absolute;
  right: 36px;
  font-size: 12px;
  color: var(--color-text-secondary);
  pointer-events: none;
}

/* ---- Versions pane ---- */
.versions-pane {
  overflow-y: auto;
}

.version-empty-wrap {
  flex: 1;
  display: flex;
  align-items: center;
  justify-content: center;
  padding: var(--space-4);
}

.compare-bar {
  display: flex;
  align-items: center;
  padding: 8px 12px;
  background: var(--color-primary-lighter);
  border-bottom: 1px solid var(--color-border);
  font-size: 13px;
  position: sticky;
  top: 0;
  z-index: 1;
}

.compare-bar > * + * {
  margin-left: 8px;
}

.version-list {
  padding: var(--space-3);
}

.version-item {
  padding: 12px;
  border: 1px solid var(--color-border);
  border-radius: var(--radius-md);
  margin-bottom: 8px;
  background: var(--color-surface);
  box-shadow: var(--shadow-sm);
}

.version-item.selected {
  border-color: var(--color-primary);
  background: var(--color-primary-lighter);
}

.version-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 8px;
}

.version-info {
  display: flex;
  align-items: center;
}

.version-info > * + * {
  margin-left: 8px;
}

.version-number {
  font-weight: 600;
  font-size: var(--font-size-base);
  color: var(--color-text-primary);
}

.version-time {
  font-size: var(--font-size-xs);
  color: var(--color-text-placeholder);
}

.version-summary {
  font-size: var(--font-size-xs);
  color: var(--color-text-secondary);
  margin-bottom: 8px;
}

.version-actions {
  display: flex;
  align-items: center;
}

.version-actions > * + * {
  margin-left: 8px;
}

.version-preview {
  max-height: 500px;
  overflow-y: auto;
  padding: 16px;
  border: 1px solid var(--color-border);
  border-radius: var(--radius-md);
  background: var(--color-surface);
  font-family: '仿宋_GB2312', serif;
  font-size: 14pt;
  line-height: 28pt;
}

/* ---- Collapsed handle ---- */
.assistant-handle {
  width: 28px;
  height: 100%;
  background: var(--color-surface);
  border: none;
  border-left: 1px solid var(--color-border);
  color: var(--color-text-secondary);
  writing-mode: vertical-rl;
  letter-spacing: 6px;
  cursor: pointer;
  font-size: var(--font-size-sm);
  padding: var(--space-3) 0;
  transition: all var(--transition-fast);
}

.assistant-handle:hover {
  background: var(--color-primary-lighter);
  color: var(--color-primary);
}

/* ── Format rules editing ── */

.format-collapse {
  border: none;
  margin-bottom: 12px;
}

.format-collapse :deep(.el-collapse-item__header) {
  font-size: 13px;
  font-weight: 500;
  color: var(--color-text-primary);
  height: 36px;
  line-height: 36px;
  border-bottom: 1px solid var(--color-border-light);
}

.format-collapse :deep(.el-collapse-item__wrap) {
  border-bottom: none;
}

.format-collapse :deep(.el-collapse-item__content) {
  padding: 8px 0;
}

.lh-unit {
  margin-left: 8px;
  font-size: 12px;
  color: var(--color-text-secondary);
  white-space: nowrap;
}
.format-field-row {
  display: flex;
  align-items: center;
  margin-bottom: 8px;
}

.format-field-row > label {
  font-size: 12px;
  color: var(--color-text-secondary);
  width: 60px;
  flex-shrink: 0;
}

.format-field-row .el-input,
.format-field-row .el-select {
  flex: 1;
}

.format-field-row .el-select .el-input.is-focus .el-input__wrapper {
  box-shadow: 0 0 0 1px var(--el-border-color) inset !important;
}

.format-field-row .el-select *:focus-visible {
  outline: none;
}

.format-action-row {
  display: flex;
  margin-bottom: 12px;
}

.format-action-row > * + * {
  margin-left: var(--space-2);
}

.format-template-hint {
  font-size: 12px;
  line-height: 1.6;
  color: var(--color-text-secondary);
  padding: 8px 2px;
}
.customized-hint {
  font-size: 12px;
  color: var(--color-primary);
  margin-top: 4px;
}

.font-size-alias {
  float: right;
  color: var(--color-text-secondary);
  font-size: 12px;
}

/* ── 成分识别入口行 + 元素段内的识别块列表 ── */
.format-recog {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-bottom: 8px;
}

@supports not (gap: 1px) {
  /* ── 成分识别入口行 + 元素段内的识别块列表 ── */
  .format-recog > * + * {
    margin-left: 8px;
  }
}
.format-recog__hint {
  flex: 1;
  min-width: 0;
  font-size: 12px;
  line-height: 1.5;
  color: var(--color-text-secondary);
}
.section-blocks {
  display: flex;
  flex-direction: column;
  gap: 4px;
  margin-bottom: 10px;
  padding: 6px 8px;
  background: var(--color-primary-lighter, #f4f7fb);
  border-radius: var(--radius-md, 6px);
}

@supports not (gap: 1px) {
  .section-blocks > * + * {
    margin-top: 4px;
  }
}
.section-block {
  display: flex;
  align-items: center;
  gap: 6px;
}

@supports not (gap: 1px) {
  .section-block > * + * {
    margin-left: 6px;
  }
}
.section-block__tag {
  flex: none;
  font-size: 11px;
  line-height: 18px;
  padding: 0 4px;
  border-radius: 3px;
  background: var(--color-surface, #fff);
  color: var(--color-primary);
}
.section-block__text {
  flex: 1;
  min-width: 0;
  font-size: 12px;
  color: var(--color-text-regular, var(--color-text));
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
</style>
