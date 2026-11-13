<template>
  <div ref="rootEl" class="gov-tiptap-wrapper">
    <!-- WPS 式选项卡工具栏：左列「返回列表」竖排大按钮（带文件菜单），选项卡分类（开始/插入/页面/审阅/视图/表格/图片），功能区分组排列、高频功能大按钮 -->
    <EditorRibbon
      v-if="!readonly"
      :st="ribbonSt"
      @back-list="emit('back-list')"
      @save-doc="emit('save-doc')"
      @finalize-doc="emit('finalize-doc')"
      @update:doc-title="emit('update:doc-title', $event)"
      @request-page-layout="emit('request-page-layout')"
      @open-red-header="emit('open-red-header')"
      @set-numbering-mode="emit('set-numbering-mode', $event)"
      @toggle-review="emit('toggle-review')"
      @update:track-mode="emit('update:track-mode', $event)"
      @update:view-mode="emit('update:view-mode', $event)"
      @accept-all-changes="emit('accept-all-changes')"
      @reject-all-changes="emit('reject-all-changes')"
      @toggle-outline="emit('toggle-outline')"
      @open-right-panel="emit('open-right-panel', $event)"
      @toggle-immersive="emit('toggle-immersive')"
      @toggle-status-bar="emit('toggle-status-bar')"
      @update:text-color-open="textColorOpen = $event"
      @update:highlight-color-open="highlightColorOpen = $event"
      @update:link-popover-open="linkPopoverOpen = $event"
      @update:link-url="linkUrl = $event"
      @update:doc-stats-open="docStatsOpen = $event"
      @update:image-border-open="imageBorderOpen = $event"
    >
      <!-- 宿主动作区（页签行最右端）：协同在线人数/成员管理、保存至源文档等页面级动作注入点 -->
      <template v-if="$slots.actions" #actions><slot name="actions" /></template>
    </EditorRibbon>
    <div class="gov-tiptap-body">
      <div class="gov-tiptap-scroll" @scroll="onEditorScroll">
        <div ref="pagesEl" class="gov-tiptap-pages" :class="[{ 'continue-numbering': numberingMode === 'continue' }, ...(isCollab ? ['is-flat'] : []), ...headingNumberingClasses]" :style="paperStyle">
          <EditorContent v-if="editor" :editor="editor" class="gov-tiptap-editor" />
          <WatermarkOverlay :page-count="layoutStats.pageCount" :tops="isCollab && collabSheetTops.length ? collabSheetTops : undefined" />
          <!-- 页眉/页脚/页码覆盖层：独立于 PM 页面 DOM（PM 属性对账会剥掉外来属性），双击可原地编辑；
               依赖分页页面 DOM。协同模式的页眉页脚/页码由派生分页引擎的纸张覆盖层只读自绘
               （编辑走宿主的页眉页脚设置面板），不挂本组件 -->
          <PageChromeOverlay v-if="!isCollab" ref="chromeOverlayRef" :container="pagesEl" :layout="pageLayout" :readonly="readonly || diffMode" @update:layout="onChromeLayoutUpdate" @editing-change="chromeEditing = $event" />
          <slot name="diff-overlay" />
        </div>
      </div>
      <!-- 右侧栏插槽：与滚动区同排（工具栏下方），不占用工具栏右侧位置 -->
      <slot name="rail" />
    </div>
    <!-- 查找替换面板（复用 FindReplacePanel UI） -->
    <FindReplacePanel v-model:search-term="frSearch" v-model:replace-term="frReplace" v-model:case-sensitive="frCase" v-model:show-replace="frShow" v-model:use-regex="frRegex" v-model:whole-word="frWhole" v-model:scope="frScope" :is-active="fr.isActive.value" :matches="fr.matches.value" :current-match-index="fr.currentMatchIndex.value" :readonly="readonly" @search="onFrSearch" @navigate="onFrNavigate" @replace="onFrReplace" @replace-all="onFrReplaceAll" @toggle="fr.toggle" />

    <!-- 选择性粘贴：按剪贴板实际内容提供可用变体（WPS 同构） -->
    <el-dialog v-model="selectivePasteVisible" title="选择性粘贴" width="340px" append-to-body>
      <el-radio-group v-model="selectivePasteKind" class="tb-selective-paste">
        <el-radio value="rich" :disabled="!pasteCap.hasHtml">保留源格式</el-radio>
        <el-radio value="merge" :disabled="!pasteCap.hasHtml">合并格式（沿用光标处文字格式）</el-radio>
        <el-radio value="text" :disabled="!pasteCap.hasText">纯文本</el-radio>
        <el-radio value="image" :disabled="!pasteCap.hasImage">图片（剪贴板中的位图）</el-radio>
      </el-radio-group>
      <template #footer>
        <el-button size="small" @click="selectivePasteVisible = false">取消</el-button>
        <el-button size="small" type="primary" @click="confirmSelectivePaste">粘贴</el-button>
      </template>
    </el-dialog>
    <!-- 字体/段落详细设置对话框：表单草稿与预览在 parts/ 子组件，应用逻辑留在本组件 -->
    <FontDialog ref="fontDialogRef" v-model:visible="fontDialogVisible" @apply="applyFontDialog" @clear="clearInlineStyle" />
    <ParaDialog ref="paraDialogRef" v-model:visible="paraDialogVisible" @apply="applyParaDialog" />
    <!-- 表格属性对话框：清单多选 + 列宽/行高，自包含组件（阶段1 分散化） -->
    <TablePropsDialog v-model="tablePropsVisible" :editor="editor" @distribute="distributeColumns" />
    <!-- 选中浮层：AI 改写入口（替代 GovWangEditor hover-bar）；修订模式下与 AI 改写互斥；
         嵌入模式无账号体系（AI 接口需登录态），整体隐藏 -->
    <Teleport to="body">
      <button v-if="aiBtnVisible && !aiPopoverVisible && !readonly && !trackChanges && !embedMode && !isCollab" class="ai-quick-btn" :style="aiBtnStyle" title="AI 改写" @mousedown.prevent="openAiPopover">
        <el-icon><Bot /></el-icon>
        <span>AI 改写</span>
      </button>
    </Teleport>
    <AiRewritePopover :visible="aiPopoverVisible" :selected-text="selectedText" :anchor-rect="selRect" @close="aiPopoverVisible = false" @replace="onAiReplace" @insert="onAiInsert" />
    <!-- 修订右键菜单：逐个接受 / 拒绝 -->
    <Teleport to="body">
      <ContextMenu v-if="objectContextMenu" :items="objectMenuItems" :x="fixedCoord(objectContextMenu.x)" :y="fixedCoord(objectContextMenu.y)" @select="onObjectMenuSelect" />
      <ContextMenu v-if="editorContextMenu" :items="editorContextMenuItems" :x="fixedCoord(editorContextMenu.x)" :y="fixedCoord(editorContextMenu.y)" @select="onEditorContextMenuSelect" />
      <div v-if="trackMenu" class="track-context-menu" :style="{ left: fixedCoord(trackMenu.x) + 'px', top: fixedCoord(trackMenu.y) + 'px' }" @mousedown.stop>
        <button class="track-context-menu__item" @click="applyTrackMenu('accept')">接受该修订</button>
        <button class="track-context-menu__item track-context-menu__item--danger" @click="applyTrackMenu('reject')">拒绝该修订</button>
      </div>
      <div v-if="trackBar" class="track-review-bar" :style="{ left: fixedCoord(trackBar.x) + 'px', top: fixedCoord(trackBar.y) + 'px' }" @mousedown.stop>
        <span class="track-review-bar__count">修订 {{ trackBar.index + 1 }}/{{ trackBar.total }}</span>
        <button class="track-review-bar__button" title="上一处修订" :disabled="trackBar.total < 2" @click="navigateTrack(-1)">
          <el-icon><Back /></el-icon>
        </button>
        <button class="track-review-bar__button" title="下一处修订" :disabled="trackBar.total < 2" @click="navigateTrack(1)">
          <el-icon><Right /></el-icon>
        </button>
        <button class="track-review-bar__button track-review-bar__button--accept" title="接受该修订" @click="applyTrackBar('accept')">
          <el-icon><CheckIcon /></el-icon>
        </button>
        <button class="track-review-bar__button track-review-bar__button--reject" title="拒绝该修订" @click="applyTrackBar('reject')">
          <el-icon><CloseIcon /></el-icon>
        </button>
      </div>
      <!-- 粘贴选项胶囊：富文本粘贴后浮现在插入点旁，可切换保留格式/仅文本 -->
      <div v-if="pasteChoice" class="paste-choice-pill" :style="{ left: fixedCoord(pasteChoice.x) + 'px', top: fixedCoord(pasteChoice.y) + 'px' }" @mousedown.stop>
        <span class="paste-choice-pill__label">粘贴选项</span>
        <button type="button" class="paste-choice-pill__btn" :class="{ 'is-active': pasteChoice.applied === 'html' }" @click="applyPasteChoice('html')">保留格式</button>
        <button type="button" class="paste-choice-pill__btn" :class="{ 'is-active': pasteChoice.applied === 'text' }" @click="applyPasteChoice('text')">仅文本</button>
        <button type="button" class="paste-choice-pill__close" title="关闭" @click="pasteChoice = null">×</button>
      </div>
      <!-- 表格悬浮工具条已移除：常用操作在「表格」页签与右键菜单（原悬浮条
           遮挡正文且与页签功能完全重复） -->
      <!-- 图片操作集中在右键菜单与属性面板：选中图片只呈现四角缩放手柄（对齐 WPS） -->
      <!-- 图片缩放手柄：四角常驻（锁定时等比）；解锁纵横比后增加四边中点可单轴拉伸 -->
      <template v-if="imageResizeHandle && !readonly && !diffMode">
        <div v-for="c in RESIZE_CORNERS" :key="c" class="image-resize-handle" :class="`image-resize-handle--${c}`" :style="{ left: fixedCoord(imageResizeHandle[c].x - 7) + 'px', top: fixedCoord(imageResizeHandle[c].y - 7) + 'px' }" title="拖拽缩放图片" @mousedown.stop.prevent="startImageResize($event, c)"></div>
        <template v-if="!imageResizeHandle.locked">
          <div v-for="edge in RESIZE_EDGES" :key="edge" class="image-resize-handle image-resize-handle--edge" :class="`image-resize-handle--${edge}`" :style="{ left: fixedCoord(imageResizeHandle[edge].x - 6) + 'px', top: fixedCoord(imageResizeHandle[edge].y - 6) + 'px' }" title="拖拽单轴拉伸" @mousedown.stop.prevent="startImageResize($event, edge)"></div>
        </template>
      </template>
      <!-- 图片属性面板 + 题注飞出层：呈现与草稿收集在 parts 子组件，动作交回宿主写 PM -->
      <ImagePropertiesPanel
        :open="imagePropertiesOpen && !readonly && !diffMode"
        :anchor-rect="propsAnchorRect"
        :drafts="imagePanelDrafts"
        :readonly="readonly"
        :diff-mode="diffMode"
        @close="closeImageProperties"
        @apply-caption-enabled="applyCaptionEnabled"
        @set-align="setImageAlignFromPanel"
        @apply-width="applyImageWidth"
        @apply-height="applyImageHeight"
        @apply-lock="applyImageLockAspect"
        @apply-alt="applyImageAlt"
        @apply-caption="applyImageCaption"
        @apply-caption-style="applyImageCaptionStyle"
      />
    </Teleport>
  </div>
</template>

<script setup lang="ts">
import { copyTextToClipboard } from '../../utils/clipboard'

import { computed, defineComponent, h, reactive, ref, toRefs, watch, watchEffect, onBeforeUnmount, onMounted, nextTick, type CSSProperties } from 'vue'
import { Extension, Mark, Node, type Editor as CoreEditor } from '@tiptap/core'
import { EditorContent, useEditor } from '@tiptap/vue-3'
import type { WebsocketProvider } from 'y-websocket'
import * as Y from 'yjs'
import type { BlockWritePermissions } from './blockPermissionUtils'
import Collaboration from '@tiptap/extension-collaboration'
import CollaborationCursor from '@tiptap/extension-collaboration-cursor'
import { BlockAttributes, createBlockPermissionGuard } from './blockPermissionExtension'
import StarterKit from '@tiptap/starter-kit'
import BulletList from '@tiptap/extension-bullet-list'
import OrderedList from '@tiptap/extension-ordered-list'
import ListItem from '@tiptap/extension-list-item'
import Underline from '@tiptap/extension-underline'
import Color from '@tiptap/extension-color'
import Highlight from '@tiptap/extension-highlight'
import Image from '@tiptap/extension-image'
import TextStyle from '@tiptap/extension-text-style'
import Table from '@tiptap/extension-table'
import TableRow from '@tiptap/extension-table-row'
import TableCell from '@tiptap/extension-table-cell'
import TableHeader from '@tiptap/extension-table-header'
import Link from '@tiptap/extension-link'
import { Fragment, Slice } from '@tiptap/pm/model'
import type { Mark as ProseMirrorMark, Node as ProseMirrorNode, ResolvedPos } from '@tiptap/pm/model'
import type { EditorView } from '@tiptap/pm/view'
import { CellSelection, TableMap, cellAround } from '@tiptap/pm/tables'
import { NodeSelection, Plugin, TextSelection, type EditorState, type Transaction } from '@tiptap/pm/state'
import { ElMessage, ElMessageBox } from 'element-plus'
import { RefreshLeft, RefreshRight, Picture, Minus, Brush, Back, Right, Menu, Check as CheckIcon, Close as CloseIcon, Refresh, EditPen, FullScreen, Setting, Delete, Grid, Scissor, CopyDocument, DocumentCopy as ClipboardIcon } from '@element-plus/icons-vue'
import { Bot, Ruler, WandSparkles, Eraser, Type } from 'lucide-vue-next'
// AI 改写用 Lucide Bot、格式排版用 Lucide WandSparkles，与 EditorPage 右侧栏共用标准图标
import { editorHttp } from '../../api/client'
import { compressImageFile, formatFileSize, loadImageMeta } from '@zhishu/editor/utils/imageCompress'
import WatermarkOverlay from '@zhishu/editor/ui/WatermarkOverlay.vue'
import { useEditorWatermark } from '../../composables/editorRuntime'
import PageChromeOverlay from './PageChromeOverlay.vue'
import { computeHeadingNumbering, numberingClassSuffix, numberingConfigFromRules } from '@zhishu/editor'
import { GovBlockFontStyle } from '../../extensions/blockFontStyle'
import { extractH1Title } from '@zhishu/editor/utils/titleExtract'
import AiRewritePopover from './shared/AiRewritePopover.vue'
import { FindReplacePanel } from '@zhishu/editor'
import { useFindReplaceTiptap } from './useFindReplaceTiptap'
import { buildInlineStyleMap, styleToInlineAttr } from './shared/templateCssBuilder'
import { GBT9704_DEFAULT_RULES } from './shared/govStyles'
import { expectedStyleForRole, govRoleRuleKey, promoteBlockTag, recognizeGovComponents, stripLeadingOrdinal, type GovComponentRole } from './govDocStructure'
import { structureProfileOf, FONT_OPTIONS, type GovStructureProfile } from '../../api/modules/formatTemplate'
import { FORMAT_CATEGORY_LABEL, FORMAT_PROFILE_LABEL, runFormatCheck, type FormatCheckIssue } from './formatCheck'
import type { FormatStyleRules, ElementStyle } from '../../api/modules/formatTemplate'
import { CommentMark } from '../../extensions/comment'
import { TrackChange, createTrackChangePlugin, trackChangeKey, resolveTrackedHtml } from '../../extensions/trackChanges'
import { cleanPastedHtml, isWordHtml, plainTextToHtml } from './pasteClean'
import { normalizeWordHeadings, normalizeWordLists } from './wordPasteNormalize'
import { useTrackChanges } from './parts/useTrackChanges'
import ContextMenu, { type ContextMenuItem } from './ContextMenu.vue'
import { GovPageBreak, GovSectionBreak, PaginationPage, PaginationParagraph } from '../../extensions/paginationPage'
import { LineHeight } from '../../extensions/lineHeight'
import { GovTextAlign } from '../../extensions/textAlign'
import { createPaginationPlugin, createPaginationHistory, isBlankParagraph, type PaginationStats } from '../../extensions/paginationEngine'
import { buildBandedPagedHtml, createCollabPaginationPlugin, type CollabPaginationStatsPayload } from '../../extensions/collabPaginationEngine'
import { DEFAULT_SECTION_ID, PAGE_SIZE_PRESETS, createDefaultSectionGeometry, decoratePagedHtml, ensurePageSection, mmToPxNumber, normalizePageLayout, removePageSection, resolvePaperDimensions, writePageChromeContent, type PageLayout, type PageNumberFormat, type PageNumberSetting, type PageSectionGeometry } from '../../extensions/pageLayout'
import { DEFAULT_MARGINS, GB_T_MARGINS } from '@zhishu/editor'
import {
  RibbonTabKey,
  AlignLeftIcon,
  AlignCenterIcon,
  AlignRightIcon,
  AlignJustifyIcon,
  TableHeaderIcon,
  TableRowAddAboveIcon,
  TableRowDeleteIcon,
  TableColumnDeleteIcon,
  CellAlignTopIcon,
  CellAlignMiddleIcon,
  CellAlignBottomIcon,
  AutofitWindowIcon,
  TransposeIcon,
  LinkIcon,
  SelectAllIcon,
  ORDERED_LIST_STYLES,
  ListStyle,
  TableBorderPreset,
  TABLE_SHADE_COLORS,
  ImageAlignment,
  ImageWrapMode,
  ImageRotation,
  ImagePictureStyle,
  ImageBorderStyle,
  ImageBorderWidth,
  ImageFlip,
  IMAGE_BORDER_DEFAULT_WIDTH,
  IMAGE_BORDER_DEFAULT_COLOR,
  IMAGE_BORDER_STYLES,
  MARGIN_PRESETS,
  MarginPresetKey,
  PAPER_SIZE_PRESETS,
  TableMenuKind,
  PasteVariant,
} from './parts/ribbonKit'
import EditorRibbon from './parts/EditorRibbon.vue'
import { FONT_FAMILIES, FONT_SIZES, HEADINGS, HIGHLIGHT_COLOR_PRESETS, LINE_HEIGHTS, PT_TO_PX, TEXT_COLOR_PRESETS, getSelectionStyleElement as getSelectionStyleElementIn, normalizeFontFamilyForSelect, normalizeFontSizeForSelect, normalizeLineHeightForSelect } from '../../utils/fontEcho'
import { useOutlineScrollSpy } from '@zhishu/editor/composables/useOutlineScrollSpy'
import { useUiZoom } from '@zhishu/editor/composables/useUiZoom'
import { useSelectionAiOverlay } from '@zhishu/editor/composables/useSelectionAiOverlay'
import { CELL_STYLE_ATTRS, GOV_ROW_ATTRS, GOV_TABLE_ATTRS, PAGINATION_CELL_ATTRS } from '../../extensions/table/govTableAttrs'
import { forEachTableCell, readTableColumnWidthsPx, writeChainColwidths } from '../../extensions/table/tableGrid'
import { useTableCommands } from '@zhishu/editor/composables/useTableCommands'
import TablePropsDialog from './parts/TablePropsDialog.vue'
import TableGridPicker from './parts/TableGridPicker.vue'
import FontDialog from './parts/FontDialog.vue'
import ParaDialog from './parts/ParaDialog.vue'
import ColorPanel from './parts/ColorPanel.vue'
import SymbolPalette from './parts/SymbolPalette.vue'
import ImagePropertiesPanel from './parts/ImagePropertiesPanel.vue'
import type { FontDialogDraft } from './parts/FontDialog.vue'
import type { ParaDialogPatch } from './parts/ParaDialog.vue'
import { buildTableContextMenuItems, type TableMenuHandlers, type TableMenuIcons } from './parts/tableContextMenu'
import { buildEditorContextMenuItems, type EditorContextMenuHandlers, type EditorContextMenuIcons, type EditorContextMenuGates } from './parts/editorContextMenu'

const GovImage = Image.extend({
  name: 'image',
  parseHTML() {
    return [
      // 题注是 attrs 的展示层：重载解析时忽略 figcaption 子树，
      // 否则其文本会被解析成图片后的独立段落（保存再打开题注下多一行字）
      { tag: 'figcaption', ignore: true },
      // 显式匹配全部 img（含 data: URI）。基类 allowBase64:false 时的
      // `img[src]:not([src^="data:"])` 会把 base64 内联图静默丢弃——嵌入页插图
      // 与 DOCX 导入图片正是 data URI，保存再打开即「图片消失」且被自动暂存固化
      { tag: 'img[src]' },
    ]
  },
  addAttributes() {
    return {
      ...this.parent?.(),
      caption: { default: '', parseHTML: element => element.getAttribute('data-caption-text') || element.getAttribute('data-caption') || element.parentElement?.getAttribute('data-caption-text') || element.parentElement?.querySelector('figcaption')?.getAttribute('data-caption-text') || '', renderHTML: attributes => (attributes.caption ? { 'data-caption-text': attributes.caption } : {}) },
      captionLabel: { default: '图', parseHTML: element => element.getAttribute('data-caption-label') || element.parentElement?.getAttribute('data-caption-label') || '图', renderHTML: attributes => ({ 'data-caption-label': attributes.captionLabel || '图' }) },
      captionNumber: { default: null, parseHTML: element => element.getAttribute('data-caption-number') || element.parentElement?.getAttribute('data-caption-number') || null, renderHTML: attributes => (attributes.captionNumber ? { 'data-caption-number': attributes.captionNumber } : {}) },
      captionPosition: { default: 'below', parseHTML: element => element.getAttribute('data-caption-position') || element.parentElement?.getAttribute('data-caption-position') || 'below', renderHTML: attributes => ({ 'data-caption-position': attributes.captionPosition || 'below' }) },
      captionAutoNumber: { default: true, parseHTML: element => (element.getAttribute('data-caption-auto') || element.parentElement?.getAttribute('data-caption-auto')) !== 'false', renderHTML: attributes => ({ 'data-caption-auto': String(attributes.captionAutoNumber !== false) }) },
      // 题注文字格式：默认走 CSS（小五号黑体），设置后以 data 属性 + 内联样式落到 figcaption
      captionFontFamily: { default: null, parseHTML: element => element.getAttribute('data-caption-font') || element.parentElement?.getAttribute('data-caption-font') || null, renderHTML: attributes => (attributes.captionFontFamily ? { 'data-caption-font': attributes.captionFontFamily } : {}) },
      captionFontSize: { default: null, parseHTML: element => element.getAttribute('data-caption-size') || element.parentElement?.getAttribute('data-caption-size') || null, renderHTML: attributes => (attributes.captionFontSize ? { 'data-caption-size': attributes.captionFontSize } : {}) },
      captionBold: { default: false, parseHTML: element => (element.getAttribute('data-caption-bold') || element.parentElement?.getAttribute('data-caption-bold')) === 'true', renderHTML: attributes => (attributes.captionBold ? { 'data-caption-bold': 'true' } : {}) },
      captionItalic: { default: false, parseHTML: element => (element.getAttribute('data-caption-italic') || element.parentElement?.getAttribute('data-caption-italic')) === 'true', renderHTML: attributes => (attributes.captionItalic ? { 'data-caption-italic': 'true' } : {}) },
      alignment: { default: 'center', parseHTML: element => element.getAttribute('data-align') || element.parentElement?.getAttribute('data-align') || 'center', renderHTML: attributes => ({ 'data-align': attributes.alignment || 'center' }) },
      width: { default: null, parseHTML: element => Number(element.getAttribute('width')) || null, renderHTML: attributes => (attributes.width ? { width: attributes.width } : {}) },
      height: { default: null, parseHTML: element => Number(element.getAttribute('height')) || null, renderHTML: attributes => (attributes.height ? { height: attributes.height } : {}) },
      originalWidth: { default: null, parseHTML: element => Number(element.getAttribute('data-original-width')) || null, renderHTML: attributes => (attributes.originalWidth ? { 'data-original-width': attributes.originalWidth } : {}) },
      originalHeight: { default: null, parseHTML: element => Number(element.getAttribute('data-original-height')) || null, renderHTML: attributes => (attributes.originalHeight ? { 'data-original-height': attributes.originalHeight } : {}) },
      lockAspect: { default: true, parseHTML: element => element.getAttribute('data-lock-aspect') !== 'false', renderHTML: attributes => ({ 'data-lock-aspect': String(attributes.lockAspect !== false) }) },
      wrapMode: { default: 'none', parseHTML: element => element.getAttribute('data-wrap') || element.parentElement?.getAttribute('data-wrap') || 'none', renderHTML: attributes => ({ 'data-wrap': attributes.wrapMode || 'none' }) },
      rotation: { default: 0, parseHTML: element => Number(element.getAttribute('data-rotation')) || Number(element.parentElement?.getAttribute('data-rotation')) || 0, renderHTML: attributes => ({ 'data-rotation': String(Number(attributes.rotation) || 0) }) },
      pictureStyle: { default: 'none', parseHTML: element => element.getAttribute('data-picture-style') || element.parentElement?.getAttribute('data-picture-style') || 'none', renderHTML: attributes => ({ 'data-picture-style': attributes.pictureStyle || 'none' }) },
      pictureBorderStyle: {
        default: 'none',
        parseHTML: element => {
          const value = element.getAttribute('data-picture-border-style') || element.parentElement?.getAttribute('data-picture-border-style')
          if (isImageBorderStyle(value)) return value
          const legacy = element.getAttribute('data-picture-style') || element.parentElement?.getAttribute('data-picture-style')
          return legacy === 'line' ? 'solid' : 'none'
        },
        renderHTML: attributes => ({ 'data-picture-border-style': attributes.pictureBorderStyle || 'none' }),
      },
      pictureBorderWidth: {
        default: '1px',
        parseHTML: element => normalizeImageBorderWidth(element.getAttribute('data-picture-border-width') || element.parentElement?.getAttribute('data-picture-border-width')),
        renderHTML: attributes => ({ 'data-picture-border-width': normalizeImageBorderWidth(attributes.pictureBorderWidth) }),
      },
      pictureBorderColor: {
        default: '#333f4e',
        parseHTML: element => normalizeImageBorderColor(element.getAttribute('data-picture-border-color') || element.parentElement?.getAttribute('data-picture-border-color')),
        renderHTML: attributes => ({ 'data-picture-border-color': normalizeImageBorderColor(attributes.pictureBorderColor) }),
      },
      flipHorizontal: { default: false, parseHTML: element => (element.getAttribute('data-flip-horizontal') || element.parentElement?.getAttribute('data-flip-horizontal')) === 'true', renderHTML: attributes => (attributes.flipHorizontal ? { 'data-flip-horizontal': 'true' } : {}) },
      flipVertical: { default: false, parseHTML: element => (element.getAttribute('data-flip-vertical') || element.parentElement?.getAttribute('data-flip-vertical')) === 'true', renderHTML: attributes => (attributes.flipVertical ? { 'data-flip-vertical': 'true' } : {}) },
      // 修订留痕（块级节点 mark 不生效，走 attrs 挂 figure）：type/作者/时间与文本留痕语义一致
      trackType: { default: null, parseHTML: element => element.getAttribute('data-track-change') || element.parentElement?.getAttribute('data-track-change') || null, renderHTML: attributes => (attributes.trackType ? { 'data-track-change': attributes.trackType } : {}) },
      trackAuthorId: { default: null, parseHTML: element => element.getAttribute('data-track-author-id') || element.parentElement?.getAttribute('data-track-author-id') || null, renderHTML: attributes => (attributes.trackAuthorId ? { 'data-track-author-id': attributes.trackAuthorId } : {}) },
      trackAuthorName: { default: null, parseHTML: element => element.getAttribute('data-track-author') || element.parentElement?.getAttribute('data-track-author') || null, renderHTML: attributes => (attributes.trackAuthorName ? { 'data-track-author': attributes.trackAuthorName } : {}) },
      trackTime: { default: null, parseHTML: element => element.getAttribute('data-track-time') || element.parentElement?.getAttribute('data-track-time') || null, renderHTML: attributes => (attributes.trackTime ? { 'data-track-time': attributes.trackTime } : {}) },
    }
  },
  renderHTML({ HTMLAttributes }) {
    const attrs = { ...HTMLAttributes }
    const caption = String(attrs['data-caption-text'] || '')
    const captionLabel = String(attrs['data-caption-label'] || '图')
    const captionNumber = String(attrs['data-caption-number'] || '')
    const captionPosition = attrs['data-caption-position'] || 'below'
    const captionAuto = attrs['data-caption-auto'] || 'true'
    const wrapMode = attrs['data-wrap'] === 'left' || attrs['data-wrap'] === 'right' ? attrs['data-wrap'] : 'none'
    const rotationValue = Number(attrs['data-rotation'])
    const rotation = rotationValue === 90 || rotationValue === 180 || rotationValue === 270 ? rotationValue : 0
    const legacyPictureStyle = attrs['data-picture-style'] === 'line' || attrs['data-picture-style'] === 'shadow' ? attrs['data-picture-style'] : 'none'
    const borderStyleValue = isImageBorderStyle(attrs['data-picture-border-style']) ? attrs['data-picture-border-style'] : 'none'
    const pictureBorderStyle = borderStyleValue === 'none' && legacyPictureStyle === 'line' ? 'solid' : borderStyleValue
    const pictureBorderWidth = normalizeImageBorderWidth(attrs['data-picture-border-width'])
    const pictureBorderColor = normalizeImageBorderColor(attrs['data-picture-border-color'])
    const pictureStyle = legacyPictureStyle === 'shadow' ? 'shadow' : 'none'
    const flipHorizontal = attrs['data-flip-horizontal'] === 'true'
    const flipVertical = attrs['data-flip-vertical'] === 'true'
    delete attrs['data-caption-text']
    delete attrs['data-caption-label']
    delete attrs['data-caption-number']
    delete attrs['data-caption-position']
    delete attrs['data-caption-auto']
    delete attrs['data-wrap']
    delete attrs['data-rotation']
    delete attrs['data-picture-style']
    delete attrs['data-picture-border-style']
    delete attrs['data-picture-border-width']
    delete attrs['data-picture-border-color']
    delete attrs['data-flip-horizontal']
    delete attrs['data-flip-vertical']
    const alignment = attrs['data-align'] || 'center'
    delete attrs['data-align']
    // 修订留痕 data 属性只挂 figure（块级节点的留痕载体），不落在 img 上
    const trackType = String(attrs['data-track-change'] || '')
    const trackAuthorId = String(attrs['data-track-author-id'] || '')
    const trackAuthorName = String(attrs['data-track-author'] || '')
    const trackTime = String(attrs['data-track-time'] || '')
    delete attrs['data-track-change']
    delete attrs['data-track-author-id']
    delete attrs['data-track-author']
    delete attrs['data-track-time']
    // 题注文字格式：落到 figcaption 的 data 属性 + 内联样式（默认走 CSS 小五号黑体）
    const captionFont = String(attrs['data-caption-font'] || '')
    const captionSize = String(attrs['data-caption-size'] || '')
    const captionBold = String(attrs['data-caption-bold'] || '') === 'true'
    const captionItalic = String(attrs['data-caption-italic'] || '') === 'true'
    delete attrs['data-caption-font']
    delete attrs['data-caption-size']
    delete attrs['data-caption-bold']
    delete attrs['data-caption-italic']
    const captionStyleParts: string[] = []
    if (captionFont) captionStyleParts.push(`font-family: ${captionFont}`)
    if (captionSize) captionStyleParts.push(`font-size: ${captionSize}`)
    if (captionBold) captionStyleParts.push('font-weight: 700')
    if (captionItalic) captionStyleParts.push('font-style: italic')
    // figure 收缩到图片宽度：题注随之只占图片宽（不再相对整行对齐），对齐由
    // figure 的 auto margin 承担（行内 inline-block 场景 auto 归零、由行的
    // text-align 接管，互不干扰）
    const imageTransforms = [`rotate(${rotation}deg)`]
    if (flipHorizontal) imageTransforms.push('scaleX(-1)')
    if (flipVertical) imageTransforms.push('scaleY(-1)')
    attrs.style = [String(attrs.style || ''), 'display:block', `width:${attrs.width ? `${attrs.width}px` : 'auto'}`, `height:${attrs.height ? `${attrs.height}px` : 'auto'}`, `transform: ${imageTransforms.join(' ')}`, 'transform-origin: center center'].filter(Boolean).join(';')
    // 题注仅在用户填写了文字时渲染——插入图片不默认带"图"字空题注
    const captionText = String(caption).trim() ? [captionLabel, captionNumber, caption].filter(Boolean).join(' ') : ''
    // 题注对齐跟随图片对齐：figure 已收缩到图片宽，text-align 在图片宽内左中右
    const captionNode = captionText
      ? [
          'figcaption',
          {
            'data-caption-text': caption,
            ...(captionFont ? { 'data-caption-font': captionFont } : {}),
            ...(captionSize ? { 'data-caption-size': captionSize } : {}),
            ...(captionBold ? { 'data-caption-bold': 'true' } : {}),
            ...(captionItalic ? { 'data-caption-italic': 'true' } : {}),
            style: [...captionStyleParts, `text-align: ${alignment}`].join('; '),
          },
          captionText,
        ]
      : null
    const figureAttrs = {
      class: 'gov-image-figure',
      'data-align': alignment,
      'data-wrap': wrapMode,
      'data-rotation': String(rotation),
      'data-picture-style': pictureStyle,
      'data-picture-border-style': pictureBorderStyle,
      'data-picture-border-width': pictureBorderWidth,
      'data-picture-border-color': pictureBorderColor,
      'data-flip-horizontal': String(flipHorizontal),
      'data-flip-vertical': String(flipVertical),
      // figure 为 border-box 且带 4px padding（CSS），宽度补偿 +8 保证内容区
      // 恰为图片宽——否则 img 的 max-width:100% 每轮渲染少吃 8px，resize
      // 以 clientWidth 为基准会循环递缩
      style: [`width:${attrs.width ? `${Number(attrs.width) + 8}px` : 'auto'}`, 'max-width:100%', `--gov-image-border-width:${pictureBorderWidth}`, `--gov-image-border-color:${pictureBorderColor}`, wrapMode === 'left' ? 'float:left;margin-left:0;margin-right:16px;clear:none' : wrapMode === 'right' ? 'float:right;margin-left:16px;margin-right:0;clear:none' : `margin-left:${alignment === 'left' ? '0' : 'auto'};margin-right:${alignment === 'right' ? '0' : 'auto'};clear:both`].join(';'),
      'data-caption-text': caption,
      'data-caption-label': captionLabel,
      'data-caption-number': captionNumber,
      'data-caption-position': captionPosition,
      'data-caption-auto': captionAuto,
      'data-original-width': attrs['data-original-width'] || '',
      'data-original-height': attrs['data-original-height'] || '',
      'data-lock-aspect': attrs['data-lock-aspect'] || 'true',
      ...(trackType ? { 'data-track-change': trackType, 'data-track-author-id': trackAuthorId, 'data-track-author': trackAuthorName, 'data-track-time': trackTime } : {}),
    }
    return ['figure', figureAttrs, ...(captionNode && captionPosition === 'above' ? [captionNode] : []), ['img', attrs], ...(captionNode && captionPosition !== 'above' ? [captionNode] : [])]
  },
})

/**
 * 图片行：多张图片同行排布的容器。行内 figure 为 inline-block——宽度足够自然
 * 同排，不足自动换行（WPS 语义）。对齐是行级属性（text-align），行内图片的
 * 右键「对齐方式」改写整行。宽度信息保留在各图片自身，行只管横向版式。
 */
// 上下标：公文中的 m²、编号尾注等；原生子元素标签，打印/导出原生支持
const GovSuperscript = Mark.create({
  name: 'govSuperscript',
  parseHTML() {
    return [{ tag: 'sup' }, { tag: 'span[data-gov-sup]' }]
  },
  renderHTML() {
    return ['sup', 0]
  },
})
const GovSubscript = Mark.create({
  name: 'govSubscript',
  parseHTML() {
    return [{ tag: 'sub' }, { tag: 'span[data-gov-sub]' }]
  },
  renderHTML() {
    return ['sub', 0]
  },
})

const GovImageRow = Node.create({
  name: 'govImageRow',
  group: 'block',
  content: 'image*',
  isolating: true,
  parseHTML() {
    return [{ tag: 'div[data-image-row]' }]
  },
  addAttributes() {
    return {
      alignment: { default: 'center', parseHTML: element => element.getAttribute('data-align') || 'center', renderHTML: attributes => ({ 'data-align': attributes.alignment || 'center' }) },
      wrapMode: { default: 'none', parseHTML: element => element.getAttribute('data-wrap') || 'none', renderHTML: attributes => ({ 'data-wrap': attributes.wrapMode || 'none' }) },
    }
  },
  renderHTML({ HTMLAttributes }) {
    const alignment = String(HTMLAttributes['data-align'] || 'center')
    const wrapMode = HTMLAttributes['data-wrap'] === 'left' || HTMLAttributes['data-wrap'] === 'right' ? HTMLAttributes['data-wrap'] : 'none'
    // class 必须渲染：行内 inline-block 同排的 CSS 与 rowAvailableWidth 的
    // closest('.gov-image-row') 都按 class 定位，缺 class 则行退化为块级堆叠
    return [
      'div',
      {
        ...HTMLAttributes,
        class: 'gov-image-row',
        'data-image-row': 'true',
        style: `text-align: ${alignment};${wrapMode === 'left' ? 'float:left;margin-right:16px;clear:none' : wrapMode === 'right' ? 'float:right;margin-left:16px;clear:none' : 'clear:both'}`,
      },
      0,
    ]
  },
})

const ExtendedTextStyle = TextStyle.extend({
  addAttributes() {
    return {
      ...this.parent?.(),
      fontFamily: {
        default: null,
        parseHTML: element => (element.style.fontFamily || '').replace(/^["']+|["']+$/g, '') || null,
        renderHTML: attributes => {
          if (!attributes.fontFamily) return {}
          return { style: `font-family: ${attributes.fontFamily}` }
        },
      },
      fontSize: {
        default: null,
        parseHTML: element => element.style.fontSize || null,
        renderHTML: attributes => {
          if (!attributes.fontSize) return {}
          return { style: `font-size: ${attributes.fontSize}` }
        },
      },
      lineHeight: {
        default: null,
        parseHTML: element => element.style.lineHeight || null,
        renderHTML: attributes => {
          if (!attributes.lineHeight) return {}
          return { style: `line-height: ${attributes.lineHeight}` }
        },
      },
    }
  },
})

/**
 * 表格行扩展：跨页拆分时为 continuation 段克隆的表头行打标记。
 * 该标记只存在于编辑器布局层，flatten 合并回单表时剔除，不落库。
 */
// 表格扩展：属性定义统一在 extensions/table/govTableAttrs.ts（与协同编辑器共享同一份
// 序列化定义，HTML 两端互通由构造保证）；分页相关属性仅 Gov 展开（协同不分页）
const GovTableRow = TableRow.extend({
  addAttributes() {
    return {
      ...this.parent?.(),
      ...GOV_ROW_ATTRS,
    }
  },
})

const GovTableCell = TableCell.extend({
  addAttributes() {
    return {
      ...this.parent?.(),
      ...PAGINATION_CELL_ATTRS,
      ...CELL_STYLE_ATTRS,
    }
  },
})
const GovTableHeader = TableHeader.extend({
  addAttributes() {
    return {
      ...this.parent?.(),
      ...CELL_STYLE_ATTRS,
    }
  },
})

const GovTable = Table.extend({
  addAttributes() {
    return {
      ...this.parent?.(),
      ...GOV_TABLE_ATTRS,
    }
  },
})

/** 分段表格列宽同步：跨页拆分把一个逻辑表格拆成多个 table 节点（头段+续段），
 *  ColumnResizing 只改被拖段各单元格的 colwidth（cell 级属性），若不同步，各段
 *  列宽不一致会在视觉上跨页错位、合并回流时冲突。以「首行逐列宽度签名」检测
 *  被拖段，沿「页尾表 → 页首续表」链把签名按 TableMap 广播到同链其他段的每行
 *  对应格；同步事务标记 addToHistory:false，撤销一次即可整体回退（自定义撤销
 *  栈按整篇 doc 快照恢复，不重放同步事务）。 */
const TableColwidthSync = Extension.create({
  name: 'tableColwidthSync',
  addProseMirrorPlugins() {
    type TableSeg = { pos: number; node: ProseMirrorNode; firstInPage: boolean; lastInPage: boolean }
    const collectSegments = (doc: ProseMirrorNode): TableSeg[] => {
      const segs: TableSeg[] = []
      doc.forEach((page, pagePos) => {
        if (page.type.name !== 'paginationPage') return
        page.forEach((child, offset) => {
          if (child.type.name !== 'table') return
          segs.push({
            pos: pagePos + 1 + offset,
            node: child,
            firstInPage: offset === 0,
            lastInPage: offset + child.nodeSize === page.content.size,
          })
        })
      })
      return segs
    }
    /** 首行逐列宽度签名（展开 colspan；0 = 自适应列） */
    const segmentSignature = (seg: TableSeg): number[] => {
      const sig: number[] = []
      seg.node.firstChild?.forEach(cell => {
        const span = Math.max(1, Number(cell.attrs.colspan) || 1)
        const cw = (cell.attrs.colwidth as number[] | null) || null
        for (let j = 0; j < span; j += 1) sig.push(cw && cw[j] ? cw[j] : 0)
      })
      return sig
    }
    const sameSignature = (a: number[], b: number[]) => JSON.stringify(a) === JSON.stringify(b)
    /** 把签名按 TableMap 写到段内每行对应格（与 updateColumnWidth 同构） */
    const applySignature = (tr: Transaction, seg: TableSeg, sig: number[]) => {
      forEachTableCell(tr, seg, (cell, col) => {
        const span = Math.max(1, Number(cell.attrs.colspan) || 1)
        const cw: number[] = cell.attrs.colwidth ? (cell.attrs.colwidth as number[]).slice() : Array<number>(span).fill(0)
        let dirty = false
        for (let j = 0; j < span; j += 1) {
          const target = sig[col + j] ?? 0
          if (cw[j] !== target) {
            cw[j] = target
            dirty = true
          }
        }
        return dirty ? cw : null
      })
    }
    return [
      new Plugin({
        appendTransaction: (transactions, oldState, newState) => {
          if (!transactions.some(t => t.docChanged)) return null
          // 分页布局事务（拆分/合并重建表格）自带 colwidth 复制语义，不介入
          if (transactions.some(t => t.getMeta('pagination') === true)) return null
          const newSegs = collectSegments(newState.doc)
          if (newSegs.length < 2) return null
          // 旧段位置映射到新文档，比对首行签名找出被拖的段
          const oldSegs = collectSegments(oldState.doc)
          const changed: TableSeg[] = []
          for (const old of oldSegs) {
            const mapped = transactions.reduce((pos, t) => t.mapping.map(pos), old.pos)
            const hit = newSegs.find(seg => seg.pos === mapped)
            if (hit && !sameSignature(segmentSignature(hit), segmentSignature(old))) changed.push(hit)
          }
          if (!changed.length) return null
          // 链分组：相邻段 A、B 满足 A 是页尾表、B 是页首表且带续表标记 → 同一逻辑表格
          const groupId = new Map<TableSeg, number>()
          newSegs.forEach((seg, i) => groupId.set(seg, i))
          for (let i = 1; i < newSegs.length; i += 1) {
            const a = newSegs[i - 1]
            const b = newSegs[i]
            if (a.lastInPage && b.firstInPage && b.node.attrs.paginationContinuation === true) {
              groupId.set(b, groupId.get(a)!)
            }
          }
          // 每条链取「被拖段」的新签名为目标（同链多次拖动以后处理的为准）
          const groupTarget = new Map<number, number[]>()
          for (const seg of changed) groupTarget.set(groupId.get(seg)!, segmentSignature(seg))
          const tr = newState.tr
          let touched = false
          for (const seg of newSegs) {
            const target = groupTarget.get(groupId.get(seg)!)
            if (target === undefined || sameSignature(segmentSignature(seg), target)) continue
            applySignature(tr, seg, target)
            touched = true
          }
          if (!touched) return null
          return tr.setMeta('pagination', true).setMeta('addToHistory', false)
        },
      }),
    ]
  },
})

// Tiptap 默认列表只负责生成 ul/ol，不负责文档编辑器需要的列表样式。
// 将样式保存到节点属性，复制、导出和重新载入后仍能保持用户的选择。
// listItem 覆盖：官方扩展自带 Tab / Shift-Tab / Enter 键映射，其中
// Shift+Tab（减少缩进）在浏览器环境易与浏览器/扩展冲突需要去掉；
// Enter（splitListItem，列表项内回车拆分新项）必须保留——一刀切禁用
// 整个键映射会让回车退化成 li 内拆段落，列表结构被破坏。
// Backspace 为自定义处理：空列表项退格走 liftListItem（WPS 语义：子项
// 升一级、顶层项去符号变正文段）。PM 默认 joinBackward 在空 li 段首的
// 跨项合并会产生「一个 li 两个段落」的怪结构或残留空 ul。
const NoKeymapListItem = ListItem.extend({
  addKeyboardShortcuts() {
    return {
      // 回车状态机（WPS 语义，显式事务不依赖 splitListItem 的边界行为）：
      // ① 非空条目末尾回车 → splitListItem 新建条目，光标锁下一行；
      // ② 空条目回车 → 条目壳就地换成正文段落（唯一条目连壳换），行留在
      //    原地、光标锁本行——这就是「退出列表」，显式构造而非默认 lift，
      //    消除「没反应/直接变空行/条目忽有忽无」的分页边界不确定性；
      // ③ 正文段落回车 → 默认拆段新建空行，光标锁下一行（不在此拦截）。
      Enter: () => {
        const { state } = this.editor
        const { selection } = state
        if (!selection.empty) return false
        const { $from } = selection
        if ($from.depth < 3) return false
        const item = $from.node($from.depth - 1)
        if (item.type.name !== this.name) return false
        const list = $from.node($from.depth - 2)
        if (list.type.name !== 'bulletList' && list.type.name !== 'orderedList') return false
        // 非空条目：显式走 splitListItem 新建条目（此快捷键位已替换默认映射，
        // return false 会落给 PM 默认拆段——在 li 内开第二段落，新行无标记）
        if (item.childCount !== 1 || $from.parent.content.size > 0) {
          return this.editor.commands.splitListItem(this.name)
        }
        // 空条目（唯一段落且无内容）：就地退出列表
        if ($from.parent.content.size > 0) return false
        const paraType = state.schema.nodes.paragraph
        if (!paraType) return false
        const tr = state.tr
        if (list.childCount === 1) {
          // 唯一条目：整个列表壳换成一个段落
          const listStart = $from.before($from.depth - 2)
          const listEnd = $from.after($from.depth - 2)
          tr.replaceWith(listStart, listEnd, paraType.create())
          tr.setSelection(TextSelection.create(tr.doc, listStart + 1))
        } else {
          // 非唯一条目：本条目壳换成段落，列表其余条目保持
          const liStart = $from.before($from.depth - 1)
          const liEnd = $from.after($from.depth - 1)
          tr.replaceWith(liStart, liEnd, paraType.create())
          tr.setSelection(TextSelection.create(tr.doc, liStart + 1))
        }
        this.editor.view.dispatch(tr)
        return true
      },
      Backspace: () => {
        const { state } = this.editor
        const { selection } = state
        if (!selection.empty) return false
        const { $from } = selection
        // 光标必须位于列表项内第一个文本块的开头
        if ($from.depth < 2) return false
        const item = $from.node($from.depth - 1)
        if (item.type.name !== this.name) return false
        const firstBlock = item.firstChild
        if (!firstBlock || !$from.parent.eq(firstBlock) || $from.parentOffset !== 0) return false
        // 仅处理「项整体为空」（唯一段落且无内容）的情况；非空项删字符、
        // 首项 lift 等路径交给默认行为（已验证语义正确）。
        if (item.childCount !== 1 || firstBlock.content.size > 0) return false
        return this.editor.commands.liftListItem(this.name)
      },
    }
  },
})
const StyledBulletList = BulletList.extend({
  addAttributes() {
    return {
      ...this.parent?.(),
      listStyleType: {
        default: 'disc',
        parseHTML: element => element.style.listStyleType || 'disc',
        renderHTML: attributes => ({ style: `list-style-type: ${attributes.listStyleType || 'disc'}` }),
      },
    }
  },
})
const StyledOrderedList = OrderedList.extend({
  addAttributes() {
    return {
      ...this.parent?.(),
      listStyleType: {
        default: 'decimal',
        parseHTML: element => {
          if (element.style.listStyleType) return element.style.listStyleType
          const type = element.getAttribute('type')
          return ({ a: 'lower-alpha', A: 'upper-alpha', i: 'lower-roman', I: 'upper-roman' } as Record<string, string>)[type || ''] || 'decimal'
        },
        renderHTML: attributes => ({ style: `list-style-type: ${attributes.listStyleType || 'decimal'}` }),
      },
      // 跨页续段标记（引擎切片时写入，不落 DOM）：上游编辑改变条目数后，
      // normalizeListContinuationStarts 按前页末列表重算本段 start
      listContinuation: {
        default: false,
        parseHTML: () => false,
        renderHTML: () => ({}),
      },
    }
  },
})

// 字体/字号/行距/色板/符号预设与选区回显统一在 utils/fontEcho.ts（Gov/协同/工具栏三端共用）
function getSelectionStyleElement(): HTMLElement | null {
  return getSelectionStyleElementIn(rootEl.value, '.gov-tiptap-content')
}

const props = withDefaults(
  defineProps<{
    modelValue: string
    diffMode?: boolean
    readonly?: boolean
    numberingMode?: 'restart' | 'continue'
    pageMargins?: { top: number; right: number; bottom: number; left: number }
    pageLayout?: PageLayout
    formatTemplateRules?: unknown
    /** 本文档是否已选择排版模板：false 时格式校验提示未选择并打开格式排版面板 */
    formatTemplateSelected?: boolean
    /** 文体组默认排版（通用写作=商务风 / 公文·事务=GB/T 9704），
     *  formatTemplateRules 缺省时的一键排版兜底 */
    defaultFormatRules?: unknown
    trackChanges?: boolean
    trackAuthorId?: string | null
    trackAuthorName?: string | null
    canResolveTrack?: boolean
    viewMode?: 'markup' | 'final'
    docActive?: boolean
    generating?: boolean
    outlineOn?: boolean
    assistantDisabled?: boolean
    /** 沉浸模式：视图页签开关的回显状态（EditorPage 收起两侧面板与状态栏） */
    immersive?: boolean
    /** 是否展示沉浸模式按钮：沉浸语义=收起宿主的两侧面板与状态栏，宿主没有可收
     *  面板时（对比页半屏栏、知识库表单内嵌等）必须关掉，否则是点了没反应的死按钮 */
    showImmersive?: boolean
    /** 底部字数栏是否显示（视图页签开关回显） */
    statusBarOn?: boolean
    /** 右侧栏当前激活面板（null=收起）：大按钮激活态与互斥切换依据 */
    activeRightPanel?: 'review' | 'rewrite' | 'props' | 'versions' | null
    /** 文档名：传入即在页签行中间显示可编辑标题（undefined=隐藏，如对比模式） */
    docTitle?: string
    docTitleDisabled?: boolean
    /** 文体包：当前文档是否公文文体——控制「套红」等公文专属能力入口 */
    redHeaderEnabled?: boolean
    /** 嵌入模式（开放 API 编辑页）：隐藏返回列表/审阅页签与依赖账号体系的面板入口。
     *  ── 嵌入分歧清单（维护契约：保持面最小，确保编辑器公共更新无损同步到嵌入页）──
     *  新增功能默认对嵌入页生效；仅下列情况才允许挂 embedMode 门控：
     *  ① 依赖登录用户/账号体系（批注修订、全文校对、内部上传接口）
     *  ② 依赖宿主页面的面板（大纲/AI 改写/格式排版/版本历史 → EditorPage）
     *  ③ 导航语义不成立（返回列表 → 无列表可返）
     *  现有门控全表：返回列表大按钮与文件小箭头（bigcol 二合一为「文件」大按钮）、
     *  审阅页签（ribbonTabs 过滤）、视图页签的 AI 改写/格式排版/版本历史三按钮、
     *  选中文本的「AI 改写」悬浮入口（依赖登录态 AI 接口）、右键菜单「设置页眉页脚」
     *  （依赖宿主面板）。大纲不在门控内：OutlinePanel 为纯前端组件，嵌入页就地承接。
     *  另有 imageHandler/saveDisabled 两个宿主注入点，缺省时走 EditorPage 原路径。
     */
    embedMode?: boolean
    /** 图片自定义处理（宿主页面注入）：压缩后的文件交给处理函数取回 src（URL 或
     *  data URL）。提供时替代默认的登录态上传接口；返回 null 视为失败不插入 */
    imageHandler?: (file: File) => Promise<string | null>
    /** 保存禁用（如对接方未配置保存回调），按钮置灰并以 title 提示原因 */
    saveDisabled?: boolean
    /** 文档中台定稿：文档来源为 docassist 时显示「定稿」按钮（保存并回传中台） */
    docassistFinalizable?: boolean
    /** 定稿回传进行中：按钮转 loading 并禁用，防重复回传 */
    docassistFinalizing?: boolean
    /** ── 协同注入点（阶段2 契约）：传入即协同模式，未传为本地模式 ──
     *  协同默认继承 Gov 全部通用能力（表格属性多选/右键菜单装配/tableInventory/
     *  govTableAttrs 等共享模块），仅以下模式分歧按清单门控：
     *  ① 内容模型：内容平文由 Yjs 同步（页面节点不入协同 schema）；分页为
     *     本地派生布局（collabPagination 引擎：装饰 spacer + 纸张覆盖层），
     *     页眉页脚/页码由引擎只读自绘，「分页协同」已随派生布局落地。
     *  ② 历史：本地 PM/分页历史 → yjs 版 undo/redo（Collaboration 扩展接管）。
     *  ③ 留痕：trackChanges 家族在协同 v1 关闭（与现协同编辑器一致）。
     *  ④ 权限：blockWritePermissions 块级写权限 + isOwner/isLeader/isAdmin 门控。
     *  ⑤ presence：CollaborationCursor 光标 + memberCount 协同人数展示。
     *  ⚠️ 运行时实装（扩展装配分支 + 内容管线平文化）为阶段2 下一步，
     *     当前仅落契约；启用前该 prop 不应被宿主传入。 */
    collab?: {
      ydoc: Y.Doc
      provider: WebsocketProvider
      user: { name: string; color: string; write: boolean }
      /** 空房间播种内容（纯平文 HTML）：leader 在 provider 首次同步后写入 Yjs */
      initialContent?: string
      /** 当前系统用户 id：块级权限归属盖章（blockOwner） */
      userId?: string
      blockWritePermissions?: BlockWritePermissions
      isOwner?: boolean
      isLeader?: boolean
      isAdmin?: boolean
      /** 协同人数（状态栏展示，宿主经 awareness 维护） */
      memberCount?: number
    }
  }>(),
  {
    diffMode: false,
    readonly: false,
    numberingMode: 'restart',
    trackChanges: false,
    canResolveTrack: true,
    viewMode: 'markup',
    docActive: false,
    generating: false,
    outlineOn: false,
    assistantDisabled: false,
    formatTemplateSelected: true,
    immersive: false,
    showImmersive: true,
    statusBarOn: true,
    redHeaderEnabled: true,
    activeRightPanel: null,
    embedMode: false,
    saveDisabled: false,
    docassistFinalizable: false,
    docassistFinalizing: false,
  },
)

const emit = defineEmits<{
  (e: 'update:modelValue', value: string): void
  (e: 'change', html: string): void
  (e: 'title-detected', title: string): void
  (e: 'save-shortcut'): void
  (e: 'request-comment', quote: string): void
  (e: 'track-resolved', payload: { action: 'accept' | 'reject'; html: string; changeId: string }): void
  (e: 'layout-change', stats: PaginationStats): void
  /** 分页布局静默信号：布局事务停止 300ms 后触发（排版完成等待用） */
  (e: 'layout-settled'): void
  (e: 'update:page-layout', value: PageLayout): void
  (e: 'update:doc-title', value: string): void
  (e: 'request-page-layout'): void
  (e: 'selection-change', stats: { selected: number; total: number }): void
  (e: 'active-heading', index: number): void
  (e: 'back-list'): void
  (e: 'export-docx'): void
  (e: 'export-pdf'): void
  (e: 'export-ofd'): void
  (e: 'print-doc'): void
  (e: 'print-preview-doc'): void
  (e: 'save-doc'): void
  (e: 'finalize-doc'): void
  (e: 'clear-doc'): void
  (e: 'copy-all'): void
  (e: 'open-red-header'): void
  (e: 'toggle-outline'): void
  (e: 'open-right-panel', key: 'rewrite' | 'props' | 'versions'): void
  (e: 'toggle-review'): void
  (e: 'set-section-geometry', value: { sectionId: string; patch: Partial<PageSectionGeometry> }): void
  (e: 'set-page-margins', value: { top: number; right: number; bottom: number; left: number }): void
  (e: 'set-numbering-mode', value: 'restart' | 'continue'): void
  (e: 'update:track-mode', value: boolean): void
  (e: 'update:view-mode', value: 'markup' | 'final'): void
  (e: 'accept-all-changes'): void
  (e: 'reject-all-changes'): void
  (e: 'toggle-immersive'): void
  (e: 'toggle-status-bar'): void
}>()

/** 标题编号格式类（num-h2-none 等）：由格式模板规则推导，与大纲/导出/打印
 *  同一份配置（numberingConfigFromRules）。一键排版更新 currentFormatRules
 *  后正文编号即时切换——此前正文是硬编码 GB/T 计数器，选「无编号」只有
 *  大纲响应。 */
const headingNumberingClasses = computed(() => {
  const config = numberingConfigFromRules(props.formatTemplateRules as FormatStyleRules | undefined)
  return [2, 3, 4, 5].map(level => numberingClassSuffix(level as 2 | 3 | 4 | 5, config))
})

function mmToPx(mm: number) {
  return `${mmToPxNumber(mm)}px`
}

/** 首节几何：容器级纸张默认（各节页面由 sectionGeometryCss 逐节覆盖） */
const firstSectionGeometry = computed<PageSectionGeometry>(() => props.pageLayout?.sections?.[0]?.geometry || createDefaultSectionGeometry())

const paperStyle = computed(() => {
  // 边距以首节几何为准（导入逐节还原），无几何时回落文档级 page_margins
  const m = firstSectionGeometry.value.margins ?? props.pageMargins ?? DEFAULT_MARGINS
  const g = firstSectionGeometry.value
  const paper = resolvePaperDimensions(g.widthMm, g.heightMm, g.orientation)
  return {
    '--page-width': mmToPx(paper.widthMm),
    '--page-height': mmToPx(paper.heightMm),
    '--page-margin-top': mmToPx(m.top),
    '--page-margin-right': mmToPx(m.right),
    '--page-margin-bottom': mmToPx(m.bottom),
    '--page-margin-left': mmToPx(m.left),
  }
})

/** 按节几何 CSS：页面 DOM 自带 data-gov-section-id（引擎换页时维护），
 *  每节页面用本节的纸张/边距/分栏/文字方向/背景渲染——导入的多节文档
 *  各页按原文版面显示，溢出检测按真实 rect 自动适配。 */
const sectionGeometryCss = computed(() => {
  const rules: string[] = []
  for (const section of props.pageLayout?.sections || []) {
    const g = section.geometry
    if (!g) continue
    const paper = resolvePaperDimensions(g.widthMm, g.heightMm, g.orientation)
    const decls = [`--page-width: ${mmToPx(paper.widthMm)}`, `--page-height: ${mmToPx(paper.heightMm)}`, `--page-margin-top: ${mmToPx(g.margins.top)}`, `--page-margin-right: ${mmToPx(g.margins.right)}`, `--page-margin-bottom: ${mmToPx(g.margins.bottom)}`, `--page-margin-left: ${mmToPx(g.margins.left)}`]
    if (g.columns > 1) decls.push(`column-count: ${g.columns}`, 'column-gap: 28px')
    if (g.textDirection === 'vertical') decls.push('writing-mode: vertical-rl')
    if (g.background) decls.push(`background: ${g.background} !important`)
    rules.push(`section[data-gov-section-id="${section.id}"] { ${decls.join('; ')}; }`)
  }
  return rules.join('\n')
})

// 节几何样式表：Vue 模板不允许 <style> 标签（side-effect tag），改在
// head 挂一个 style 元素，随 sectionGeometryCss 响应式更新
const sectionGeoStyleEl = document.createElement('style')
watchEffect(() => {
  sectionGeoStyleEl.textContent = sectionGeometryCss.value
})
onMounted(() => document.head.appendChild(sectionGeoStyleEl))
onBeforeUnmount(() => sectionGeoStyleEl.remove())

/** 光标所在节：向上找分页页节点读 sectionId（引擎换页时持续维护） */
const activeSectionId = computed(() => {
  void tick.value
  const state = editor.value?.state
  if (!state) return DEFAULT_SECTION_ID
  const { $from } = state.selection
  for (let depth = $from.depth; depth >= 1; depth -= 1) {
    const node = $from.node(depth)
    if (node.type.name === PaginationPage.name) return String(node.attrs.sectionId || DEFAULT_SECTION_ID)
  }
  return DEFAULT_SECTION_ID
})

const activeSectionGeometry = computed<PageSectionGeometry>(() => {
  const sections = props.pageLayout?.sections || []
  return sections.find(section => section.id === activeSectionId.value)?.geometry || sections[0]?.geometry || createDefaultSectionGeometry()
})

/** 当前节纸张的实际宽高（横向已交换），按钮标题/导出提示等展示共用 */
const activePaperDims = computed(() => {
  const g = activeSectionGeometry.value
  return resolvePaperDimensions(g.widthMm, g.heightMm, g.orientation)
})

function updateSectionGeometry(patch: Partial<PageSectionGeometry>) {
  emit('set-section-geometry', { sectionId: activeSectionId.value, patch })
}

// ---- 页码大按钮下拉：直改光标所在节的 pageLayout.pageNumber ----
// 与 PageLayoutPanel 同链路（update:page-layout，宿主落库/经 Yjs 共享）；
// 「标题编号」pill 的 set-numbering-mode 是另一套概念（h2~h5 计数器），勿混。

/** 页码格式选项：与 PageLayoutPanel 下拉同一全集，后端 pgNumType fmt 对称支持 */

const activePageNumber = computed<PageNumberSetting | null>(() => {
  const sections = props.pageLayout?.sections || []
  return sections.find(section => section.id === activeSectionId.value)?.pageNumber || sections[0]?.pageNumber || null
})
const pageMenuMode = computed(() => activePageNumber.value?.mode ?? props.numberingMode)
const pageMenuFormat = computed(() => activePageNumber.value?.format ?? 'arabic')

/** 页码菜单直改：patch 写入所在节 pageNumber（ensurePageSection 兜缺省节） */
function updateSectionPageNumber(patch: Partial<PageNumberSetting>) {
  const sectionId = activeSectionId.value
  const layout = ensurePageSection(activePageLayout.value, sectionId)
  const section = layout.sections.find(s => s.id === sectionId)
  if (!section) return
  section.pageNumber = { ...section.pageNumber, ...patch }
  emit('update:page-layout', normalizePageLayout(layout))
}

async function onPageNumberMenu(command: string) {
  if (command === 'toggle-enabled') {
    updateSectionPageNumber({ enabled: activePageNumber.value?.enabled === false })
    return
  }
  if (command.startsWith('mode:')) {
    updateSectionPageNumber({ mode: command.slice(5) as 'restart' | 'continue' })
    return
  }
  if (command.startsWith('format:')) {
    updateSectionPageNumber({ format: command.slice(7) as PageNumberFormat })
    return
  }
  if (command === 'start-at') {
    try {
      const { value } = await ElMessageBox.prompt('当前节页码从第几页开始计数（重新编号模式生效）', '起始页码', {
        confirmButtonText: '确定',
        cancelButtonText: '取消',
        inputValue: String(activePageNumber.value?.startAt ?? 1),
        inputPattern: /^[1-9]\d*$/,
        inputErrorMessage: '请输入正整数',
      })
      updateSectionPageNumber({ mode: 'restart', startAt: Math.max(1, Math.floor(Number(value))) })
    } catch {
      /* 取消 */
    }
    return
  }
  if (command === 'settings') emit('request-page-layout')
}

const layoutStats = ref<PaginationStats>({
  pageCount: 1,
  lineCount: 0,
  currentPage: 1,
  currentLine: 1,
})
const selectionStats = ref({ selected: 0, total: 0 })

function countText(text: string) {
  return text.replace(/\s/g, '').length
}

function flattenPagedHtml(html: string) {
  const container = document.createElement('div')
  container.innerHTML = html || ''

  const pages = container.querySelectorAll('section[data-pagination-page]')
  if (pages.length) {
    pages.forEach(page => {
      const children = Array.from(page.childNodes)
      page.replaceWith(...children)
    })
  }

  // A paragraph that crossed a physical page is represented internally by
  // a continuation paragraph. Join it back before emitting or persisting so
  // the backend receives ordinary document HTML rather than layout nodes.
  const continuationFragments = Array.from(container.querySelectorAll('p[data-pagination-continuation="true"]')) as HTMLElement[]
  const listsToMerge: Array<[HTMLElement, HTMLElement]> = []
  for (let index = continuationFragments.length - 1; index >= 0; index -= 1) {
    const fragment = continuationFragments[index]
    const paragraphs = Array.from(container.querySelectorAll('p')) as HTMLElement[]
    const paragraphIndex = paragraphs.indexOf(fragment)
    // The owning paragraph (head) sits directly above the continuation only
    // when nothing was inserted between them. Blank paragraphs are user-created
    // empty lines and must be skipped — joining into them would turn an empty
    // line into body text and make the next page "snap back" one line.
    let previous: HTMLElement | null = null
    for (let previousIndex = paragraphIndex - 1; previousIndex >= 0; previousIndex -= 1) {
      const candidate = paragraphs[previousIndex] as HTMLElement
      // 空段落（含仅 trailing <br> 的行）不算内容：join 目标必须跳过它们，
      // 否则续行会被并入用户刻意留下的空行。谓词与分页引擎共用（isBlankParagraph）
      if (!isBlankParagraph(candidate)) {
        previous = candidate
        break
      }
    }
    if (previous?.tagName.toLowerCase() === 'p') {
      const previousList = previous.closest('li')?.parentElement
      const fragmentList = fragment.closest('li')?.parentElement
      if (previousList && fragmentList && previousList !== fragmentList && previousList.tagName === fragmentList.tagName) {
        listsToMerge.push([fragmentList, previousList])
      }
      previous.append(...Array.from(fragment.childNodes))
      const listItem = fragment.closest('li')
      fragment.remove()
      if (listItem && !Array.from(listItem.childNodes).some(node => node.nodeType === 1 || (node.nodeType === 3 && node.textContent?.trim()))) {
        const list = listItem.parentElement
        listItem.remove()
        if (list && !list.querySelector('li')) list.remove()
      }
    } else {
      fragment.removeAttribute('data-pagination-continuation')
    }
  }

  for (const [fragmentList, previousList] of listsToMerge) {
    if (container.contains(fragmentList) && container.contains(previousList) && fragmentList.previousElementSibling === previousList) {
      previousList.append(...Array.from(fragmentList.childNodes))
      fragmentList.remove()
    }
  }

  // 跨页拆分的表格后段（paginationContinuation 标记）合并回前一个表格，
  // 否则保存后文档中一个表格被拆成两个。前表保留，后表行并入前表 tbody。
  // paginationEngine 按行拆表时会把跨边界的大 rowspan 截断到 head 段并在 tail
  // 段首行补占位格（data-pagination-cell-placeholder="true"）承接剩余跨度。
  // 合并时必须逆转该变换：删除 tail 首行的占位格，并把 head 段被截断的格子的
  // rowspan 恢复为原始跨度，否则保存后的表格合并结构被破坏（跨行格变多个小格）。
  const continuationTables = Array.from(container.querySelectorAll('table[data-pagination-table-continuation="true"]'))
  for (const continuationTable of continuationTables) {
    const wrapper = continuationTable.closest('.tableWrapper')
    const containerEl = wrapper || continuationTable
    // 前一个元素可能是裸 table（PM 序列化）也可能是 tableWrapper div（PM DOM）。
    // 中间允许隔着空段落（gapcursor 在拆分点敲回车产生的空行）；遇到非空内容
    // 则视为用户刻意分隔的两张表，不再合并。
    let previousTable: HTMLElement | null = null
    let previousEl = containerEl.previousElementSibling
    while (previousEl) {
      const tag = previousEl.tagName.toLowerCase()
      if (tag === 'table') {
        previousTable = previousEl as HTMLElement
        break
      }
      if (tag === 'div' && previousEl.classList.contains('tableWrapper')) {
        previousTable = (previousEl.querySelector('table') as HTMLElement | null) || null
        break
      }
      if (
        tag === 'p' &&
        !Array.from(previousEl.childNodes).some(node => {
          if (node.nodeType === 3) return Boolean(node.textContent?.trim())
          if (node.nodeType === 1) return (node as HTMLElement).tagName.toLowerCase() !== 'br'
          return false
        })
      ) {
        previousEl = previousEl.previousElementSibling
        continue
      }
      break
    }
    if (previousTable) {
      const targetBody = previousTable.querySelector('tbody')
      const sourceBody = continuationTable.querySelector('tbody')
      if (targetBody && sourceBody) {
        // 克隆表头行只属于布局层（跨页段顶部的续表表头），合并前剔除，
        // 同时保证下方「tail 首行占位格」定位落在第一个真实数据行上。
        sourceBody.querySelectorAll('tr[data-pagination-header-clone="true"]').forEach(tr => tr.remove())
        // 1) 剥离 tail 首行的占位格，记录其原始跨度与起始行（相对 head 段首行）
        const firstSourceRow = sourceBody.querySelector('tr')
        interface PlaceholderInfo {
          originSpan: number
          col: number
          colspan: number
          fromRow: number
        }
        const placeholderInfos: PlaceholderInfo[] = []
        if (firstSourceRow) {
          const placeholders = Array.from(firstSourceRow.querySelectorAll('td[data-pagination-cell-placeholder="true"]'))
          for (const ph of placeholders) {
            placeholderInfos.push({
              originSpan: Math.max(1, Number(ph.getAttribute('data-pagination-cell-origin-span')) || 1),
              col: Number(ph.getAttribute('data-pagination-cell-col') || '0'),
              colspan: Number(ph.getAttribute('colspan') || '1'),
              fromRow: Number(ph.getAttribute('data-pagination-cell-from-row') || '0'),
            })
            ph.remove()
          }
        }
        // 2) 恢复：占位格记录了「截断前的完整 rowspan」与该格在逻辑表格中的起始行。
        //    合并后的 tbody 中，直接把起始行上、列区间重合的那个格子的 rowspan
        //    覆盖为原始值。因为原始值是绝对跨度而非增量，多次跨段合并也幂等。
        if (placeholderInfos.length) {
          const allRows = Array.from(targetBody.querySelectorAll('tr'))
          for (const info of placeholderInfos) {
            const row = allRows[info.fromRow]
            if (!row) continue
            let col = 0
            for (const td of Array.from(row.children)) {
              if (td.tagName.toLowerCase() !== 'td' && td.tagName.toLowerCase() !== 'th') continue
              const cs = Number(td.getAttribute('colspan') || '1')
              if (col < info.col + info.colspan && info.col < col + cs) {
                td.setAttribute('rowspan', String(info.originSpan))
                break
              }
              col += cs
            }
          }
        }
        targetBody.append(...Array.from(sourceBody.children))
        containerEl.remove()
      }
    } else {
      // 前表已不存在（被删除等）：占位格失去承接对象，剔除后再摘掉布局标记；
      // 克隆表头行同样属于布局层，转为独立表时一并剔除。
      continuationTable.querySelectorAll('td[data-pagination-cell-placeholder], th[data-pagination-cell-placeholder]').forEach(cell => cell.remove())
      continuationTable.querySelectorAll('tr[data-pagination-header-clone="true"]').forEach(tr => tr.remove())
      continuationTable.removeAttribute('data-pagination-table-continuation')
    }
  }
  // 布局用的 base-row 标记不落库
  container.querySelectorAll('table[data-pagination-table-base-row]').forEach(table => table.removeAttribute('data-pagination-table-base-row'))

  return container.innerHTML || '<p></p>'
}

// ── 协同模式开关（阶段2 契约的运行时分支）──
// 挂载时定格为布尔常量：扩展装配、内容管线都是一次性决定，不做响应式。
// 宿主契约：collab 对象必须在编辑器挂载前就绪（CollabPage 等 provider 建好后
// 再 v-if 渲染编辑器），挂载后不更换实例。
const isCollab = !!props.collab
/** 对外序列化统一出口：分页模式剥掉页壳；协同平文模式本就没有页壳，直出 */
const flatOut = (html: string) => (isCollab ? html : flattenPagedHtml(html))

function toPagedHtml(html: string) {
  return `<section data-pagination-page="true">${flattenPagedHtml(html || '<p></p>')}</section>`
}

let lastEmittedHtml = props.modelValue || ''
// 上次发出的标题（title-detected 去重：标题没变就不重复触发父组件同步）
let lastEmittedTitle = ''

// 分页布局事务的补发：布局静默 300ms 后做一次全量序列化并 emit。
// 中间态不 emit，父组件 v-model 在此期间保持旧值（内容不含分页结构
// 语义，最终值会覆盖）；用户编辑事务走 onUpdate 同步路径，天然覆盖。
let layoutEmitTimer: ReturnType<typeof setTimeout> | null = null
function scheduleLayoutEmit() {
  if (layoutEmitTimer) clearTimeout(layoutEmitTimer)
  layoutEmitTimer = setTimeout(() => {
    layoutEmitTimer = null
    const e = editor.value
    if (!e || e.isDestroyed) return
    // 布局静默 300ms：对外是一份「排版/重排已完成」信号（无论内容
    // 是否因此变化），一键排版的进度遮罩据此收尾
    emit('layout-settled')
    const html = flattenPagedHtml(e.getHTML())
    if (html === lastEmittedHtml) return
    lastEmittedHtml = html
    emit('update:modelValue', html)
    emit('change', html)
    const title = extractH1Title(html)
    if (title && title !== lastEmittedTitle) {
      lastEmittedTitle = title
      emit('title-detected', title)
    }
  }, 300)
}

const fr = useFindReplaceTiptap()
// 解构到顶层：v-model 需绑定顶层 ref（volar 自动 unwrap），对象属性 ref 不 unwrap 会类型报错
const { searchTerm: frSearch, replaceTerm: frReplace, caseSensitive: frCase, showReplace: frShow, useRegex: frRegex, wholeWord: frWhole, searchScope: frScope } = fr
const rootEl = ref<HTMLElement | null>(null)
const pagesEl = ref<HTMLElement | null>(null)

const { uiZoom, fixedCoord } = useUiZoom()

const activePageLayout = computed(() => normalizePageLayout(props.pageLayout))

// 覆盖层（双击页眉页脚原地编辑）提交的节配置变更，走与设置面板相同的保存链路
function onChromeLayoutUpdate(layout: PageLayout) {
  emit('update:page-layout', normalizePageLayout(layout))
}

// 节配置对账：文档使用的节缺配置时补建（分节符早于配置保存/配置被误删时自愈），
// 配置中不再使用的节回收（第一节为默认节，始终保留）。
// 必须在内容载入后执行——挂载期内容尚未加载，会把在用节误判为孤儿删掉
// （曾导致分节符引用的 section-2 被回收、页码从 1 重新计数）。
function reconcilePageSections() {
  const e = editor.value
  if (!e || !props.modelValue) return
  const used = new Set<string>([DEFAULT_SECTION_ID])
  e.state.doc.descendants(node => {
    const id = node.attrs.sectionId
    if (typeof id === 'string' && id) used.add(id)
  })
  const layout = activePageLayout.value
  let next = layout
  let changed = false
  used.forEach(id => {
    if (!next.sections.some(section => section.id === id)) {
      next = ensurePageSection(next, id)
      changed = true
    }
  })
  layout.sections.forEach((section, index) => {
    if (index > 0 && !used.has(section.id)) {
      next = removePageSection(next, section.id)
      changed = true
    }
  })
  if (changed) emit('update:page-layout', next)
}

type FlowBreakSelectionSnapshot = { kind: 'text'; anchor: number; head: number } | { kind: 'node'; from: number }

// Element Plus dropdowns and the teleported context menu take focus away from
// the editor before their command runs. Keep the last editor selection so a
// break is inserted at the user's caret instead of at the document end.
let flowBreakSelectionSnapshot: FlowBreakSelectionSnapshot | null = null

function rememberFlowBreakSelection() {
  const e = editor.value
  if (!e) return
  const selection = e.state.selection
  if (selection instanceof TextSelection) {
    flowBreakSelectionSnapshot = { kind: 'text', anchor: selection.anchor, head: selection.head }
  } else if (selection instanceof NodeSelection) {
    flowBreakSelectionSnapshot = { kind: 'node', from: selection.from }
  }
}

const tick = ref(0) // 触发 active 状态重算
const suppressTrack = ref(false) // 程序化 setContent 期间关闭留痕，避免整篇被标记为“插入”
// 格式刷：复制选区字符格式，待应用到下一次选中的目标文本
const formatPainterActive = ref(false)
const formatClipboard = ref<ProseMirrorMark[]>([])
// 双击锁定连续刷（WPS 同款）：应用后不退出，Esc/再次双击取消
const formatPainterLocked = ref(false)
// 随格式刷一起复制的段落版式（对齐/行距/间距/缩进/块级字体，WPS 格式刷语义）
const formatParagraphClipboard = ref<Record<string, unknown> | null>(null)
/** 格式刷复制的段落属性白名单（PaginationParagraph + GovBlockFontStyle 可持久化项） */
const PAINTER_PARAGRAPH_ATTRS = ['textAlign', 'lineHeight', 'spaceBefore', 'spaceAfter', 'firstLineIndent', 'indentLeft', 'indentRight', 'fontFamily', 'fontSize', 'fontWeight', 'color'] as const
const textColorOpen = ref(false)
const highlightColorOpen = ref(false)
const linkPopoverOpen = ref(false)
const linkUrl = ref('')
const tableMenuOpen = ref<TableMenuKind | null>(null)
function setTableMenuVisible(kind: TableMenuKind, visible: boolean) {
  if (visible) tableMenuOpen.value = kind
  else if (tableMenuOpen.value === kind) tableMenuOpen.value = null
}
function closeTableMenus() {
  tableMenuOpen.value = null
}
function runTableMenuAction(action: () => void, keepOpen = false) {
  if (!keepOpen) closeTableMenus()
  action()
}
// 图片属性面板草稿（reactive 对象作为 ImagePropertiesPanel 的 drafts prop 共享：
// 选中同步(updateObjectBars)写草稿，面板内编辑即时可见，动作经事件交回宿主写 PM）
const imagePanelDrafts = reactive({
  width: '',
  height: '',
  alt: '',
  lockAspect: true,
  align: 'left' as 'left' | 'center' | 'right',
  captionDraft: '',
  captionEnabled: false,
  captionLabel: '图',
  captionAutoNumber: true,
  captionPosition: 'below' as 'above' | 'below',
  captionFont: '',
  captionSize: '',
  captionBold: false,
  captionItalic: false,
})
const imagePropertiesOpen = ref(false)
const imageBorderOpen = ref(false)
// 属性面板草稿已同步到的图片节点位置：面板打开期间换选其它图片才重新同步
let propsSyncedPos = -1
// 图片八向缩放手柄（视口坐标）：锁定纵横比时四角等比（tl/tr/bl/br），
// 解锁后增加四边中点（t/b/l/r）支持单轴自由拉伸，对齐 WPS
type ResizeCorner = 'tl' | 'tr' | 'bl' | 'br'
type ResizeEdge = 't' | 'b' | 'l' | 'r'
type ResizeKind = ResizeCorner | ResizeEdge
const RESIZE_CORNERS = ['tl', 'tr', 'bl', 'br'] as const
const RESIZE_EDGES = ['t', 'b', 'l', 'r'] as const
interface ResizeHandleState {
  pos: number
  locked: boolean
  tl: { x: number; y: number }
  tr: { x: number; y: number }
  bl: { x: number; y: number }
  br: { x: number; y: number }
  t: { x: number; y: number }
  b: { x: number; y: number }
  l: { x: number; y: number }
  r: { x: number; y: number }
}
function cornersFromRect(rect: DOMRect): Pick<ResizeHandleState, 'tl' | 'tr' | 'bl' | 'br' | 't' | 'b' | 'l' | 'r'> {
  const cx = (rect.left + rect.right) / 2
  const cy = (rect.top + rect.bottom) / 2
  return {
    tl: { x: rect.left, y: rect.top },
    tr: { x: rect.right, y: rect.top },
    bl: { x: rect.left, y: rect.bottom },
    br: { x: rect.right, y: rect.bottom },
    t: { x: cx, y: rect.top },
    b: { x: cx, y: rect.bottom },
    l: { x: rect.left, y: cy },
    r: { x: rect.right, y: cy },
  }
}
const imageResizeHandle = ref<ResizeHandleState | null>(null)
let imageResizeSession: { img: HTMLImageElement; kind: ResizeKind; startX: number; startY: number; startWidth: number; startHeight: number; maxWidth: number; pos: number; src: string } | null = null
let imageResizeLive: { width: number; height: number } | null = null
function chooseTableSize(rows: number, cols: number) {
  const e = editor.value
  if (e) {
    const sel = e.state.selection
    // 非空选区下直接 insertTable 会把选区内容整体替换成空表格（全选后点
    // 表格 = 整篇正文被清空）。先折叠选区到末尾再插入，正文完整保留，
    // 与 WPS「插入对象不清空未选目标」的安全语义一致。
    if (!sel.empty && !(sel instanceof NodeSelection)) {
      const caret = Math.min(sel.to, e.state.doc.content.size)
      e.chain()
        .focus()
        .command(({ tr }) => {
          tr.setSelection(TextSelection.near(tr.doc.resolve(caret), 1))
          return true
        })
        .insertTable({ rows, cols, withHeaderRow: true })
        .run()
    } else {
      e.chain().focus().insertTable({ rows, cols, withHeaderRow: true }).run()
    }
  }
}
// 本编辑器实例专属的分页撤销栈：同页多编辑器（对比页两栏）各自隔离，
// 避免模块级单例让 B 栏 Ctrl+Z 弹出 A 栏的快照
const editorPaginationHistory = createPaginationHistory()

// ── 粘贴体系状态（handlePaste/handleKeyDown 闭包引用，需先于 useEditor 声明）──
// Ctrl+Shift+V 一次性纯文本标记：keydown 置位，随后的 paste 事件消费
const pastePlainTextOnce = ref(false)
// 粘贴选项胶囊：记录最近一次富文本粘贴的负载与插入范围，供「仅文本/保留格式」改判
const pasteChoice = ref<null | { from: number; to: number; applied: 'html' | 'text'; html: string; text: string; x: number; y: number }>(null)
function applyPasteChoice(mode: 'html' | 'text') {
  const p = pasteChoice.value
  const e = editor.value
  if (!p || !e || p.applied === mode) return
  e.chain()
    .focus()
    .insertContentAt({ from: p.from, to: p.to }, mode === 'text' ? plainTextToHtml(p.text) : cleanPastedHtml(p.html))
    .run()
  // 替换起点不变（内容恰从 from 起长出），终点取插入后的光标位置
  pasteChoice.value = { ...p, applied: mode, to: e.state.selection.to }
}

// ── 协同分页（派生布局）：内容保持平文由 Yjs 同步，分页是每端本地按 DOM
// 测量出的纯视图层结果——断点 spacer 走装饰、纸张/页眉页脚走自绘覆盖层，
// 布局事务不携带 doc step，零 Yjs 流量、零撤销栈污染。引擎细节见
// collabPaginationEngine.ts 头注；页面几何由宿主经 ydoc.getMap('page-layout') 共享。
function handleCollabPaginationStats(stats: CollabPaginationStatsPayload) {
  // 引擎 currentPage 是光标口径；visiblePage（视口口径）由 updateScrollPage
  // 维护，重排后保留上次值，避免滚动位置被覆盖
  layoutStats.value = { ...stats, visiblePage: layoutStats.value.visiblePage ?? 1 }
  collabSheetTops.value = stats.sheetTops || []
  emit('layout-change', layoutStats.value)
  requestAnimationFrame(updateActiveHeading)
}
const collabSheetTops = ref<number[]>([])
const collabPagination = isCollab
  ? createCollabPaginationPlugin({
      getLayout: () => activePageLayout.value,
      getOverlayHost: () => pagesEl.value,
      onStats: handleCollabPaginationStats,
      // 图片/行高拖拽预览期冻结重测：拖拽中重排会跨页搬移内容并中断拖拽（同 paginationEngine.frozen）
      frozen: () => imageResizeSession !== null || rowResizeDrag !== null,
      // 页眉页脚/页码就地编辑：双击 chrome 槽位 → 纯文本提交 → 与设置面板
      // 同一条 update:page-layout 链路（宿主经 Yjs 共享 + owner 落库）
      canEditChrome: () => !props.readonly && !props.diffMode,
      onChromeCommit: commit => {
        const { layout } = writePageChromeContent(activePageLayout.value, commit.sectionId, commit.variant, commit.zone, commit.text)
        emit('update:page-layout', layout)
      },
    })
  : null
// 共享页面几何（Yjs map / 面板编辑）变化 → 重测派生分页
watch(activePageLayout, () => collabPagination?.api.schedule())

const editor = useEditor({
  // 协同模式：内容由 yjs XmlFragment（field 'prosemirror'）接管，不传初始
  // content——传了会与 y-prosemirror 的空快照渲染打架；本地模式照旧分页直灌。
  content: isCollab ? undefined : toPagedHtml(props.modelValue || ''),
  editable: !props.readonly && !props.diffMode,
  extensions: [
    // history 必须关闭：StarterKit 的 prosemirror-history 注册在分页插件之前，
    // Mod-z 会先命中它的 keymap，并把分页布局事务（addToHistory:false）当作
    // 事件间 rest 重放，撤销一次看似无效需连按多次；Ctrl+Y 则会走 PM redo
    // 同样被重放抵消。本地模式的撤销/重做统一由 editorPaginationHistory 接管；
    // 协同模式由 Collaboration 扩展的 yjs 版 undo/redo 接管（keymap 同名注册）。
    StarterKit.configure({
      bulletList: false,
      orderedList: false,
      // 本地与协同模式的段落统一由 PaginationParagraph 提供（协同 v2 起注册）：
      // 段落属性 govRole/段前后间距/缩进随 schema 持久化，段落设置对话框、
      // 套红版式在两种模式下行为一致；旧协同房间段落无这些属性，按默认值回放
      paragraph: false,
      history: false,
      listItem: false,
    }),
    // 分页家族：段落属性扩展与分页/分节符是真实内容节点（两种模式一致，
    // 协同下随 Yjs 同步落库，与本地模式同构）；仅页面节点（paginationPage）
    // 是本地分页模式的编辑器布局壳，协同派生分页不使用（契约分歧清单 ①）
    PaginationParagraph,
    GovPageBreak,
    GovSectionBreak,
    ...(isCollab ? [] : [PaginationPage]),
    StyledBulletList,
    StyledOrderedList,
    NoKeymapListItem,
    ExtendedTextStyle,
    Underline,
    GovSuperscript,
    GovSubscript,
    Color,
    Highlight.configure({ multicolor: true }),
    GovTextAlign.configure({ types: ['heading', 'paragraph', 'listItem'] }),
    LineHeight,
    // 清除格式快捷键（WPS 同款 Ctrl+Shift+Z / Ctrl+Space）。协同模式让出
    // Mod-Shift-z——y-prosemirror 的 yUndo 插件把它绑定为重做；clearInlineStyle
    // 是函数声明（提升），编辑器创建期引用无时序问题
    Extension.create({
      name: 'clearFormatShortcuts',
      addKeyboardShortcuts() {
        const clear = () => {
          clearInlineStyle()
          return true
        }
        return {
          ...(isCollab ? {} : { 'Mod-Shift-z': clear }),
          'Mod-Space': clear,
          // Esc 退出格式刷（含双击锁定态）；未激活时不吞 Esc（PM 默认行为照旧）
          Escape: () => {
            if (!formatPainterActive.value) return false
            cancelFormatPainter()
            return true
          },
        }
      },
    }),
    // 块级字体属性（p/h/li/ul/ol/table 的 fontFamily/fontSize/fontWeight +
    // 标题段前段后）：一键排版的字体样式经 schema 持久化的落地通道
    GovBlockFontStyle,
    Link.configure({
      openOnClick: false,
      autolink: true,
      linkOnPaste: true,
      protocols: ['http', 'https', 'mailto'],
    }),
    GovImage,
    GovImageRow,
    // 列宽拖拽（resizable）+ TableColwidthSync：跨页拆分出的各段 colwidth 由
    // 同步扩展沿续表链广播一致，合并回流不再冲突（旧引擎无同步才被迫禁用）。
    // 协同平文模式没有续表链，同步扩展不注册（拖拽仍可用）。
    GovTable.configure({ resizable: true, cellMinWidth: 36, lastColumnResizable: true }),
    ...(isCollab ? [] : [TableColwidthSync]),
    GovTableRow,
    GovTableHeader,
    GovTableCell,
    // 留痕与批注：本地模式专属。协同 v1 关闭（契约分歧清单 ③），且旧协同
    // 房间的 Yjs 内容里从不存在这两类 mark，schema 不含它们不影响回放。
    ...(isCollab
      ? []
      : [
          TrackChange,
          CommentMark,
          Extension.create({
            name: 'trackChangeInput',
            addProseMirrorPlugins: () => [
              createTrackChangePlugin(
                () => props.trackChanges && !suppressTrack.value,
                () => ({ id: props.trackAuthorId, name: props.trackAuthorName }),
              ),
            ],
          }),
        ]),
    // 协同装配（契约分歧清单 ②④⑤）：块级写权限 + yjs 历史接管 + 光标 presence。
    // Collaboration 必须在含文档 schema 的扩展之后注册（官方要求置于扩展末尾）。
    ...(props.collab
      ? [
          BlockAttributes,
          createBlockPermissionGuard({
            getPermissions: () => props.collab?.blockWritePermissions || {},
            getReadonly: () => props.readonly,
            getIsOwner: () => Boolean(props.collab?.isOwner),
            getUserId: () => props.collab?.userId || null,
            getIsAdmin: () => Boolean(props.collab?.isAdmin),
          }),
          Collaboration.configure({ document: props.collab.ydoc, field: 'prosemirror' }),
          CollaborationCursor.configure({ provider: props.collab.provider, user: { ...props.collab.user } }),
          // 协同分页引擎（装饰 + 纸张覆盖层，见 collabPaginationEngine.ts）：
          // 放在 Collaboration 之后注册无碍（不带文档 schema，只加插件）
          Extension.create({
            name: 'collabPaginationLayout',
            addProseMirrorPlugins: () => [
              collabPagination!.plugin,
              // 结构兜底：行内最后一张图被删后清掉空行容器（content 为 image*，
              // 删除路径不会自动回收父节点）。与本地分页插件兜底同款（协同无页
              // 节点，去掉补页分支）。兜底不进撤销栈。
              new Plugin({
                appendTransaction(transactions, _oldState, newState) {
                  if (!transactions.some(t => t.docChanged)) return null
                  const empties: Array<{ pos: number; size: number }> = []
                  newState.doc.descendants((node, pos) => {
                    if (node.type.name === 'govImageRow' && node.childCount === 0) empties.push({ pos, size: node.nodeSize })
                  })
                  if (!empties.length) return null
                  const tr = newState.tr
                  // 从文档末尾往前删，避免位置漂移
                  for (const item of empties.reverse()) tr.delete(item.pos, item.pos + item.size)
                  return tr.setMeta('addToHistory', false)
                },
              }),
            ],
          }),
        ]
      : []),
    // 分页布局引擎 + 结构兜底（Ctrl+A 补页/空图行回收）：本地分页模式专属，
    // 协同平文模式没有页面节点，整体不注册
    ...(isCollab
      ? []
      : [
          Extension.create({
            name: 'paginationLayout',
            addProseMirrorPlugins: () => [
              createPaginationPlugin({
                pageNodeName: PaginationPage.name,
                pageBreakNodeName: GovPageBreak.name,
                sectionBreakNodeName: GovSectionBreak.name,
                defaultSectionId: DEFAULT_SECTION_ID,
                // Pagination is a view-layout concern, so read-only and diff views
                // must use the same physical pages as the editable view.
                enabled: () => true,
                // 图片/行高拖拽预览期冻结重排：预览只改内联样式，但 ResizeObserver 会
                // 触发重排——拖拽中跨页搬移内容、重建页面节点会中断拖拽（见引擎 frozen 注）
                frozen: () => imageResizeSession !== null || rowResizeDrag !== null,
                history: editorPaginationHistory,
                onStats: stats => {
                  // 引擎 stats 的 currentPage 是光标口径；visiblePage（视口口径）
                  // 由 updateScrollPage 维护，重排后保留上次值，避免滚动位置被覆盖
                  layoutStats.value = { ...stats, visiblePage: layoutStats.value.visiblePage }
                  emit('layout-change', layoutStats.value)
                  // 分页重排后校正大纲当前节高亮（文档载入/内容增删引起标题位移时保持准确）
                  requestAnimationFrame(updateActiveHeading)
                  // 布局稳定后再校验一次未使用节：删除分节符的瞬间，页面节点上
                  // 旧的 sectionId 属性尚未被 normalizePageSectionAttrs 清理，
                  // onUpdate 里的即时校验会误判“仍在使用”。
                  requestAnimationFrame(reconcilePageSections)
                },
              }),
              // 编辑器结构兜底：① Ctrl+A 全选删除会把分页页节点一并删掉，编辑区失去
              // 纸张背景与分页版式——文档没有任何页时把顶层内容包回一页（空文档补空页）；
              // ② 行内最后一张图被删后清掉空行容器（content 为 image*，删除路径不会
              // 自动回收父节点）。兜底不进撤销栈。
              new Plugin({
                appendTransaction(transactions, _oldState, newState) {
                  if (!transactions.some(t => t.docChanged)) return null
                  const tr = newState.tr
                  let changed = false
                  let pageCount = 0
                  newState.doc.forEach(child => {
                    if (child.type.name === PaginationPage.name) pageCount += 1
                  })
                  if (pageCount === 0) {
                    const pageType = newState.schema.nodes[PaginationPage.name]
                    const page = newState.doc.content.size > 0 && pageType ? pageType.create({}, newState.doc.content) : pageType?.createAndFill()
                    if (page) {
                      tr.replaceWith(0, tr.doc.content.size, page)
                      try {
                        tr.setSelection(TextSelection.near(tr.doc.resolve(1)))
                      } catch {
                        /* 选区保持默认映射 */
                      }
                      changed = true
                    }
                  }
                  const empties: Array<{ pos: number; size: number }> = []
                  newState.doc.descendants((node, pos) => {
                    if (node.type.name === 'govImageRow' && node.childCount === 0) empties.push({ pos, size: node.nodeSize })
                  })
                  if (empties.length) {
                    // 从文档末尾往前删，避免位置漂移
                    for (const item of empties.reverse()) tr.delete(item.pos, item.pos + item.size)
                    changed = true
                  }
                  return changed ? tr.setMeta('addToHistory', false) : null
                },
              }),
            ],
          }),
        ]),
  ],
  editorProps: {
    attributes: { class: 'gov-tiptap-content gov-doc-content', spellcheck: 'false' },
    handleKeyDown(_view, event) {
      const meta = event.ctrlKey || event.metaKey
      // WPS/Word standard shortcut: Ctrl+Enter inserts a real page break.
      // 协同派生分页同样接住：分页符是真实内容节点（随 Yjs 同步落库）
      if (meta && !event.altKey && event.key === 'Enter') {
        event.preventDefault()
        insertFlowBreak('page')
        return true
      }
      if (!meta && !event.altKey && !event.shiftKey && event.key === 'Tab') {
        // Tab 增加列表缩进；不拦截 Shift+Tab（浏览器环境 Shift 组合键
        // 常与浏览器/扩展冲突，减少缩进走工具栏按钮）
        const inList = editor.value?.isActive('bulletList') || editor.value?.isActive('orderedList')
        if (inList && canSinkListItem.value) {
          event.preventDefault()
          sinkListItem()
          return true
        }
      }
      // 段落与相邻列表的 Delete/Backspace 合并（WPS 语义）：PM 默认
      // joinForward/joinBackward 跨列表边界会破坏结构（正文段末 Delete
      // 会把列表末项连同后面的标题一起吸进同一个 li、列表格式错乱）。
      if (!meta && !event.altKey && !event.shiftKey && (event.key === 'Delete' || event.key === 'Backspace')) {
        if (mergeParagraphWithAdjacentList(event.key === 'Delete')) {
          event.preventDefault()
          return true
        }
      }
      // Ctrl+S 保存
      if (meta && !event.altKey && event.key.toLowerCase() === 's') {
        event.preventDefault()
        emit('save-shortcut')
        return true
      }
      // Ctrl+H 查找替换
      if (meta && !event.altKey && event.key.toLowerCase() === 'h') {
        event.preventDefault()
        toggleFindReplace()
        return true
      }
      // Ctrl+F 查找（同一面板仅查找行，浏览器默认「页面内查找」让位）
      if (meta && !event.altKey && event.key.toLowerCase() === 'f') {
        event.preventDefault()
        openFindOnly()
        return true
      }
      // Ctrl+K 插入/编辑链接：与工具栏按钮同入口（openLinkPopover 自带空选区守卫），
      // preventDefault 抢占浏览器地址栏聚焦快捷键
      if (meta && !event.altKey && event.key.toLowerCase() === 'k') {
        event.preventDefault()
        openLinkPopover()
        return true
      }
      // Ctrl+Shift+V 纯文本粘贴：置一次性标记，随后的原生 paste 事件在
      // handlePaste 里按纯文本插入（keydown 先于 paste 触发）
      if (meta && event.shiftKey && event.key.toLowerCase() === 'v') {
        pastePlainTextOnce.value = true
        return false
      }
      // Ctrl+. 切换 AI 改写面板（编辑器焦点时 PM 可能不冒泡到 window，此处直接处理）
      if (meta && !event.altKey && event.key === '.') {
        event.preventDefault()
        event.stopPropagation()
        emit('open-right-panel', 'rewrite')
        return true
      }
      // Alt+0~5 切标题（0=正文，1-5=h1-h5）
      if (event.altKey && !meta && /^[0-5]$/.test(event.key)) {
        event.preventDefault()
        const n = Number(event.key)
        if (n === 0) setParagraph()
        else setHeading(n as 1 | 2 | 3 | 4 | 5)
        return true
      }
      return false
    },
    // 截图直粘：剪贴板里的图片（截图/复制图片文件）自动压缩上传并插入，
    // 与 WPS 行为对齐；非图片粘贴不走此分支，交还默认处理。
    // 剪贴板来自本编辑器时含分页容器 section[data-pagination-page]，
    // 粘贴会把“页”作为内容节点嵌进当前页（嵌套 section=凭空多出一页）。
    // 剥壳保留内部内容；分页/分节符是真实内容节点，按 WPS 语义保留。
    transformPastedHTML(html) {
      let out = html
      if (out.includes('data-pagination-page')) {
        const shell = document.createElement('div')
        shell.innerHTML = out
        shell.querySelectorAll('section[data-pagination-page]').forEach(sec => {
          sec.replaceWith(...Array.from(sec.childNodes))
        })
        out = shell.innerHTML
      }
      // Word/WPS 语义归一（必须在 cleanPastedHtml 之前：标题 class/mso-list 信号
      // 会被随后的剥 class/mso 样式抹掉）——样式化标题→h1~6、mso-list 段落→ul/ol
      if (isWordHtml(out)) {
        out = normalizeWordHeadings(out)
        out = normalizeWordLists(out)
      }
      // Word/WPS/网页富文本清洗：Office 专有标签/mso 样式/无意义 span 壳剔除
      return cleanPastedHtml(out)
    },
    // 拖拽/粘贴剥壳与缝合（slice 层）：跨页框选拖动时 dragstart 经 serializeForClipboard 的
    // DOM 往返，会把开放的分页壳固化成闭合的 paginationPage 节点存进 dragging.slice，
    // drop 默认替换即把“页”嵌进段落（段落里长出可编辑的小页）。此钩子对内部拖拽、
    // 外部拖入与粘贴三条路径统一剥壳；粘贴路径 transformPastedHTML 已先行剥壳。
    // 另缝合跨页同段接缝：分页把一段拆成「页1半段 + 页2续段」，slice 里是两个
    // 相邻段落块，拖/贴会在接缝处断段换行；续段标记即“接前一段”，据此并回一段。
    transformPasted(slice) {
      return stripPaginationPageNodes(slice)
    },
    handlePaste: (view, event) => {
      const cd = event.clipboardData
      const files = Array.from(cd?.files || []).filter(f => f.type.startsWith('image/'))
      if (files.length) {
        pasteChoice.value = null
        event.preventDefault()
        void (async () => {
          for (const file of files) {
            const url = await uploadImageFile(file)
            if (url) await insertImageAt(url)
          }
        })()
        return true
      }
      // Ctrl+Shift+V（一次性标记）：仅按纯文本插入，不出粘贴选项
      if (pastePlainTextOnce.value) {
        pastePlainTextOnce.value = false
        const text = cd?.getData('text/plain') || ''
        if (text) {
          event.preventDefault()
          editor.value?.commands.insertContent(plainTextToHtml(text))
          return true
        }
      }
      const html = cd?.getData('text/html') || ''
      if (!html) return false
      // 富文本粘贴：默认插入已清洗的 HTML（transformPastedHTML），同时记录
      // 负载并弹出「粘贴选项」胶囊——可一键切换为仅文本（反之亦然）
      const from = view.state.selection.from
      const text = cd?.getData('text/plain') || ''
      window.setTimeout(() => {
        const e = editor.value
        if (!e) return
        const to = e.state.selection.to
        const coords = e.view.coordsAtPos(Math.min(to, e.state.doc.content.size))
        pasteChoice.value = { from, to, applied: 'html', html, text, x: Math.max(8, coords.left), y: coords.bottom + 6 }
      }, 0)
      return false
    },
    // 拖图入编：内部拖拽（moved）落点命中另一张图片时排到其左/右侧同行；
    // 外部文件拖入按鼠标位置插入，命中图片同样排到左/右侧。多文件只有首张
    // 带落点（dropPos 在首次插入后即失效），后续凭插入后的选中态自动同排
    handleDrop: (view, event, slice, moved) => {
      if (moved) return handleImageNodeDrop(view, event, slice)
      const files = Array.from(event.dataTransfer?.files || []).filter(f => f.type.startsWith('image/'))
      if (!files.length) return false
      event.preventDefault()
      const dropPos = view.posAtCoords({ left: event.clientX, top: event.clientY })?.pos
      // 落点几何命中已有图片（图片上或其左右侧空白处）：文件图直接排到它旁边
      let beside: { pos: number; before: boolean } | undefined
      const hit = findDropTargetFigure(view, event.clientX, event.clientY)
      if (hit) {
        try {
          const p = view.posAtDOM(hit.el, 0)
          if (p >= 0) beside = { pos: p, before: hit.before }
        } catch {
          beside = undefined
        }
      }
      void (async () => {
        let first = true
        for (const file of files) {
          const url = await uploadImageFile(file)
          if (!url) continue
          // 首张按落点/目标旁插入，后续不传位置：凭选中态自动追加到同一图片行
          await insertImageAt(url, first ? dropPos : undefined, first ? beside : undefined)
          first = false
        }
      })()
      return true
    },
    handleDOMEvents: {
      // 行高拖拽：悬停行下边缘出 row-resize 光标；按下后拖动实时预览，
      // 松手一次性提交 rowHeight（可撤销）。右缘让位给列宽把手。
      mousemove: (view, event) => {
        if (rowResizeDrag) return true
        const mouse = event as MouseEvent
        if (props.readonly || props.diffMode) return false
        const hit = tableRowBorderHit(mouse.target, mouse.clientX, mouse.clientY)
        if (hit) {
          view.dom.style.cursor = 'row-resize'
          return false
        }
        if (view.dom.style.cursor === 'row-resize') view.dom.style.cursor = ''
        return false
      },
      mousedown: (view, event) => {
        if (props.readonly || props.diffMode) return false
        const mouse = event as MouseEvent
        if (mouse.button === 2) {
          const target = mouse.target instanceof Element ? mouse.target : null
          const table = target?.closest('table')
          const existing = view.state.selection
          if (table && existing instanceof CellSelection) {
            const coords = view.posAtCoords({ left: mouse.clientX, top: mouse.clientY })
            const targetCell = target?.closest('td,th')
            const insideExisting = !!targetCell?.classList.contains('selectedCell') || (!!coords && coords.pos >= existing.from && coords.pos <= existing.to)
            if (insideExisting) {
              tableContextMenuSelection = { anchor: existing.$anchorCell.pos, head: existing.$headCell.pos }
              // 不阻止浏览器的 contextmenu，只阻止 PM 后续的单格 mousedown 处理。
              return true
            }
          }
          tableContextMenuSelection = null
        }
        const hit = mouse.button === 0 ? tableRowBorderHit(mouse.target, mouse.clientX, mouse.clientY) : null
        if (!hit) return false
        const trEl = hit.closest('tr')
        if (!(trEl instanceof HTMLTableRowElement)) return false
        let rowPos: number
        try {
          rowPos = view.posAtDOM(trEl, 0) - 1
        } catch {
          return false
        }
        const rowNode = view.state.doc.nodeAt(rowPos)
        if (!rowNode || rowNode.type.name !== 'tableRow') return false
        event.preventDefault()
        const startHeight = Math.max(24, Math.round(trEl.getBoundingClientRect().height))
        rowResizeDrag = { rowPos, rowEl: trEl, startY: mouse.clientY, startHeight }
        // 与图片缩放同一冻结口径：预览期不分页重排，松手单事务提交后一次回流
        view.dom.classList.add('layout-drag-frozen')
        const onMove = (ev: MouseEvent) => {
          if (!rowResizeDrag) return
          const next = Math.max(24, rowResizeDrag.startHeight + Math.round(ev.clientY - rowResizeDrag.startY))
          rowResizeDrag.rowEl.style.height = `${next}px`
        }
        const onUp = () => {
          window.removeEventListener('mousemove', onMove)
          window.removeEventListener('mouseup', onUp)
          const drag = rowResizeDrag
          rowResizeDrag = null
          view.dom.style.cursor = ''
          view.dom.classList.remove('layout-drag-frozen')
          if (!drag) return
          const finalHeight = Math.max(24, Math.round(parseFloat(drag.rowEl.style.height) || drag.startHeight))
          drag.rowEl.style.height = ''
          // 拖拽期间无事务，行位置稳定；提交单事务（自定义撤销栈一次可撤）
          const node = view.state.doc.nodeAt(drag.rowPos)
          if (!node || node.type.name !== 'tableRow') return
          if ((node.attrs.rowHeight ?? null) === finalHeight) return
          view.dispatch(view.state.tr.setNodeMarkup(drag.rowPos, null, { ...node.attrs, rowHeight: finalHeight }))
        }
        window.addEventListener('mousemove', onMove)
        window.addEventListener('mouseup', onUp)
        return true
      },
      // 右键命中留痕时弹出“接受/拒绝该修订”菜单。只读的送审人处理页
      // 仍允许通过事务落定修订，但不会开放普通文本编辑。
      contextmenu: (view, event) => {
        if (!props.readonly && !props.diffMode) {
          const target = event.target as HTMLElement | null
          const figure = target?.closest('figure.gov-image-figure')
          const table = target?.closest('table')
          if (figure) {
            const pos = view.posAtDOM(figure, 0)
            if (pos >= 0) view.dispatch(view.state.tr.setSelection(NodeSelection.create(view.state.doc, pos)))
            event.preventDefault()
            openObjectContextMenu('image', event.clientX, event.clientY)
            return true
          }
          if (table) {
            // 多格框选（CellSelection）内右键：优先恢复 mousedown 阶段暂存的
            // 整片选区；右键点在选区外才回落为单格选中。
            const coords = view.posAtCoords({ left: event.clientX, top: event.clientY })
            const pending = tableContextMenuSelection
            tableContextMenuSelection = null
            if (pending) {
              try {
                view.dispatch(view.state.tr.setSelection(CellSelection.create(view.state.doc, pending.anchor, pending.head)))
              } catch {
                /* 文档刚被分页事务重建时端点可能失效，交给下方单格兜底。 */
              }
            }
            const existing = view.state.selection
            const targetCell = target?.closest('td,th')
            const insideExisting = existing instanceof CellSelection && !existing.empty && (!!targetCell?.classList.contains('selectedCell') || (!!coords && coords.pos >= existing.from && coords.pos <= existing.to))
            if (coords && !insideExisting) {
              const cell = cellAround(view.state.doc.resolve(coords.pos))
              if (cell) view.dispatch(view.state.tr.setSelection(CellSelection.create(view.state.doc, cell.pos)))
            }
            // 暂存最终框选：菜单打开后的 DOM 选区同步可能把 CellSelection
            // 打回文本选区，菜单动作执行前按此恢复（见 onObjectMenuSelect）
            const menuSel = view.state.selection
            if (menuSel instanceof CellSelection) {
              tableMenuCellSelection = { anchor: menuSel.$anchorCell.pos, head: menuSel.$headCell.pos }
            }
            event.preventDefault()
            openObjectContextMenu('table', event.clientX, event.clientY)
            return true
          }
          if (props.trackChanges && props.canResolveTrack) {
            const coords = view.posAtCoords({ left: event.clientX, top: event.clientY })
            if (coords && findTrackRangeAt(coords.pos)) {
              event.preventDefault()
              openTrackMenu(event.clientX, event.clientY, coords.pos)
              return true
            }
          }
          event.preventDefault()
          // A body context-menu action should use the point that was
          // right-clicked. Preserve an existing text selection when the click
          // lands inside it, matching WPS/Word's context-menu behavior.
          // 单元格框选（CellSelection）的 from/to 是格内文本位置，落点判断
          // 必须换算成单元格范围，否则右键会把框选打回文本选区，合并/删除
          // 等框选操作全部失效。
          const coords = view.posAtCoords({ left: event.clientX, top: event.clientY })
          if (coords) {
            const selection = view.state.selection
            let keepsSelection: boolean
            if (selection instanceof CellSelection) {
              const anchorPos = Math.min(selection.$anchorCell.pos, selection.$headCell.pos)
              const headPos = Math.max(selection.$anchorCell.pos, selection.$headCell.pos)
              // 上界取末格内部最后一个位置（cell start + nodeSize − 1）
              const headNode = view.state.doc.nodeAt(headPos)
              keepsSelection = coords.pos >= anchorPos && coords.pos <= headPos + (headNode ? headNode.nodeSize - 1 : 0)
            } else {
              keepsSelection = !selection.empty && coords.pos >= selection.from && coords.pos <= selection.to
            }
            if (!keepsSelection) {
              try {
                view.dispatch(view.state.tr.setSelection(TextSelection.near(view.state.doc.resolve(coords.pos))))
              } catch {
                /* Keep the current selection when the click is on a non-text boundary. */
              }
            }
          }
          rememberFlowBreakSelection()
          openEditorContextMenu(event.clientX, event.clientY)
          return true
        }
        if (!props.trackChanges || !props.canResolveTrack) return false
        const coords = view.posAtCoords({ left: event.clientX, top: event.clientY })
        if (!coords || !findTrackRangeAt(coords.pos)) return false
        event.preventDefault()
        openTrackMenu(event.clientX, event.clientY, coords.pos)
        return true
      },
      click: (view, event) => {
        // 点击题注：选中所属图片并直接打开属性面板（题注是图片属性的入口之一）
        if (!props.readonly && !props.diffMode) {
          const target = event.target as HTMLElement | null
          const caption = target?.closest('figcaption')
          const figure = target?.closest('figure.gov-image-figure')
          if (caption && figure) {
            const pos = view.posAtDOM(figure, 0)
            if (pos >= 0) {
              view.dispatch(view.state.tr.setSelection(NodeSelection.create(view.state.doc, pos)))
              openImageProperties()
            }
            return true
          }
        }
        if (!props.trackChanges || !props.canResolveTrack) return false
        const coords = view.posAtCoords({ left: event.clientX, top: event.clientY })
        const hit = coords ? findTrackRangeAt(coords.pos) : null
        if (hit) {
          openTrackBarAt(coords!.pos)
        } else {
          closeTrackBar()
        }
        return false
      },
    },
  },
  onCreate({ editor: e }) {
    // 初始加载与外部替换（modelValue watcher）同样先做表格版心归一化
    normalizeTableColwidths(e)
    e.on('transaction', () => {
      tick.value++
      updateSelection()
      updateObjectBars()
      // 修订计数定义在 useEditor 之后：首次同步事务期间处于 TDZ，微任务里再读
      queueMicrotask(refreshTrackCount)
    })
    // 协同：挂载时 provider 可能已完成 sync（重连/热替换），下一轮事件循环补检
    if (isCollab) {
      window.setTimeout(() => {
        if (collabSynced()) scheduleInitialContentApply()
      }, 0)
    }
  },
  onUpdate({ editor: tiptapEditor, transaction }) {
    // 分页引擎的拆页/合并等布局事务（meta pagination=true，均不入撤销栈）
    // 只改页/续节点的归属，不产生用户语义内容。此前每个 pass 都走一遍
    // getHTML+flatten+标题解析的全量序列化并 emit，万字文档一键排版时
    // 上百个 pass 串下来主线程被占满（实测 14s）。改为静默期统一补发：
    // 布局停 300ms 后 emit 一次最终结果，中间态全部跳过。
    if (transaction.getMeta('pagination') === true) {
      scheduleLayoutEmit()
      return
    }
    // 协同分页引擎的装饰更新事务（仅 meta，无 doc step，不产生 Yjs 更新）：
    // 跳过序列化 emit
    if (transaction.getMeta('collabPageLayout') === true) return
    // 协同模式下远程事务同样触发 onUpdate（内容投影语义与旧协同内核一致）
    const html = flatOut(tiptapEditor.getHTML())
    // Pagination layout transactions change only page/continuation nodes.
    // Emitting those intermediate states makes the parent watcher call
    // setContent() again and visually cancels the user's own transaction.
    if (html === lastEmittedHtml) return
    lastEmittedHtml = html
    emit('update:modelValue', html)
    // 协同：仅 leader 发 change（宿主据此自动保存落库，多端并发保存会互相覆盖）；
    // 非 leader 只更新投影（update:modelValue），与旧协同内核语义一致
    if (!isCollab || props.collab?.isLeader) emit('change', html)
    const title = extractH1Title(html)
    if (title && title !== lastEmittedTitle) {
      lastEmittedTitle = title
      emit('title-detected', title)
    }
    fr.onContentChange(tiptapEditor, rootEl.value)
    if (!isCollab) reconcilePageSections()
  },
})

// ── 协同运行时：空房间播种 / 内容自愈 / presence 同步（契约分歧清单 ①）──
// 逻辑自 CollaborativeTiptapEditor 平移，行为保持一致；仅本地模式不初始化。
const collaborationFragment = computed(() => props.collab!.ydoc.getXmlFragment('prosemirror'))
// 非协同模式下不触碰 ydoc（下面所有读取点都先经 isCollab 门控）
const collaborationMeta = isCollab ? props.collab!.ydoc.getMap<boolean>('collab-meta') : null
type CollabSyncableProvider = WebsocketProvider & { synced?: boolean }
const collabSyncable = props.collab?.provider as CollabSyncableProvider | undefined
let initialContentApplied = false
let initialContentTimer: number | null = null
const hasSharedContent = ref(false)

/** provider 是否已完成首次 yjs 同步（WebsocketProvider 带 synced 标记） */
function collabSynced(): boolean {
  return Boolean(collabSyncable?.synced)
}

function handleSharedFragmentChange() {
  hasSharedContent.value = collaborationFragment.value.length > 0
}

/** 片段是否存在任何文本内容（XmlHook 是 y-prosemirror 不再支持的遗留类型，直接忽略） */
function fragmentHasTextualContent(type: Y.XmlFragment | Y.XmlElement | Y.XmlText): boolean {
  if (type instanceof Y.XmlText) return type.toString().trim().length > 0
  if (type instanceof Y.XmlElement || type instanceof Y.XmlFragment) {
    return type.toArray().some(child => fragmentHasTextualContent(child as Y.XmlElement | Y.XmlText))
  }
  return false
}

/**
 * 播种/自愈完成后的投影通知：setContent(html, false) 不触发 onUpdate，
 * 手动 emit 让页面把带 blockId 的 HTML 走既有保存链路落库。
 */
function emitSeededContent() {
  if (!editor.value) return
  const html = editor.value.getHTML()
  lastEmittedHtml = html
  emit('update:modelValue', html)
  if (props.collab?.isLeader) emit('change', html)
}

function applyInitialContentIfEmpty() {
  if (!isCollab || initialContentApplied) return
  // 只读票据不能用初始 HTML 初始化 Yjs；否则首个进入房间的查看者会
  // 产生一条真实文档更新，绕过「view 只能读」的服务端约束。
  if (props.readonly) {
    initialContentApplied = true
    return
  }
  if (collaborationMeta!.get('initialized')) {
    // 自愈「空段落污染」房间：真实内容不存在——整段片段只有无文本的块——
    // 时清掉脏房间重新播种（仅 leader 执行）。
    if (hasSharedContent.value && !fragmentHasTextualContent(collaborationFragment.value)) {
      if (!props.collab?.isLeader) return
      if (editor.value) {
        collaborationFragment.value.delete(0, collaborationFragment.value.length)
        editor.value.commands.setContent(props.collab.initialContent || '<p></p>', false)
        initialContentApplied = true
        emitSeededContent()
      }
    } else {
      initialContentApplied = true
    }
    return
  }
  if (!props.collab?.initialContent) {
    initialContentApplied = true
    return
  }
  // 只有 leader 灌入初始内容，避免多人同时进入空房间重复写入整篇内容
  if (!props.collab.isLeader) return
  if (editor.value) {
    editor.value.commands.setContent(props.collab.initialContent, false)
    collaborationMeta!.set('initialized', true)
    initialContentApplied = true
    emitSeededContent()
  }
}

/** 延迟初始化：等待 awareness 同步其他客户端，避免两客户端同时判定空房间重复写 */
function scheduleInitialContentApply() {
  if (!isCollab) return
  if (initialContentTimer) window.clearTimeout(initialContentTimer)
  initialContentTimer = window.setTimeout(() => {
    initialContentTimer = null
    applyInitialContentIfEmpty()
  }, 250)
}

/** provider 首次同步后再判断共享片段是否为空，避免两客户端同时用初始 HTML 覆盖房间 */
function handleCollabProviderSync(isSynced: boolean) {
  if (!isSynced) return
  handleSharedFragmentChange()
  scheduleInitialContentApply()
  if (editor.value) {
    const html = editor.value.getHTML()
    lastEmittedHtml = html
    emit('update:modelValue', html)
  }
}

if (isCollab && props.collab) {
  collaborationFragment.value.observeDeep(handleSharedFragmentChange)
  handleSharedFragmentChange()
  props.collab.provider.on('sync', handleCollabProviderSync)
}
onBeforeUnmount(() => {
  if (props.collab) props.collab.provider.off('sync', handleCollabProviderSync)
})

// user 身份变化（改名/换色/票据只读切换）同步到 awareness；CollaborationCursor
// 挂载时会以 user 整体覆盖 awareness 的 user 字段，必须带 write 标记，
// 否则 leader 选举（write=true 最小 clientID）在挂载后选不出任何 leader
watch(
  () => props.collab?.user,
  user => {
    if (user) props.collab?.provider.awareness.setLocalStateField('user', { ...user })
  },
)

/** 表格版心归一化：DOCX 允许表格总宽超过版心（Word 里伸进右页边距、纸面照常
 *  显示），编辑器纸张是 overflow:hidden 的固定框，超出只会变成横向滚动或裁切。
 *  外部内容进入编辑器时把超版心的列宽等比压回（列内文字换行补足行数），与
 *  Word「根据窗口自动调整表格」一致。只压有 colwidth 的列：全自适应表
 *  width:100% 不会溢出；混合表压指定列后自适应列照常分摊剩余空间。 */
// onCreate 钩子给的是 @tiptap/core 的 Editor，而 editor.value 是 @tiptap/vue-3 的
// （多了 reactiveState/contentComponent 等）。参数按父类型 core Editor 声明，两处调用都兼容
function normalizeTableColwidths(target: CoreEditor | undefined = editor.value) {
  if (!target) return
  const contentWidth = pageContentWidthPx()
  if (!contentWidth) return
  const tr = target.state.tr
  let changed = false
  target.state.doc.descendants((node, pos) => {
    if (node.type.name !== 'table') return
    let specSum = 0
    node.firstChild?.forEach(cell => {
      const span = Math.max(1, Number(cell.attrs.colspan) || 1)
      const cw = cell.attrs.colwidth as number[] | null
      for (let i = 0; i < span; i += 1) specSum += cw && cw[i] ? cw[i] : 0
    })
    if (!specSum || specSum <= contentWidth) return
    const scale = contentWidth / specSum
    // 与列宽同步/属性写入共用 tableGrid 遍历：按 TableMap 把压缩后的
    // 列宽写回段内每行每格，撤销栈不记（加载态不是编辑历史）
    changed =
      forEachTableCell(tr, { pos, node }, cell => {
        const span = Math.max(1, Number(cell.attrs.colspan) || 1)
        const cw = cell.attrs.colwidth as number[] | null
        if (!Array.isArray(cw) || cw.length !== span) return null
        return cw.map(w => (w ? Math.max(1, Math.round(w * scale)) : w))
      }) || changed
  })
  if (changed) target.view.dispatch(tr.setMeta('addToHistory', false))
}

watch(
  () => props.modelValue,
  val => {
    // 协同模式内容由 yjs 接管，外部 modelValue 单向投影（宿主只读展示用），
    // 不回写编辑器——否则会用本地状态覆盖共享文档
    if (isCollab || !editor.value) return
    if (val === lastEmittedHtml) return
    // 内容等价则视为同一次变更（如清空正文后父层置 ''，编辑器 flatten 后是
    // '<p></p>'）：误判成外部替换会清空撤销栈并把空文档压栈，清空后无法撤销
    if (flattenPagedHtml(editor.value.getHTML()) === (val || '')) {
      lastEmittedHtml = val || ''
      return
    }
    const pagedValue = toPagedHtml(val || '')
    if (val !== lastEmittedHtml && pagedValue !== editor.value.getHTML()) {
      suppressTrack.value = true
      // 外部替换内容（加载/导入/恢复版本）时清空分页撤销栈与成分改判表，避免串文档
      editorPaginationHistory.clear()
      formatRoleOverrides.value = []
      editor.value.commands.setContent(pagedValue, false)
      normalizeTableColwidths()
      suppressTrack.value = false
    }
  },
)

watch(
  () => [props.readonly, props.diffMode],
  () => {
    // 预览最终稿期间强制只读，不受 readonly 变化影响
    if (props.viewMode === 'final') return
    editor.value?.setEditable(!props.readonly && !props.diffMode)
  },
)

// 修订开关/对比模式切换后立即对齐计数（transaction 监听覆盖文档变化，这里覆盖模式切换）
watch(
  () => [props.trackChanges, props.diffMode],
  () => {
    resetTrackNav()
    refreshTrackCount()
  },
)

// “查看最终稿 / 查看修订”切换：final 内存渲染接受后的干净稿、强制只读、不落库；切回恢复原留痕
let markupStash: string | null = null
watch(
  () => props.viewMode,
  mode => {
    if (!editor.value) return
    if (mode === 'final') {
      markupStash = editor.value.getHTML()
      suppressTrack.value = true
      // 第二参 false：不触发 onUpdate，预览不会回写到 v-model / 不产生保存
      editor.value.commands.setContent(resolveTrackedHtml(markupStash, 'accept'), false)
      suppressTrack.value = false
      editor.value.setEditable(false)
    } else {
      if (markupStash != null) {
        suppressTrack.value = true
        editor.value.commands.setContent(markupStash, false)
        suppressTrack.value = false
        markupStash = null
      }
      editor.value.setEditable(!props.readonly && !props.diffMode)
    }
  },
)

// ===== 页眉页脚编辑态：工具栏格式命令路由（WPS：双击页眉后开始选项卡对其生效） =====
const chromeOverlayRef = ref<InstanceType<typeof PageChromeOverlay> | null>(null)
const chromeEditing = ref(false)
function chromeEditorEl(): HTMLElement | null {
  return chromeEditing.value ? (chromeOverlayRef.value?.getChromeEditorEl() ?? null) : null
}
function chromeSelectionInside(): boolean {
  const el = chromeEditorEl()
  if (!el) return false
  const sel = window.getSelection()
  if (!sel || sel.rangeCount === 0) return false
  const node = sel.anchorNode
  return !!node && el.contains(node)
}
function chromeCommandState(command: string): boolean {
  try {
    return document.queryCommandState(command)
  } catch {
    return false
  }
}
/** 编辑态开关类格式（B/I/U/S）转发到页眉编辑 DOM；返回 true 表示已处理 */
function routeChromeToggle(command: 'bold' | 'italic' | 'underline' | 'strikeThrough'): boolean {
  const el = chromeEditorEl()
  if (!el || !chromeSelectionInside()) return false
  el.focus()
  document.execCommand(command)
  return true
}
/** 编辑态样式类格式（字体/字号/颜色）以选区包裹 span 实现 */
function routeChromeStyle(prop: 'font-family' | 'font-size' | 'color', value: string): boolean {
  const el = chromeEditorEl()
  if (!el || !chromeSelectionInside()) return false
  const sel = window.getSelection()
  if (!sel || sel.isCollapsed) {
    ElMessage.info('请先选中页眉文字')
    return true
  }
  el.focus()
  const range = sel.getRangeAt(0)
  const span = document.createElement('span')
  span.style.setProperty(prop, value)
  try {
    span.appendChild(range.extractContents())
    range.insertNode(span)
    sel.removeAllRanges()
    const after = document.createRange()
    after.selectNodeContents(span)
    sel.addRange(after)
  } catch {
    /* 跨节点包裹失败时放弃，不阻断 */
  }
  return true
}
/** 页眉编辑态点击工具栏：阻止按钮抢焦点（blur 会立即提交页眉编辑） */
function onToolbarMouseDown(event: MouseEvent) {
  if (chromeEditing.value) event.preventDefault()
}

/** 页眉编辑态选区的计算样式（工具栏字体/字号/颜色回显） */
function chromeSelectionStyle(): CSSStyleDeclaration | null {
  if (!chromeSelectionInside()) return null
  const node = window.getSelection()?.anchorNode
  const target = node ? (node.nodeType === 1 ? (node as HTMLElement) : node.parentElement) : null
  return target ? getComputedStyle(target) : null
}

// active 状态（依赖 tick 触发重算；页眉页脚编辑态读命令路由状态）
const isBold = computed(() => {
  if (chromeEditing.value) return chromeCommandState('bold')
  void tick.value
  return !!editor.value?.isActive('bold')
})
const isItalic = computed(() => {
  if (chromeEditing.value) return chromeCommandState('italic')
  void tick.value
  return !!editor.value?.isActive('italic')
})
const isStrike = computed(() => {
  if (chromeEditing.value) return chromeCommandState('strikeThrough')
  void tick.value
  return !!editor.value?.isActive('strike')
})
const isOL = computed(() => {
  void tick.value
  return !!editor.value?.isActive('orderedList')
})
const isUL = computed(() => {
  void tick.value
  return !!editor.value?.isActive('bulletList')
})
const isUnderline = computed(() => {
  if (chromeEditing.value) return chromeCommandState('underline')
  void tick.value
  return !!editor.value?.isActive('underline')
})
const isLink = computed(() => {
  void tick.value
  return !!editor.value?.isActive('link')
})
const isCodeBlock = computed(() => {
  void tick.value
  return !!editor.value?.isActive('codeBlock')
})
const canSetLink = computed(() => {
  void tick.value
  const e = editor.value
  return !!e && !props.readonly && !props.diffMode && !e.state.selection.empty
})
const canRequestComment = computed(() => {
  void tick.value
  const e = editor.value
  return !!e && !props.readonly && !props.diffMode && !e.state.selection.empty
})
const isBlockquote = computed(() => {
  void tick.value
  return !!editor.value?.isActive('blockquote')
})
const alignLeft = computed(() => {
  void tick.value
  return !!editor.value?.isActive({ textAlign: 'left' })
})
const alignCenter = computed(() => {
  void tick.value
  return !!editor.value?.isActive({ textAlign: 'center' })
})
const alignRight = computed(() => {
  void tick.value
  return !!editor.value?.isActive({ textAlign: 'right' })
})
const alignJustify = computed(() => {
  void tick.value
  return !!editor.value?.isActive({ textAlign: 'justify' })
})
const alignDistribute = computed(() => {
  void tick.value
  return !!editor.value?.isActive({ textAlign: 'distribute' })
})
const selAlign = computed<'left' | 'center' | 'right' | 'justify' | 'distribute'>(() => {
  void tick.value
  if (editor.value?.isActive({ textAlign: 'center' })) return 'center'
  if (editor.value?.isActive({ textAlign: 'right' })) return 'right'
  if (editor.value?.isActive({ textAlign: 'justify' })) return 'justify'
  if (editor.value?.isActive({ textAlign: 'distribute' })) return 'distribute'
  return 'left'
})
const alignIcon = computed(() => {
  void tick.value
  if (selAlign.value === 'center') return AlignCenterIcon
  if (selAlign.value === 'right') return AlignRightIcon
  if (selAlign.value === 'justify') return AlignJustifyIcon
  return AlignLeftIcon
})
const ORDERED_TYPE_TO_STYLE: Record<string, ListStyle> = {
  '1': 'decimal',
  a: 'lower-alpha',
  A: 'upper-alpha',
  i: 'lower-roman',
  I: 'upper-roman',
}
const activeListStyle = computed<ListStyle | ''>(() => {
  void tick.value
  if (editor.value?.isActive('bulletList')) {
    return (editor.value.getAttributes('bulletList').listStyleType as ListStyle) || 'disc'
  }
  if (editor.value?.isActive('orderedList')) {
    const attrs = editor.value.getAttributes('orderedList') as { listStyleType?: ListStyle; type?: string | null }
    return attrs.listStyleType || ORDERED_TYPE_TO_STYLE[attrs.type || '1'] || 'decimal'
  }
  return ''
})
const canLiftListItem = computed(() => {
  void tick.value
  return !!editor.value?.can().liftListItem('listItem')
})
const canSinkListItem = computed(() => {
  void tick.value
  return !!editor.value?.can().sinkListItem('listItem')
})
const canUndo = computed(() => {
  void tick.value
  // 协同：Collaboration 扩展注册的 yjs 版 undo 命令（跨端协调的撤销）
  if (isCollab) return !!editor.value?.can().undo()
  return editorPaginationHistory.canUndo()
})
const canRedo = computed(() => {
  void tick.value
  if (isCollab) return !!editor.value?.can().redo()
  return editorPaginationHistory.canRedo()
})
const activeColor = computed(() => {
  void tick.value
  if (chromeEditing.value) return ''
  return (editor.value?.getAttributes('textStyle').color as string) || ''
})
const activeHighlight = computed(() => {
  void tick.value
  return (editor.value?.getAttributes('highlight').color as string) || ''
})
const activeFontFamily = computed(() => {
  void tick.value
  if (chromeEditing.value) {
    const cs = chromeSelectionStyle()
    return cs ? normalizeFontFamilyForSelect(cs.fontFamily) : ''
  }
  const mark = editor.value?.getAttributes('textStyle').fontFamily as string | undefined
  if (mark) {
    const normalized = normalizeFontFamilyForSelect(mark)
    if (normalized) return normalized
  }
  const el = getSelectionStyleElement()
  return el ? normalizeFontFamilyForSelect(getComputedStyle(el).fontFamily) : ''
})
const activeFontSize = computed(() => {
  void tick.value
  if (chromeEditing.value) {
    const cs = chromeSelectionStyle()
    return cs ? normalizeFontSizeForSelect(cs.fontSize) : ''
  }
  const mark = editor.value?.getAttributes('textStyle').fontSize as string | undefined
  if (mark) {
    const normalized = normalizeFontSizeForSelect(mark)
    if (normalized) return normalized
  }
  const el = getSelectionStyleElement()
  return el ? normalizeFontSizeForSelect(getComputedStyle(el).fontSize) : ''
})
const activeLineHeight = computed(() => {
  void tick.value
  // 段落级行距属性优先（LineHeight 扩展）；旧文档可能残留 textStyle mark
  // 形式的行距，作为兼容回落；最后回落到计算样式（全局默认 28pt）。
  const nodeAttrs = editor.value?.getAttributes('paragraph').lineHeight as string | undefined
  if (nodeAttrs) {
    const normalized = normalizeLineHeightForSelect(nodeAttrs)
    if (normalized) return normalized
  }
  const mark = editor.value?.getAttributes('textStyle').lineHeight as string | undefined
  if (mark) {
    const normalized = normalizeLineHeightForSelect(mark)
    if (normalized) return normalized
  }
  const el = getSelectionStyleElement()
  return el ? normalizeLineHeightForSelect(getComputedStyle(el).lineHeight) : ''
})
const activeHeading = computed<string>(() => {
  void tick.value
  if (editor.value?.isActive('paragraph')) return '正文'
  for (const level of [1, 2, 3, 4, 5] as const) {
    if (editor.value?.isActive('heading', { level })) {
      return HEADINGS.find(h => h.value === 'h' + level)?.name || ''
    }
  }
  return ''
})
type HeadingLevel = 1 | 2 | 3 | 4 | 5

function getHtml() {
  return flatOut(editor.value?.getHTML() || '')
}
// 分页稿：保留物理页节点（section[data-pagination-page]），供打印按所见逐页还原并渲染页码
function getPagedHtml() {
  // 协同派生分页：按本地测量出的页带（doc 切片区间）序列化成分页稿，
  // 页码/页眉页脚装饰与本地模式共用 decoratePagedHtml
  if (isCollab && editor.value) {
    const bands = collabPagination?.api.getBands() || []
    return decoratePagedHtml(buildBandedPagedHtml(editor.value.view, bands), activePageLayout.value)
  }
  return decoratePagedHtml(editor.value?.getHTML() || '', activePageLayout.value)
}
function getText() {
  return editor.value?.getText() || ''
}
function getSelectedText() {
  const e = editor.value
  if (!e || e.state.selection.empty) return ''
  const { from, to } = e.state.selection
  return e.state.doc.textBetween(from, to, ' ').trim()
}
function clear() {
  if (!editor.value) return
  // 协同：清空经事务同步给所有端；本地：保持分页结构（单页空稿）
  if (isCollab) editor.value.commands.clearContent(true)
  else editor.value.commands.setContent(toPagedHtml('<p></p>'), true)
}
function setHeading(level: HeadingLevel) {
  editor.value?.chain().focus().setHeading({ level }).run()
}
function setParagraph() {
  editor.value?.chain().focus().setParagraph().run()
}
function setFontFamily(fontFamily: string) {
  if (!fontFamily) return
  if (routeChromeStyle('font-family', fontFamily)) return
  editor.value?.chain().focus().setMark('textStyle', { fontFamily }).run()
  syncBlockStyleToCoveredBlocks({ fontFamily })
}
function setFontSize(fontSize: string) {
  if (!fontSize) return
  if (routeChromeStyle('font-size', fontSize)) return
  editor.value?.chain().focus().setMark('textStyle', { fontSize }).run()
  syncBlockStyleToCoveredBlocks({ fontSize })
}
function setLineHeight(lineHeight: string) {
  if (!lineHeight) return
  // 行距是段落级属性：此前误用 textStyle mark，光标无选区时只写入存储 mark，
  // 既有段落不变而触发器显示已切换（假生效）。走扩展命令更新 paragraph/heading。
  editor.value?.chain().focus().setLineHeight(lineHeight).run()
}
function clearInlineStyle() {
  const e = editor.value
  if (!e) return
  const chain = e.chain().focus()
  FORMAT_MARK_NAMES.forEach(name => {
    if (e.schema.marks[name]) chain.unsetMark(name)
  })
  chain.clearNodes().unsetTextAlign().run()
}
// 格式刷涉及的字符格式 mark（与 clearInlineStyle 保持一致）；上下标与超链接
// 不在清单时「清除格式」清不掉、「格式刷」刷不过去，必须同源
const FORMAT_MARK_NAMES = ['bold', 'italic', 'underline', 'strike', 'textStyle', 'color', 'highlight', 'govSuperscript', 'govSubscript', 'link']
/** 采集光标所在段落的版式属性（格式刷段落格式部分） */
function collectParagraphAttrs(e: CoreEditor): Record<string, unknown> | null {
  const { $from } = e.state.selection
  const block = $from.parent.isTextblock ? $from.parent : null
  if (!block) return null
  const attrs: Record<string, unknown> = {}
  PAINTER_PARAGRAPH_ATTRS.forEach(key => {
    attrs[key] = (block.attrs as Record<string, unknown>)[key] ?? null
  })
  return attrs
}

/** 把复制的段落版式刷到选区覆盖的段落/标题块上 */
function applyParagraphFormat(e: CoreEditor, from: number, to: number) {
  const attrs = formatParagraphClipboard.value
  if (!attrs) return
  const tr = e.state.tr
  e.state.doc.nodesBetween(from, to, (node, pos) => {
    if (node.isBlock && (node.type.name === 'paragraph' || node.type.name === 'heading')) {
      const next = { ...node.attrs } as Record<string, unknown>
      PAINTER_PARAGRAPH_ATTRS.forEach(key => {
        next[key] = attrs[key] ?? null
      })
      tr.setNodeMarkup(pos, undefined, next)
    }
  })
  if (tr.docChanged) e.view.dispatch(tr.setMeta('addToHistory', true))
}

/** Esc / 再次双击退出格式刷（含锁定态） */
function cancelFormatPainter() {
  formatPainterActive.value = false
  formatPainterLocked.value = false
  formatClipboard.value = []
  formatParagraphClipboard.value = null
}

/** 双击格式刷：进入锁定连续刷。dblclick 前浏览器会先派发两次 click，
 *  第二次 click 已把激活态消费掉（应用并退出），这里带锁重新复制 */
function lockFormatPainter() {
  formatPainterLocked.value = true
  formatPainterActive.value = false
  formatClipboard.value = []
  toggleFormatPainter()
}

/** 格式刷：首次点击复制选区格式并进入激活态；再次点击时把格式应用到当前选区并退出 */
function toggleFormatPainter() {
  const e = editor.value
  if (!e) return
  // 已激活 → 应用到当前选区
  if (formatPainterActive.value) {
    if (e.state.selection.empty) {
      // 空选区再次点击视为放弃
      cancelFormatPainter()
      return
    }
    const { from, to } = e.state.selection
    const tr = e.state.tr
    // 先清除目标原有字符格式，再贴上复制的格式（替换语义）
    FORMAT_MARK_NAMES.forEach(name => {
      const type = e.schema.marks[name]
      if (type) tr.removeMark(from, to, type)
    })
    formatClipboard.value.forEach(m => tr.addMark(from, to, m))
    e.view.dispatch(tr.setMeta('addToHistory', true))
    applyParagraphFormat(e, from, to)
    if (formatPainterLocked.value) {
      ElMessage.success('已应用格式（连续刷锁定中，Esc 退出）')
    } else {
      formatPainterActive.value = false
      formatClipboard.value = []
      formatParagraphClipboard.value = null
      ElMessage.success('已应用格式')
    }
    return
  }
  // 未激活 → 复制当前选区格式
  if (e.state.selection.empty) {
    ElMessage.warning('请先选中要复制格式的文本')
    return
  }
  const { from, to } = e.state.selection
  const marks: ProseMirrorMark[] = []
  e.state.doc.nodesBetween(from, to, node => {
    node.marks.forEach(m => {
      if (FORMAT_MARK_NAMES.includes(m.type.name) && !marks.some(x => x.type.name === m.type.name)) marks.push(m)
    })
  })
  if (!marks.length) {
    ElMessage.warning('选中的文本没有可复制的格式')
    return
  }
  formatClipboard.value = marks
  formatParagraphClipboard.value = collectParagraphAttrs(e)
  formatPainterActive.value = true
  ElMessage.success(formatPainterLocked.value ? '已复制格式（连续刷锁定中），选中目标后点击应用' : '已复制格式，选中目标文本后再次点击应用')
}
function undo() {
  const e = editor.value
  if (!e || !e.view) return
  // 协同模式撤销由 yjs UndoManager 接管（回滚自己他端不受影响）
  if (isCollab) {
    e.chain().focus().undo().run()
    return
  }
  editorPaginationHistory.undo(e.view, PaginationPage.name)
  e.commands.focus()
}
function redo() {
  const e = editor.value
  if (!e || !e.view) return
  if (isCollab) {
    e.chain().focus().redo().run()
    return
  }
  editorPaginationHistory.redo(e.view, PaginationPage.name)
  e.commands.focus()
}
function toggleUnderline() {
  if (routeChromeToggle('underline')) return
  editor.value?.chain().focus().toggleUnderline().run()
}
/**
 * 段落与相邻列表块的 Delete/Backspace 合并（WPS 语义），返回 true 表示已处理。
 * - 段末 Delete + 后跟列表：列表首项首段内容并入当前段，删除首项（列表空则整删）。
 * - 段首 Backspace + 前接列表：当前段内容并入列表末项末段，删除当前段。
 * PM 默认 joinForward/joinBackward 跨列表边界会破坏结构（末项与后续标题
 * 被吸进同一个 li），因此这两个方向必须自管；其余组合交默认。
 */
function mergeParagraphWithAdjacentList(forward: boolean): boolean {
  const e = editor.value
  if (!e || props.readonly || props.diffMode) return false
  const { state } = e
  const { selection } = state
  if (!selection.empty) return false
  const { $head } = selection
  // 当前块必须是页面直接子段落：doc(0) > paginationPage(1) > paragraph(2)
  if ($head.depth < 3) return false
  if ($head.node(1).type.name !== 'paginationPage') return false
  const para = $head.node(2)
  if (para.type.name !== 'paragraph') return false
  if (forward && $head.pos !== $head.end(2)) return false
  if (!forward && $head.pos !== $head.start(2)) return false

  const pageNode = $head.node(1)
  const paraIndex = $head.index(1)
  const adjacentIndex = forward ? paraIndex + 1 : paraIndex - 1
  if (adjacentIndex < 0 || adjacentIndex >= pageNode.childCount) return false
  const adjacent = pageNode.child(adjacentIndex)
  if (adjacent.type.name !== 'bulletList' && adjacent.type.name !== 'orderedList') return false

  const tr = state.tr
  let listOffset = 0
  for (let i = 0; i < adjacentIndex; i += 1) listOffset += pageNode.child(i).nodeSize
  const listStart = $head.start(1) + listOffset
  const listEnd = listStart + adjacent.nodeSize

  if (forward) {
    const firstItem = adjacent.firstChild
    if (!firstItem) return false
    // 仅接管「首项=单文本块」的简单结构：首项带嵌套子列表时内容搬移会丢
    // 子列表，宁可不响应也不毁数据。
    if (firstItem.childCount !== 1 || !firstItem.firstChild?.isTextblock) return false
    const content = firstItem.firstChild.content
    if (adjacent.childCount === 1) tr.delete(listStart, listEnd)
    else tr.delete(listStart, listStart + firstItem.nodeSize)
    if (content.size > 0) {
      const insertPos = tr.mapping.map($head.pos)
      tr.insert(insertPos, content)
      tr.setSelection(TextSelection.create(tr.doc, insertPos + content.size))
    } else {
      const mapped = Math.min(Math.max(1, tr.mapping.map($head.pos)), tr.doc.content.size - 1)
      tr.setSelection(TextSelection.near(tr.doc.resolve(mapped), -1))
    }
  } else {
    if (pageNode.childCount <= 1) return false // 页面唯一段落不删，交给默认
    const lastItem = adjacent.lastChild
    if (!lastItem) return false
    // 末项内最后一个 textblock 的内容末位置（相对末项内容起点：offset+size）
    const lastItemStart = listEnd - 1 - lastItem.nodeSize
    let lastTextEnd = -1
    lastItem.forEach((child, offset) => {
      if (child.isTextblock) lastTextEnd = lastItemStart + 1 + offset + child.content.size
    })
    if (lastTextEnd < 0) return false
    const content = para.content
    const paraStart = $head.before(2)
    tr.delete(paraStart, paraStart + para.nodeSize)
    if (content.size > 0) {
      const insertPos = tr.mapping.map(lastTextEnd)
      tr.insert(insertPos, content)
      tr.setSelection(TextSelection.create(tr.doc, insertPos + content.size))
    } else {
      const mapped = Math.min(Math.max(1, tr.mapping.map(lastTextEnd)), tr.doc.content.size - 1)
      tr.setSelection(TextSelection.near(tr.doc.resolve(mapped), -1))
    }
  }
  e.view.dispatch(tr)
  e.view.focus()
  return true
}

function toggleBlockquote() {
  editor.value?.chain().focus().toggleBlockquote().run()
}
function setAlign(alignment: 'left' | 'center' | 'right' | 'justify' | 'distribute') {
  editor.value?.chain().focus().setTextAlign(alignment).run()
}
/** 选区折叠时取光标所在词的文档区间：西文取整词，CJK 取单字；取不到返回 null */
function wordRangeAtCursor(e: CoreEditor): { from: number; to: number } | null {
  const { $from, empty } = e.state.selection
  if (!empty || !$from.parent.isTextblock) return null
  let text = ''
  $from.parent.forEach(child => {
    if (child.isText) text += child.text || ''
  })
  const offset = $from.parentOffset
  if (offset > text.length) return null
  const isWord = (ch: string) => /[\p{L}\p{N}_]/u.test(ch)
  const isCJK = (ch: string) => /\p{Script=Han}/u.test(ch)
  let start: number
  let end: number
  if (isWord(text[offset] || '')) {
    if (isCJK(text[offset] || '')) {
      start = offset
      end = offset + 1
    } else {
      let s = offset
      while (s > 0 && isWord(text[s - 1] || '')) s -= 1
      let e2 = offset + 1
      while (e2 < text.length && isWord(text[e2] || '')) e2 += 1
      start = s
      end = e2
    }
  } else if (offset > 0 && isWord(text[offset - 1] || '')) {
    end = offset
    start = offset - 1
    if (!isCJK(text[start] || '')) {
      while (start > 0 && isWord(text[start - 1] || '')) start -= 1
    }
  } else {
    return null
  }
  const base = $from.start()
  return { from: base + start, to: base + end }
}

/** 字色/背景色应用：有选区直接作用；光标无选区时兜底作用到所在词/字（点色即上色，
 *  此前无选区点色只写入「后续输入」存储标记，文档毫无变化——用户视角即「填不进去」） */
function applyMarkToSelectionOrWord(apply: (from: number, to: number) => void) {
  const e = editor.value
  if (!e) return
  const sel = e.state.selection
  if (!sel.empty) {
    apply(sel.from, sel.to)
    return
  }
  const word = wordRangeAtCursor(e)
  if (word) apply(word.from, word.to)
}

/** 框选整段（选区覆盖块全部内容）时把样式同步到块节点：
 *  标题序号/列表前缀是 ::before/::marker 伪元素，样式从块元素继承——只改文字
 *  span 时前缀不跟随；列表项的前缀挂在 li 上，段落被整段覆盖时 li 一并同步。
 *  部分选中不动块属性（前缀保持原样，与 WPS 一致）。 */
function syncBlockStyleToCoveredBlocks(patch: { color?: string | null; fontFamily?: string | null; fontSize?: string | null }) {
  const e = editor.value
  if (!e) return
  const { from, to, empty } = e.state.selection
  if (empty) return
  const covered: Array<number> = []
  e.state.doc.nodesBetween(from, to, (node, pos) => {
    if (node.type.name !== 'paragraph' && node.type.name !== 'heading') return
    if (!node.content.size) return
    const contentStart = pos + 1
    const contentEnd = pos + 1 + node.content.size
    if (from <= contentStart && to >= contentEnd) covered.push(pos)
    return true
  })
  if (!covered.length) return
  const tr = e.state.tr
  const done = new Set<number>()
  let touched = false
  for (const pos of covered) {
    // 段落自身 + 所在列表项（若在 li 内）：resolve 后沿深度找 listItem
    const $pos = tr.doc.resolve(pos + 1)
    const targets: Array<number> = [pos]
    for (let depth = $pos.depth; depth > 0; depth -= 1) {
      if ($pos.node(depth).type.name === 'listItem') {
        targets.push($pos.before(depth))
        break
      }
    }
    for (const target of targets) {
      if (done.has(target)) continue
      done.add(target)
      const node = e.state.doc.nodeAt(target)
      if (!node) continue
      tr.setNodeMarkup(target, null, { ...node.attrs, ...patch })
      touched = true
    }
  }
  if (touched) e.view.dispatch(tr)
}

function setTextColor(color: string | null | undefined) {
  if (color && routeChromeStyle('color', color)) return
  applyMarkToSelectionOrWord((from, to) => {
    const chain = editor.value?.chain().focus().setTextSelection({ from, to })
    if (!chain) return
    if (!color) chain.unsetColor().run()
    else chain.setColor(color).run()
  })
  syncBlockStyleToCoveredBlocks({ color: color || null })
}
function selectTextColor(color: string | null | undefined) {
  if (color && routeChromeStyle('color', color)) {
    textColorOpen.value = false
    return
  }
  setTextColor(color)
  textColorOpen.value = false
}
function setHighlight(color: string | null | undefined) {
  applyMarkToSelectionOrWord((from, to) => {
    const chain = editor.value?.chain().focus().setTextSelection({ from, to })
    if (!chain) return
    if (!color) chain.unsetHighlight().run()
    else chain.setHighlight({ color }).run()
  })
}
function selectHighlight(color: string | null | undefined) {
  setHighlight(color)
  highlightColorOpen.value = false
}
function toggleCodeBlock() {
  editor.value?.chain().focus().toggleCodeBlock().run()
}
function openLinkPopover() {
  const e = editor.value
  if (!e || e.state.selection.empty) return
  linkUrl.value = String(e.getAttributes('link').href || '')
  linkPopoverOpen.value = true
  window.setTimeout(() => {
    const input = rootEl.value?.querySelector('.tb-link-popover input') as HTMLInputElement | null
    input?.focus()
  }, 0)
}
function closeLinkPopover() {
  linkPopoverOpen.value = false
  linkUrl.value = ''
}
function isSafeLinkUrl(value: string) {
  const url = value.trim()
  if (!url) return false
  if (/^(?:javascript|data|vbscript):/i.test(url)) return false
  return /^(?:https?:\/\/|mailto:|\/\/|\/|#)/i.test(url)
}
function applyLink() {
  const e = editor.value
  const url = linkUrl.value.trim()
  if (!e || !canSetLink.value || !isSafeLinkUrl(url)) {
    ElMessage.warning('请输入有效的 http、https 或 mailto 链接')
    return
  }
  e.chain().focus().setLink({ href: url, target: '_blank', rel: 'noopener noreferrer' }).run()
  closeLinkPopover()
}
function unsetLink() {
  editor.value?.chain().focus().unsetLink().run()
  closeLinkPopover()
}
function setHorizontalRule() {
  editor.value?.chain().focus().setHorizontalRule().run()
}

function nextSectionId(doc: ProseMirrorNode) {
  let max = 1
  const used = new Set<string>()
  doc.descendants(node => {
    const id = node.attrs.sectionId
    if (typeof id !== 'string' || !id) return
    used.add(id)
    const match = id.match(/^section-(\d+)$/)
    if (match) max = Math.max(max, Number(match[1]))
  })
  let candidate = `section-${max + 1}`
  while (used.has(candidate)) {
    max += 1
    candidate = `section-${max + 1}`
  }
  return candidate
}

function pageAncestorDepth($pos: ResolvedPos) {
  for (let depth = $pos.depth; depth >= 0; depth -= 1) {
    if ($pos.node(depth).type.name === PaginationPage.name) return depth
  }
  return -1
}

function directPageChildEnd($pos: ResolvedPos, pageDepth: number) {
  const page = $pos.node(pageDepth)
  const index = Math.min($pos.index(pageDepth), page.childCount - 1)
  if (index < 0) return $pos.start(pageDepth)
  let offset = 0
  for (let childIndex = 0; childIndex <= index; childIndex += 1) offset += page.child(childIndex).nodeSize
  return $pos.start(pageDepth) + offset
}

/** Insert one block-level delimiter and keep the operation as one undo unit. */
function insertFlowBreak(kind: 'page' | 'section' | 'page-section') {
  const e = editor.value
  if (!e || props.readonly || props.diffMode) return
  // 协同派生分页：文档没有页壳，走平文插入（分页/分节符是真实内容节点）
  if (isCollab) {
    insertFlowBreakFlat(kind)
    return
  }
  const state = e.state
  const snapshot = flowBreakSelectionSnapshot
  flowBreakSelectionSnapshot = null
  const newSection = kind !== 'page'
  const sectionId = newSection ? nextSectionId(state.doc) : DEFAULT_SECTION_ID
  let tr = state.tr
  if (snapshot) {
    try {
      const max = tr.doc.content.size
      if (snapshot.kind === 'node') {
        tr.setSelection(NodeSelection.create(tr.doc, Math.max(0, Math.min(max - 1, snapshot.from))))
      } else {
        const anchor = Math.max(1, Math.min(max - 1, snapshot.anchor))
        const head = Math.max(1, Math.min(max - 1, snapshot.head))
        tr.setSelection(TextSelection.create(tr.doc, anchor, head))
      }
    } catch {
      // The document may have changed while the menu was open; use the live
      // selection rather than inserting at an invalid saved position.
    }
  }
  if (!tr.selection.empty && !(tr.selection instanceof NodeSelection)) tr.deleteSelection()

  let $from = tr.doc.resolve(tr.selection.from)
  let pageDepth = pageAncestorDepth($from)
  let insertPos: number | null = null
  let currentSectionId = DEFAULT_SECTION_ID
  if (pageDepth >= 0) {
    currentSectionId = String($from.node(pageDepth).attrs.sectionId || DEFAULT_SECTION_ID)
    if ($from.parent.isTextblock && $from.depth === pageDepth + 1) {
      const paragraphContentStart = $from.start($from.depth)
      if (tr.selection.from === paragraphContentStart) {
        // At the beginning of a paragraph, place the break before the
        // paragraph instead of splitting it and leaving a blank line first.
        insertPos = $from.before($from.depth)
      } else {
        try {
          const splitAt = tr.selection.from
          tr.split(splitAt, 1)
          // `split` inserts the two paragraph boundary tokens around the
          // original position. The right-biased mapping points inside the new
          // paragraph, which makes the block break appear after an extra empty
          // paragraph. Use the boundary between the two split paragraphs.
          insertPos = tr.mapping.map(splitAt, -1) + 1
        } catch {
          insertPos = directPageChildEnd($from, pageDepth)
        }
      }
    } else {
      insertPos = directPageChildEnd($from, pageDepth)
    }
  }

  if (insertPos == null) {
    // A node selection on a table/image may sit at a page boundary. Insert after
    // the selected block when possible; otherwise let ProseMirror find the
    // nearest valid block boundary.
    insertPos = tr.selection instanceof NodeSelection ? tr.selection.to : tr.selection.from
    $from = tr.doc.resolve(Math.max(1, Math.min(tr.doc.content.size - 1, insertPos)))
    pageDepth = pageAncestorDepth($from)
    if (pageDepth >= 0) {
      currentSectionId = String($from.node(pageDepth).attrs.sectionId || DEFAULT_SECTION_ID)
      insertPos = directPageChildEnd($from, pageDepth)
    }
  }

  const type = kind === 'section' ? e.schema.nodes[GovSectionBreak.name] : e.schema.nodes[GovPageBreak.name]
  if (!type || insertPos == null) return
  const node = kind === 'section' ? type.create({ sectionId }) : type.create({ kind, sectionId: kind === 'page-section' ? sectionId : currentSectionId })
  try {
    tr.insert(insertPos, node)
  } catch {
    ElMessage.warning('当前对象位置不支持插入分隔符，请将光标放在正文段落中')
    return
  }

  // A trailing delimiter needs an editable paragraph after it, otherwise the
  // next page would be visually present but have nowhere to place the caret.
  const after = insertPos + node.nodeSize
  try {
    const $after = tr.doc.resolve(after)
    if ($after.parent.type.name === PaginationPage.name && !$after.nodeAfter) {
      const paragraph = e.schema.nodes.paragraph?.create()
      if (paragraph) tr.insert(after, paragraph)
    }
  } catch {
    /* The normal layout pass will keep the document valid if the position moved. */
  }

  // Put the caret into the block immediately after the delimiter. This keeps
  // the insertion point visible and lets the user continue typing naturally;
  // the pagination plugin maps it again if the break creates a new page.
  try {
    tr.setSelection(TextSelection.near(tr.doc.resolve(after), 1))
  } catch {
    /* ProseMirror will retain its nearest valid selection. */
  }

  tr.setMeta('addToHistory', true)
  e.view.dispatch(tr)
  e.view.focus()
  if (newSection) emit('update:page-layout', ensurePageSection(activePageLayout.value, sectionId))
  ElMessage.success(kind === 'page' ? '已插入分页符' : kind === 'section' ? '已插入分节符' : '已插入分页分节符')
}

/**
 * 协同平文模式插入分页/分节符：文档没有页壳，直接在顶层块边界插入内容节点
 * （随 Yjs 同步、落库，派生分页引擎按 forced 断点换页）。与本地模式的差异：
 * 无页节点定位逻辑；节号 v1 恒为默认节（几何全文统一，见 collabPaginationEngine.ts
 * 头注），不触发 ensurePageSection。
 */
function insertFlowBreakFlat(kind: 'page' | 'section' | 'page-section') {
  const e = editor.value
  if (!e) return
  const tr = e.state.tr
  const snapshot = flowBreakSelectionSnapshot
  flowBreakSelectionSnapshot = null
  if (snapshot) {
    try {
      const max = tr.doc.content.size
      if (snapshot.kind === 'node') {
        tr.setSelection(NodeSelection.create(tr.doc, Math.max(0, Math.min(max - 1, snapshot.from))))
      } else {
        const anchor = Math.max(1, Math.min(max - 1, snapshot.anchor))
        const head = Math.max(1, Math.min(max - 1, snapshot.head))
        tr.setSelection(TextSelection.create(tr.doc, anchor, head))
      }
    } catch {
      /* 菜单停留期间文档可能已变化：回落实时选区 */
    }
  }
  if (!tr.selection.empty && !(tr.selection instanceof NodeSelection)) tr.deleteSelection()

  const sel = tr.selection
  let insertPos: number | null = null
  if (sel instanceof NodeSelection) {
    // 图片/表格等对象选中：分隔符放到对象之后
    insertPos = sel.to
  } else {
    const $from = tr.doc.resolve(sel.from)
    if ($from.depth === 1 && $from.parent.isTextblock) {
      if (sel.from === $from.start(1)) {
        // 段首：放在整段之前，避免拆段留空行
        insertPos = $from.before(1)
      } else {
        // 段中：拆段后把分隔符放进接缝（WPS 语义：分页符从光标处分页）
        try {
          tr.split(sel.from, 1)
          insertPos = tr.mapping.map(sel.from, -1) + 1
        } catch {
          try {
            insertPos = tr.doc.resolve(sel.from).after(1)
          } catch {
            insertPos = null
          }
        }
      }
    } else if ($from.depth >= 1) {
      // 深层块（列表项、表格单元格）：放到顶层祖先块之后
      try {
        insertPos = tr.doc.resolve(sel.from).after(1)
      } catch {
        insertPos = null
      }
    }
  }
  if (insertPos == null) insertPos = Math.max(1, tr.doc.content.size - 1)

  const type = kind === 'section' ? e.schema.nodes[GovSectionBreak.name] : e.schema.nodes[GovPageBreak.name]
  if (!type) return
  const node = kind === 'page' ? type.create({ sectionId: DEFAULT_SECTION_ID }) : type.create({ kind, sectionId: DEFAULT_SECTION_ID })
  try {
    tr.insert(insertPos, node)
  } catch {
    ElMessage.warning('当前对象位置不支持插入分隔符，请将光标放在正文段落中')
    return
  }

  // 末尾分隔符后补空段，下一页才有可落光标的位置
  const after = insertPos + node.nodeSize
  try {
    const $after = tr.doc.resolve(after)
    if (!$after.nodeAfter) {
      const paragraph = e.schema.nodes.paragraph?.create()
      if (paragraph) tr.insert(after, paragraph)
    }
  } catch {
    /* 派生布局的下一个测量 pass 会保持文档有效 */
  }

  try {
    tr.setSelection(TextSelection.near(tr.doc.resolve(after), 1))
  } catch {
    /* ProseMirror will retain its nearest valid selection. */
  }

  tr.setMeta('addToHistory', true)
  e.view.dispatch(tr)
  e.view.focus()
  ElMessage.success(kind === 'page' ? '已插入分页符' : kind === 'section' ? '已插入分节符' : '已插入分页分节符')
}

function onBreakCommand(command: string) {
  if (command === 'page-layout') {
    flowBreakSelectionSnapshot = null
    emit('request-page-layout')
    return
  }
  if (command === 'page' || command === 'section' || command === 'page-section') insertFlowBreak(command)
}
/** 压缩并上传单个图片文件，返回可访问 URL（失败返回 null 并提示）。粘贴/拖拽/按钮插入共用此管道。 */
async function uploadImageFile(picked: File): Promise<string | null> {
  let file = picked
  try {
    const result = await compressImageFile(picked)
    file = result.file
    if (result.compressed) {
      ElMessage({
        message: `图片过大已自动压缩：${formatFileSize(result.originalSize)} → ${formatFileSize(file.size)}`,
        type: 'success',
        duration: 2500,
      })
    }
  } catch {
    // 压缩失败按原文件继续上传，不阻断
  }
  // 宿主注入的图片处理（嵌入页：转发对接方存储，失败兜底内联）优先于默认上传
  if (props.imageHandler) {
    return await props.imageHandler(file)
  }
  const formData = new FormData()
  formData.append('file', file)
  try {
    const res = await editorHttp().post<{ url: string }>('/documents/upload-image', formData)
    return res.data?.url || null
  } catch {
    ElMessage.error('图片上传失败')
    return null
  }
}

async function chooseAndUploadImage() {
  return new Promise<string | null>(resolve => {
    const input = document.createElement('input')
    input.type = 'file'
    input.accept = 'image/*'
    input.onchange = async () => {
      const picked = input.files?.[0]
      if (!picked) return resolve(null)
      resolve(await uploadImageFile(picked))
    }
    input.click()
  })
}
/** 当前纸张内容区宽度（px）：插入图片时用于自动适应页宽。 */
function getPageContentWidth() {
  const page = rootEl.value?.querySelector('.gov-pagination-page')
  if (page instanceof HTMLElement) {
    const style = getComputedStyle(page)
    return page.clientWidth - parseFloat(style.paddingLeft || '0') - parseFloat(style.paddingRight || '0')
  }
  return 600
}

/** 按原始宽高与内容区宽度计算插入尺寸：超宽自动缩到页宽内，并回填原始尺寸供"原始尺寸"恢复。 */
function computeImageInsertAttrs(url: string): Promise<Record<string, unknown>> {
  return loadImageMeta(url)
    .then(meta => {
      if (meta.width > 0 && meta.height > 0) {
        // 预留 figure 的 8px padding（border-box），保证插入后图片实际显示宽即属性宽
        const contentWidth = Math.max(24, Math.floor(getPageContentWidth()) - 8)
        const width = Math.min(meta.width, contentWidth)
        const height = Math.round((width * meta.height) / meta.width)
        return { width, height, originalWidth: meta.width, originalHeight: meta.height, lockAspect: true }
      }
      return {}
    })
    .catch(() => ({}))
}

/** 在指定位置（默认当前选区）插入带自动适应尺寸的图片节点，单事务可一步撤销。
 *  选中图片时插入 = 新图排到该图同一行：行内追加或把独立插图包进图片行，
 *  宽度足够自然同排、不足由行的 inline-block 自动换行。插入后选中新图，
 *  连续插入自动同行累积。beside 指定时优先排到目标图片的左/右侧。 */
async function insertImageAt(url: string, pos?: number, beside?: { pos: number; before: boolean }) {
  const e = editor.value
  if (!e || !canEditDoc.value) return
  const attrs = { src: url, ...(await computeImageInsertAttrs(url)) }
  const imageNode = e.state.schema.nodes.image.create(attrs)
  if (beside && insertImageBeside(imageNode, beside.pos, beside.before)) return
  e.chain()
    .focus()
    .command(({ tr, state }) => {
      const sel = state.selection
      if (typeof pos !== 'number' && sel instanceof NodeSelection && sel.node.type.name === 'image') {
        const $pos = state.doc.resolve(sel.from)
        let rowDepth = -1
        for (let d = $pos.depth; d > 0; d -= 1) {
          if ($pos.node(d).type.name === 'govImageRow') {
            rowDepth = d
            break
          }
        }
        if (rowDepth > 0) {
          tr.insert(sel.to, imageNode)
          tr.setSelection(NodeSelection.create(tr.doc, sel.to))
          return true
        }
        const rowType = state.schema.nodes.govImageRow
        if (rowType) {
          // 行宽自适应：两图并排放不下时等比缩到行内（与拖拽路径同口径）
          const sourceEl = e.view.nodeDOM(sel.from)
          const [fitOld, fitNew] = sourceEl instanceof HTMLElement ? fitRowImagePair(sel.node, imageNode, rowAvailableWidth(e.view, sourceEl)) : [sel.node, imageNode]
          const row = rowType.create({ alignment: sel.node.attrs.alignment || 'center' }, [fitOld, fitNew])
          tr.replaceWith(sel.from, sel.to, row)
          // 选中新图（行内第二个子节点），便于继续追加或直接拖拽缩放
          tr.setSelection(NodeSelection.create(tr.doc, sel.from + 1 + fitOld.nodeSize))
          return true
        }
      }
      if (typeof pos === 'number') {
        // replaceRangeWith 会按 schema 计算适配深度（光标落在段内时自动分裂），
        // 直接 insert 块节点到文本位置会产生非法文档
        tr.replaceRangeWith(pos, pos, imageNode)
        const start = tr.mapping.map(pos)
        if (tr.doc.nodeAt(start)?.type.name === 'image') tr.setSelection(NodeSelection.create(tr.doc, start))
        return true
      }
      // 非空文本选区先折叠到末尾：replaceSelectionWith 会吞掉选区内容，
      // 全选状态下插图会把整篇正文清空（与插入表格同口径的防护）。
      if (!sel.empty && !(sel instanceof NodeSelection)) {
        const caret = Math.min(sel.to, state.doc.content.size)
        const collapsed = TextSelection.near(tr.doc.resolve(caret), 1)
        tr.setSelection(collapsed)
      }
      const marker = tr.selection.from
      tr.replaceSelectionWith(imageNode)
      const start = tr.mapping.map(marker)
      if (tr.doc.nodeAt(start)?.type.name === 'image') tr.setSelection(NodeSelection.create(tr.doc, start))
      return true
    })
    .run()
}

/** 将图片节点放到 targetPos 处图片的左/右侧：目标在行内则行内插入，独立
 *  插图则包成同一个图片行。目标失效（异步间隙文档变化）返回 false 交还
 *  调用方走普通插入。 */
function insertImageBeside(imageNode: ProseMirrorNode, targetPos: number, insertBefore: boolean): boolean {
  const e = editor.value
  if (!e) return false
  const targetNode = e.state.doc.nodeAt(targetPos)
  if (!targetNode || targetNode.type.name !== 'image') return false
  const $t = e.state.doc.resolve(targetPos)
  let rowDepth = -1
  for (let d = $t.depth; d > 0; d -= 1) {
    if ($t.node(d).type.name === 'govImageRow') {
      rowDepth = d
      break
    }
  }
  // 行宽自适应：两图并排放不下时等比缩到行内（与拖拽路径同口径）
  const targetEl = e.view.nodeDOM(targetPos)
  const [fitNew, fitTarget] = targetEl instanceof HTMLElement ? fitRowImagePair(imageNode, targetNode, rowAvailableWidth(e.view, targetEl)) : [imageNode, targetNode]
  const tr = e.state.tr
  if (rowDepth > 0) {
    const at = insertBefore ? targetPos : targetPos + targetNode.nodeSize
    tr.insert(at, fitNew)
    if (fitTarget !== targetNode) tr.setNodeMarkup(targetPos, null, fitTarget.attrs)
    tr.setSelection(NodeSelection.create(tr.doc, at))
  } else {
    const rowType = e.state.schema.nodes.govImageRow
    if (!rowType) return false
    const row = rowType.create({ alignment: targetNode.attrs.alignment || 'center' }, insertBefore ? [fitNew, fitTarget] : [fitTarget, fitNew])
    tr.replaceWith(targetPos, targetPos + targetNode.nodeSize, row)
    tr.setSelection(NodeSelection.create(tr.doc, targetPos + 1 + (insertBefore ? 0 : fitTarget.nodeSize)))
  }
  e.view.dispatch(tr)
  return true
}

/** 从拖拽 slice 中取出被拖的图片节点（直接子节点或段落包裹两种形态）。 */
function findDraggedImage(slice: Slice): ProseMirrorNode | null {
  let found: ProseMirrorNode | null = null
  slice.content.forEach(child => {
    if (found) return
    if (child.type.name === 'image') found = child
    else if (child.type.name === 'paragraph')
      child.forEach(grand => {
        if (!found && grand.type.name === 'image') found = grand
      })
  })
  return found
}

/** 按坐标几何命中拖放目标图片：Y 落在图片占用的行带内（块级排版中该行带
 *  专属图片行，不会与文字行重叠）、X 在图片左右各 80px 捕获边界内（含图上）
 *  才视为命中——更远的空地是普通落点不拦，避免无意的行级换位。按 X 与图
 *  中心的关系定左/右侧；同一行多图取水平距离最近者。
 *  注意不能用 posAtCoords 判定"是否文字地盘"：块级布局不存在图片侧面的
 *  光标位，空白落点必然吸附到上下相邻段落，会误杀紧邻空白的并排。 */
function findDropTargetFigure(view: EditorView, x: number, y: number): { el: HTMLElement; before: boolean } | null {
  // 图片旁空白的捕获边界：超出即视为普通空白落点
  const CAPTURE_MARGIN = 80
  const figures = Array.from(view.dom.querySelectorAll('figure.gov-image-figure'))
  let best: { el: HTMLElement; before: boolean; dist: number } | null = null
  for (const el of figures) {
    if (!(el instanceof HTMLElement)) continue
    const rect = el.getBoundingClientRect()
    if (y < rect.top - 4 || y > rect.bottom + 4) continue
    if (x < rect.left - CAPTURE_MARGIN || x > rect.right + CAPTURE_MARGIN) continue
    const center = (rect.left + rect.right) / 2
    const dist = x < rect.left ? rect.left - x : x > rect.right ? x - rect.right : 0
    if (!best || dist < best.dist) best = { el, before: x < center, dist }
  }
  return best ? { el: best.el, before: best.before } : null
}

/** 实测图片所在容器（图片行或页面）的内容可用宽。 */
function rowAvailableWidth(view: EditorView, el: HTMLElement): number {
  void view
  const row = el.closest('.gov-image-row')
  if (row instanceof HTMLElement) return row.clientWidth
  const page = el.closest('.gov-pagination-page')
  if (page instanceof HTMLElement) {
    const cs = getComputedStyle(page)
    return page.clientWidth - parseFloat(cs.paddingLeft || '0') - parseFloat(cs.paddingRight || '0')
  }
  return getPageContentWidth()
}

/** 两图同排的行宽自适应：总宽超过容器可用宽时等比缩小两图（预留行间距与
 *  figure padding），避免 inline-block 立即换行、视觉退化成上下堆叠——
 *  政务图片普遍半宽以上，不缩放则并排几乎必然换行。 */
function fitRowImagePair(a: ProseMirrorNode, b: ProseMirrorNode, available: number): [ProseMirrorNode, ProseMirrorNode] {
  const ROW_SPACING = 14
  const avail = available - ROW_SPACING - 8 * 2
  const wa = Number(a.attrs.width) || 300
  const wb = Number(b.attrs.width) || 300
  if (avail < 48 || wa + wb <= avail) return [a, b]
  const scale = avail / (wa + wb)
  const shrink = (node: ProseMirrorNode): ProseMirrorNode => {
    const w = Math.max(24, Math.round((Number(node.attrs.width) || 300) * scale))
    const h = Number(node.attrs.height) || 0
    return node.type.create({ ...node.attrs, width: w, height: h > 0 ? Math.round(h * scale) : h }, node.content, node.marks)
  }
  return [shrink(a), shrink(b)]
}

/** 内部拖拽已有图片落到另一张图片上：按落点在目标图水平中点的左/右侧，
 *  排到目标图的左侧或右侧同行（源节点先删后插，单事务一步撤销）。两图
 *  总宽超过行宽时自动等比缩小到行内。未命中图片 / 找不到源节点 / 结构
 *  异常时返回 false 交还 PM 默认拖放。 */
// 拖拽/粘贴剥壳的 slice 层实现：分页容器是排版产物而非文档内容，只保留其子节点
// （分页/分节符是真实内容节点，随子节点一并保留）。剥壳后开放深度最多剩段落层。
// 剥壳同时缝合续段接缝（见 transformPasted 注释），无页可剥的粘贴路径也照常缝合。
function stripPaginationPageNodes(slice: Slice): Slice {
  let hasPage = false
  slice.content.forEach(child => {
    if (child.type.name === 'paginationPage') hasPage = true
  })
  if (!hasPage) {
    const stitched = stitchContinuationSeams(slice.content)
    return stitched === slice.content ? slice : new Slice(stitched, slice.openStart, slice.openEnd)
  }
  const children: ProseMirrorNode[] = []
  slice.content.forEach(child => {
    if (child.type.name === 'paginationPage') child.forEach(grand => children.push(grand))
    else children.push(child)
  })
  return new Slice(stitchContinuationSeams(Fragment.fromArray(children)), Math.min(slice.openStart, 1), Math.min(slice.openEnd, 1))
}

/** 跨页同段缝合：分页引擎拆段时只给后一半打 paginationContinuation（语义即
 *  “接前一段”），据此把右段内联内容并入左段，还原被分页拆开的同一逻辑段。
 *  非续段的相邻段落是真实段落边界，保持不动。多页链式拆分成段折叠成一段。 */
function stitchContinuationSeams(content: Fragment): Fragment {
  let changed = false
  const out: ProseMirrorNode[] = []
  content.forEach(child => {
    const prev = out[out.length - 1]
    if (prev && prev.type.name === 'paragraph' && child.type.name === 'paragraph' && child.attrs.paginationContinuation === true) {
      out[out.length - 1] = prev.copy(prev.content.append(child.content))
      changed = true
      return
    }
    out.push(child)
  })
  return changed ? Fragment.fromArray(out) : content
}

function handleImageNodeDrop(view: EditorView, event: DragEvent, slice: Slice): boolean {
  const e = editor.value
  if (!e || props.readonly || props.diffMode) return false
  const dragged = findDraggedImage(slice)
  if (!dragged) return false
  // 几何命中：松手在图片上或其左右侧空白处（同一行带内）都算拖到该图旁边
  const target = findDropTargetFigure(view, event.clientX, event.clientY)
  if (!target) return false
  const targetPos = (() => {
    try {
      return view.posAtDOM(target.el, 0)
    } catch {
      return -1
    }
  })()
  if (targetPos < 0) return false
  const targetNode = view.state.doc.nodeAt(targetPos)
  if (!targetNode || targetNode.type.name !== 'image') return false
  // 源节点定位：节点拖拽期间通常保持 NodeSelection；否则按节点相等查找首个
  let sourcePos = -1
  const sel = view.state.selection
  if (sel instanceof NodeSelection && sel.node.type.name === 'image' && sel.node.eq(dragged)) sourcePos = sel.from
  else
    view.state.doc.descendants((node, pos) => {
      if (sourcePos < 0 && node.type.name === 'image' && node.eq(dragged)) sourcePos = pos
    })
  if (sourcePos < 0) return false
  if (sourcePos === targetPos) {
    event.preventDefault()
    return true
  }
  const insertBefore = target.before
  const tr = view.state.tr
  tr.delete(sourcePos, sourcePos + dragged.nodeSize)
  const mappedTarget = tr.mapping.map(targetPos)
  const mappedNode = tr.doc.nodeAt(mappedTarget)
  // 源删除后目标失效（同节点链结构变化等罕见场景）：放弃自定义落位，
  // 未派发任何事务，交还默认行为
  if (!mappedNode || mappedNode.type.name !== 'image') return false
  const $t = tr.doc.resolve(mappedTarget)
  let rowDepth = -1
  for (let d = $t.depth; d > 0; d -= 1) {
    if ($t.node(d).type.name === 'govImageRow') {
      rowDepth = d
      break
    }
  }
  // 行宽自适应：两图并排放不下时等比缩到行内，避免换行退化成上下堆叠
  const [fitDragged, fitTarget] = fitRowImagePair(dragged, mappedNode, rowAvailableWidth(view, target.el))
  event.preventDefault()
  if (rowDepth > 0) {
    const at = insertBefore ? mappedTarget : mappedTarget + mappedNode.nodeSize
    tr.insert(at, fitDragged)
    if (fitTarget !== mappedNode) tr.setNodeMarkup(mappedTarget, null, fitTarget.attrs)
    tr.setSelection(NodeSelection.create(tr.doc, at))
  } else {
    const rowType = view.state.schema.nodes.govImageRow
    if (!rowType) return false
    const row = rowType.create({ alignment: mappedNode.attrs.alignment || 'center' }, insertBefore ? [fitDragged, fitTarget] : [fitTarget, fitDragged])
    tr.replaceWith(mappedTarget, mappedTarget + mappedNode.nodeSize, row)
    tr.setSelection(NodeSelection.create(tr.doc, mappedTarget + 1 + (insertBefore ? 0 : fitTarget.nodeSize)))
  }
  view.dispatch(tr)
  return true
}
async function insertImage() {
  if (!canEditDoc.value) return
  const url = await chooseAndUploadImage()
  if (url) await insertImageAt(url)
}
async function replaceImage() {
  const e = editor.value
  const image = selectedImage()
  if (!e || !image || !canEditDoc.value) return
  const imagePos = e.state.selection.from
  const imageSrc = String(image.attrs.src || '')
  const url = await chooseAndUploadImage()
  if (!url || !canEditDoc.value) return
  const current = e.state.doc.nodeAt(imagePos)
  if (!current || current.type.name !== 'image' || String(current.attrs.src || '') !== imageSrc) {
    ElMessage.warning('当前图片已变化，请重新选择后替换')
    return
  }
  const extraAttrs = await computeImageInsertAttrs(url)
  if (!canEditDoc.value) return
  e.view.dispatch(e.state.tr.setSelection(NodeSelection.create(e.state.doc, imagePos)))
  e.chain()
    .focus()
    .updateAttributes('image', { src: url, width: null, height: null, originalWidth: null, originalHeight: null, ...extraAttrs })
    .run()
}

function insertTable(rows = 3, cols = 3) {
  editor.value?.chain().focus().insertTable({ rows, cols, withHeaderRow: true }).run()
}
function deleteTable() {
  editor.value?.chain().focus().deleteTable().run()
}
// ===== 跨页表格整链操作：拆分出的多段按一张逻辑表对待（全选/全删/整表样式）=====
/** 沿「页尾表 → 页首续表」链接规则，找出包含 tablePos 的整条逻辑表分段。 */
function findTableChainSegments(state: EditorState, tablePos: number): Array<{ pos: number; node: ProseMirrorNode }> {
  type Seg = { pos: number; node: ProseMirrorNode; firstInPage: boolean; lastInPage: boolean }
  const segs: Seg[] = []
  state.doc.forEach((page, pagePos) => {
    if (page.type.name !== 'paginationPage') return
    page.forEach((child, offset) => {
      if (child.type.name !== 'table') return
      segs.push({
        pos: pagePos + 1 + offset,
        node: child,
        firstInPage: offset === 0,
        lastInPage: offset + child.nodeSize === page.content.size,
      })
    })
  })
  const idx = segs.findIndex(seg => seg.pos === tablePos)
  if (idx < 0) return []
  const linked = (a: Seg, b: Seg) => a.lastInPage && b.firstInPage && b.node.attrs.paginationContinuation === true
  let start = idx
  let end = idx
  while (start > 0 && linked(segs[start - 1], segs[start])) start -= 1
  while (end < segs.length - 1 && linked(segs[end], segs[end + 1])) end += 1
  return segs.slice(start, end + 1).map(seg => ({ pos: seg.pos, node: seg.node }))
}

/** 整条逻辑表的文档范围（选中整表/整表删除用）。 */
function findTableChainRange(state: EditorState, tablePos: number): { from: number; to: number } | null {
  const segs = findTableChainSegments(state, tablePos)
  if (!segs.length) return null
  return { from: segs[0].pos, to: segs[segs.length - 1].pos + segs[segs.length - 1].node.nodeSize }
}
/** 删除整张逻辑表：跨页分段一起删，单事务一步撤销；定位失败退回单段删除。 */
function deleteWholeTable() {
  const e = editor.value
  if (!e) return
  const info = currentTableInfo()
  const range = info ? findTableChainRange(e.state, info.pos) : null
  if (range) {
    e.chain().focus().deleteRange(range).run()
    return
  }
  deleteTable()
}
/** 选中整张逻辑表：选区覆盖所有分段（跨页高亮），随后 Delete/Backspace 即整删。
 *  端点取表格块内首个/末个文本位置——块级位置无法直接构造 TextSelection，
 *  此前整段传给 setTextSelection 会退化为页面级选区。 */
function selectWholeTable() {
  const e = editor.value
  if (!e) return
  const info = currentTableInfo()
  const range = info ? findTableChainRange(e.state, info.pos) : null
  if (!range) return
  e.chain()
    .focus()
    .command(({ tr }) => {
      const anchor = TextSelection.near(tr.doc.resolve(range.from), 1).anchor
      const head = TextSelection.near(tr.doc.resolve(range.to), -1).head
      tr.setSelection(TextSelection.create(tr.doc, Math.min(anchor, head), Math.max(anchor, head)))
      return true
    })
    .run()
}

// ===== 表格工具页签命令（底纹/框线/表头/样式预设，作用于选区或整链）=====
function setCellBorderColor(color: string | null) {
  updateSelectedBorderStyle('color', color)
}
function setCellBorderWidth(width: string | null) {
  updateSelectedBorderStyle('width', width)
}
/** 表头行/首列表头：语义对齐 Word/WPS「标题行(列)」，固定作用于逻辑表首行/首列
 *  （prosemirror-tables 原生命令只作用「当前段」的首行/首列，跨页表的续段不跟
 *  随，重复表头克隆出的表头行也会错位），跨页时沿续表链整链生效。 */
function toggleHeaderRowCmd() {
  const e = editor.value
  const info = currentTableInfo()
  if (!e || !info) return
  const segs = findTableChainSegments(e.state, info.pos)
  const head = segs.length ? segs[0] : { pos: info.pos, node: info.node }
  const firstRow = head.node.firstChild
  if (!firstRow || !firstRow.childCount) return
  const allHeader = Array.from({ length: firstRow.childCount }, (_, i) => firstRow.child(i).type.name === 'tableHeader').every(Boolean)
  const targetType = allHeader ? e.state.schema.nodes.tableCell : e.state.schema.nodes.tableHeader
  if (!targetType) return
  const tr = e.state.tr
  let cellOffset = 0
  firstRow.forEach(cell => {
    tr.setNodeMarkup(head.pos + 2 + cellOffset, targetType, cell.attrs)
    cellOffset += cell.nodeSize
  })
  if (tr.docChanged) {
    e.view.dispatch(tr)
    e.view.focus()
  }
}
function toggleHeaderColumnCmd() {
  const e = editor.value
  const info = currentTableInfo()
  if (!e || !info) return
  const segs = findTableChainSegments(e.state, info.pos)
  const targets = segs.length ? segs : [{ pos: info.pos, node: info.node }]
  const firstColCells: Array<{ pos: number; node: ProseMirrorNode }> = []
  let allHeader = true
  targets.forEach(seg => {
    let rowOffset = 0
    seg.node.forEach(row => {
      const firstCell = row.firstChild
      if (firstCell) {
        if (firstCell.type.name !== 'tableHeader') allHeader = false
        firstColCells.push({ pos: seg.pos + 1 + rowOffset + 1, node: firstCell })
      }
      rowOffset += row.nodeSize
    })
  })
  const targetType = allHeader ? e.state.schema.nodes.tableCell : e.state.schema.nodes.tableHeader
  if (!targetType || !firstColCells.length) return
  const tr = e.state.tr
  firstColCells.forEach(({ pos, node }) => tr.setNodeMarkup(pos, targetType, node.attrs))
  if (tr.docChanged) {
    e.view.dispatch(tr)
    e.view.focus()
  }
}
function setTableRepeatHeader(enabled: boolean) {
  const e = editor.value
  const info = currentTableInfo()
  if (!e || !info) return
  // 正常分页文档会找到整条续表链；未完成分页或嵌入式编辑场景至少要能
  // 修改当前表，不能因为暂时没有 paginationPage 就让这个开关失效。
  const segments = findTableChainSegments(e.state, info.pos)
  const targets = segments.length ? segments : [{ pos: info.pos, node: info.node }]
  const tr = e.state.tr
  targets.forEach(segment => {
    if (segment.node.attrs.repeatHeader !== enabled) {
      tr.setNodeMarkup(segment.pos, null, { ...segment.node.attrs, repeatHeader: enabled })
    }
  })
  // 开关对「已经跨页」的表也要立竿见影：引擎只在拆表瞬间克隆/剔除续段
  // 表头行，先跨页后开关不会触发重拆——这里直接增删续段的克隆表头行
  // （paginationHeaderClone 标记行，flatten/行号统计都会剔除它，落库仍是
  // 单表单表头）。从后往前处理，避免位置被自身编辑推移。
  const headFirstRow = targets[0].node.firstChild
  for (let i = targets.length - 1; i >= 1; i -= 1) {
    const segment = targets[i]
    const firstRow = segment.node.firstChild
    if (!firstRow || !firstRow.childCount) continue
    const isClone = firstRow.attrs.paginationHeaderClone === true
    if (enabled && !isClone && headFirstRow && headFirstRow.childCount) {
      const clone = headFirstRow.type.create({ ...headFirstRow.attrs, paginationHeaderClone: true }, headFirstRow.content, headFirstRow.marks)
      tr.insert(segment.pos + 1, clone)
    } else if (!enabled && isClone) {
      tr.delete(segment.pos + 1, segment.pos + 1 + firstRow.nodeSize)
    }
  }
  if (!tr.docChanged) return
  e.view.dispatch(tr)
  e.view.focus()
}
type TableBorderSides = { top: string | null; right: string | null; bottom: string | null; left: string | null }
/** 运行时 borderSides 与持久化 cellBorders（blockFontStyle.schema 属性，
 *  docx 导入/导出的内联边框载体）必须同值：cellBorders 的 parseHTML 会从
 *  DOM 内联样式回读，若只改 borderSides 不回写 cellBorders，旧字符串会
 *  持续渲染出已删除的框线（全框线/三线表切换失效的根因）。 */
function cellBordersFromSides(sides: TableBorderSides | null): string | null {
  if (!sides) return null
  const parts = [sides.top ? `border-top: ${sides.top}` : '', sides.right ? `border-right: ${sides.right}` : '', sides.bottom ? `border-bottom: ${sides.bottom}` : '', sides.left ? `border-left: ${sides.left}` : ''].filter(Boolean)
  return parts.length ? parts.join('; ') : null
}
function tableBorderLineSpec() {
  const attrs = activeTableCellAttrs()
  const sideValue = activeTableBorderSideSpec()
  const width = attrs?.borderWidth ? String(attrs.borderWidth) : typeof sideValue === 'string' ? sideValue.match(/[\d.]+(?:pt|px)/)?.[0] || '1pt' : '1pt'
  const color = attrs?.borderColor ? String(attrs.borderColor) : typeof sideValue === 'string' ? sideValue.match(/(#[0-9a-f]{3,8}|rgba?\([^)]*\))/i)?.[1] || '#39424e' : '#39424e'
  return `${width} solid ${color}`
}
function collectTableCells(info: { pos: number; node: ProseMirrorNode }) {
  const cells: Array<{ pos: number; node: ProseMirrorNode; row: number; col: number; rowspan: number; colspan: number }> = []
  let rowOffset = 0
  let rowIndex = 0
  info.node.forEach(row => {
    let cellOffset = 0
    let colIndex = 0
    row.forEach(cell => {
      const colspan = Math.max(1, Number(cell.attrs.colspan) || 1)
      const rowspan = Math.max(1, Number(cell.attrs.rowspan) || 1)
      cells.push({ pos: info.pos + 1 + rowOffset + 1 + cellOffset, node: cell, row: rowIndex, col: colIndex, rowspan, colspan })
      cellOffset += cell.nodeSize
      colIndex += colspan
    })
    rowOffset += row.nodeSize
    rowIndex += 1
  })
  return cells
}
/** 框线操作的目标格：CellSelection 的 from/to 是格内文本位置，
 *  直接拿去比 cell.pos 会全部漏掉（框线对单格从未生效的根因），
 *  必须换算成首/末单元格的节点位置再过滤。 */
function selectedCellsInRange(info: { pos: number; node: ProseMirrorNode }, selection: CellSelection) {
  const from = Math.min(selection.$anchorCell.pos, selection.$headCell.pos)
  const to = Math.max(selection.$anchorCell.pos, selection.$headCell.pos)
  return collectTableCells(info).filter(cell => cell.pos >= from && cell.pos <= to)
}
/** 调整选区框线时保留“外框/内框/三线表”等边线形状。 */
function updateSelectedBorderStyle(kind: 'color' | 'width', value: string | null) {
  const e = editor.value
  const info = currentTableInfo()
  const selection = getTableCellSelection()
  if (!e || !info || !selection) return
  const cells = selectedCellsInRange(info, selection)
  if (!cells.length) return
  const tr = e.state.tr
  const fallbackColor = value || '#39424e'
  const fallbackWidth = value || '1pt'
  cells.forEach(cell => {
    const sides = cell.node.attrs.borderSides as TableBorderSides | null
    if (!sides) {
      tr.setNodeMarkup(cell.pos, null, { ...cell.node.attrs, [kind === 'color' ? 'borderColor' : 'borderWidth']: value })
      return
    }
    const nextSides: TableBorderSides = { top: sides.top, right: sides.right, bottom: sides.bottom, left: sides.left }
    ;(['top', 'right', 'bottom', 'left'] as Array<keyof TableBorderSides>).forEach(side => {
      const current = sides[side]
      if (!current || current === '0') return
      nextSides[side] = kind === 'color' ? current.replace(/(#[0-9a-f]{3,8}|rgba?\([^)]*\))\s*$/i, fallbackColor) : current.replace(/^[\d.]+(?:pt|px)/, fallbackWidth)
    })
    tr.setNodeMarkup(cell.pos, null, { ...cell.node.attrs, borderSides: nextSides, cellBorders: cellBordersFromSides(nextSides), borderColor: null, borderWidth: null })
  })
  if (tr.docChanged) {
    e.view.dispatch(tr)
    e.view.focus()
    forceTableDomSync(e)
  }
}
/** 单元格 attr 变更后强制视图与状态对齐：PM 对纯 attr 的 setNodeMarkup
 *  偶发只更新 desc 不重渲染内联样式（框线/底纹“点了没反应/残留旧线”的
 *  表象）。这些命令都是低频点击操作，整树重建的代价可以接受。 */
function forceTableDomSync(e: NonNullable<typeof editor.value>) {
  requestAnimationFrame(() => {
    if (editor.value === e) e.view.updateState(e.view.state)
  })
}
/** 按选区的几何边界绘制框线，避免“外框”误把内部网格也画出来。 */
function applyCellBorderPreset(preset: TableBorderPreset) {
  const e = editor.value
  const info = currentTableInfo()
  const selection = getTableCellSelection()
  if (!e || !info || !selection) return
  const cells = selectedCellsInRange(info, selection)
  if (!cells.length) return
  const minRow = Math.min(...cells.map(cell => cell.row))
  const maxRow = Math.max(...cells.map(cell => cell.row + cell.rowspan - 1))
  const minCol = Math.min(...cells.map(cell => cell.col))
  const maxCol = Math.max(...cells.map(cell => cell.col + cell.colspan - 1))
  const line = tableBorderLineSpec()
  const none = '0'
  const side = (cell: (typeof cells)[number], name: keyof TableBorderSides) => {
    if (preset === 'all') return line
    if (preset === 'none') return none
    if (preset === 'top') return name === 'top' ? line : none
    if (preset === 'bottom') return name === 'bottom' ? line : none
    if (preset === 'left') return name === 'left' ? line : none
    if (preset === 'right') return name === 'right' ? line : none
    if (preset === 'outer') {
      if (name === 'top') return cell.row === minRow ? line : none
      if (name === 'bottom') return cell.row + cell.rowspan - 1 === maxRow ? line : none
      if (name === 'left') return cell.col === minCol ? line : none
      return cell.col + cell.colspan - 1 === maxCol ? line : none
    }
    // 内框：相邻单元格各取一侧，collapse 后只呈现一条线。
    if (name === 'top') return cell.row > minRow ? line : none
    if (name === 'bottom') return cell.row + cell.rowspan - 1 < maxRow ? line : none
    if (name === 'left') return cell.col > minCol ? line : none
    return cell.col + cell.colspan - 1 < maxCol ? line : none
  }
  const tr = e.state.tr
  cells.forEach(cell => {
    const borderSides: TableBorderSides = {
      top: side(cell, 'top'),
      right: side(cell, 'right'),
      bottom: side(cell, 'bottom'),
      left: side(cell, 'left'),
    }
    tr.setNodeMarkup(cell.pos, null, { ...cell.node.attrs, borderSides, cellBorders: cellBordersFromSides(borderSides), borderColor: null, borderWidth: null })
  })
  if (tr.docChanged) {
    e.view.dispatch(tr)
    e.view.focus()
    forceTableDomSync(e)
  }
}
/** 表格样式预设（作用于整条逻辑链，跨页分段一致）：
 *  default 恢复全局网格；none 全无线；threeline 三线表（顶线/表头下线/底线，
 *  GB 公文常用，续段克隆表头在每页重复时同样带线）。 */
function applyTableStylePreset(kind: 'default' | 'none' | 'threeline') {
  const e = editor.value
  const info = currentTableInfo()
  if (!e || !info) return
  const segs = findTableChainSegments(e.state, info.pos)
  const targets = segs.length ? segs : [{ pos: info.pos, node: info.node }]
  const THICK = '2.25pt solid #333f4e'
  const THIN = '0.75pt solid #333f4e'
  const NONE = '0'
  const tr = e.state.tr
  targets.forEach((seg, segIndex) => {
    const isLastSeg = segIndex === targets.length - 1
    // Node.forEach 第二参是「偏移量」不是「行号」（此前误用作行号导致
    // 三线表末行底线永不生效），行号用独立计数器维护，偏移量照旧累计。
    let rowIdx = 0
    let rowOffset = 0
    seg.node.forEach(row => {
      const isFirstRow = rowIdx === 0
      const isLogicalLastRow = isLastSeg && rowIdx === seg.node.childCount - 1
      let sides: TableBorderSides | null = null
      if (kind === 'none') sides = { top: NONE, right: NONE, bottom: NONE, left: NONE }
      if (kind === 'threeline') {
        sides = { top: NONE, right: NONE, bottom: NONE, left: NONE }
        if (isFirstRow) sides = { top: THICK, right: NONE, bottom: THIN, left: NONE }
        if (isLogicalLastRow) sides = { top: isFirstRow ? THICK : NONE, right: NONE, bottom: THICK, left: NONE }
      }
      let cellOffset = 0
      row.forEach(cell => {
        const pos = seg.pos + 1 + rowOffset + 1 + cellOffset
        tr.setNodeMarkup(pos, null, { ...cell.attrs, borderSides: sides, cellBorders: cellBordersFromSides(sides), borderColor: null, borderWidth: null })
        cellOffset += cell.nodeSize
      })
      rowOffset += row.nodeSize
      rowIdx += 1
    })
  })
  if (tr.docChanged) {
    e.view.dispatch(tr)
    e.view.focus()
    forceTableDomSync(e)
  }
}
/** 底纹色板：低饱和公文友好色 + 中性灰阶 */

function isImageAlignment(value: unknown): value is ImageAlignment {
  return value === 'left' || value === 'center' || value === 'right'
}
function isImageWrapMode(value: unknown): value is ImageWrapMode {
  return value === 'none' || value === 'left' || value === 'right'
}
function isImagePictureStyle(value: unknown): value is ImagePictureStyle {
  return value === 'none' || value === 'line' || value === 'shadow'
}
function isImageBorderStyle(value: unknown): value is ImageBorderStyle {
  return value === 'none' || value === 'solid' || value === 'dashed' || value === 'dotted' || value === 'double'
}
function normalizeImageBorderWidth(value: unknown): ImageBorderWidth {
  // 该函数会在 useEditor 创建 schema/解析初始 HTML 时执行；不要依赖后置的
  // 工具栏数组，避免 setup 尚未执行到数组声明时触发 TDZ。
  return value === '0.5px' || value === '1px' || value === '2px' || value === '3px' ? (value as ImageBorderWidth) : '1px'
}
function normalizeImageBorderColor(value: unknown): string {
  const color = String(value || '').trim()
  return /^#[0-9a-f]{3}(?:[0-9a-f]{3})?$/i.test(color) ? color : '#333f4e'
}
function normalizeImageRotation(value: number): ImageRotation {
  const normalized = ((Math.round(value) % 360) + 360) % 360
  return normalized === 90 || normalized === 180 || normalized === 270 ? normalized : 0
}

function setImageAlign(alignment: 'left' | 'center' | 'right') {
  const e = editor.value
  const image = selectedImage()
  if (!e || !image || !canEditDoc.value) return
  // 行内图片的对齐作用于整行：一行共用同一横向版式（text-align）
  const $sel = e.state.doc.resolve(e.state.selection.from)
  for (let d = $sel.depth; d > 0; d -= 1) {
    if ($sel.node(d).type.name === 'govImageRow') {
      const rowNode = $sel.node(d)
      e.view.dispatch(e.state.tr.setNodeMarkup($sel.before(d), null, { ...rowNode.attrs, alignment }))
      e.view.focus()
      return
    }
  }
  e.chain().focus().updateAttributes('image', { alignment }).run()
}
/** 属性面板对齐按钮：即时应用并点亮当前项 */
function setImageAlignFromPanel(alignment: 'left' | 'center' | 'right') {
  imagePanelDrafts.align = alignment
  setImageAlign(alignment)
}
function applyImageAlt() {
  const e = editor.value
  if (!e || !selectedImage() || !canEditDoc.value) return
  e.chain()
    .focus()
    .updateAttributes('image', { alt: imagePanelDrafts.alt.trim() || null })
    .run()
}
function openImageCaptionProperties() {
  openImageProperties()
  imagePanelDrafts.captionEnabled = true
}
/** 题注开关：关闭即删除题注；打开展示右侧飞出设置层（文字应用后题注才真正渲染） */
function applyCaptionEnabled(enabled: boolean | string | number) {
  const e = editor.value
  if (!e || !selectedImage()) return
  if (!enabled) {
    e.chain().focus().updateAttributes('image', { caption: '' }).run()
    renumberImageCaptions()
  }
}
function applyImageCaption() {
  const e = editor.value
  if (!e || !selectedImage()) return
  e.chain()
    .focus()
    .updateAttributes('image', {
      caption: imagePanelDrafts.captionDraft.trim(),
      captionLabel: imagePanelDrafts.captionLabel,
      captionPosition: imagePanelDrafts.captionPosition,
      captionAutoNumber: imagePanelDrafts.captionAutoNumber,
      captionFontFamily: imagePanelDrafts.captionFont || null,
      captionFontSize: imagePanelDrafts.captionSize || null,
      captionBold: imagePanelDrafts.captionBold,
      captionItalic: imagePanelDrafts.captionItalic,
    })
    .run()
  renumberImageCaptions()
}
/** 题注格式控件（字体/字号/加粗/斜体）即时应用 */
function applyImageCaptionStyle() {
  const e = editor.value
  if (!e || !selectedImage()) return
  e.chain()
    .focus()
    .updateAttributes('image', {
      captionFontFamily: imagePanelDrafts.captionFont || null,
      captionFontSize: imagePanelDrafts.captionSize || null,
      captionBold: imagePanelDrafts.captionBold,
      captionItalic: imagePanelDrafts.captionItalic,
    })
    .run()
  renumberImageCaptions()
}
function toggleCaptionBold() {
  imagePanelDrafts.captionBold = !imagePanelDrafts.captionBold
  applyImageCaptionStyle()
}
function toggleCaptionItalic() {
  imagePanelDrafts.captionItalic = !imagePanelDrafts.captionItalic
  applyImageCaptionStyle()
}
function closeImageProperties() {
  imagePropertiesOpen.value = false
  propsAnchorRect.value = null
  propsSyncedPos = -1
}
function openImageProperties() {
  imagePropertiesOpen.value = true
}
const propsAnchorRect = ref<DOMRect | null>(null)
/** 题注设置飞出层：贴在属性面板右侧（fixed，Teleport 兄弟节点，避开面板 overflow 裁剪） */
function renumberImageCaptions() {
  const e = editor.value
  if (!e) return
  const tr = e.state.tr
  const counts: Record<string, number> = {}
  let changed = false
  e.state.doc.descendants((node, pos) => {
    if (node.type.name !== 'image' || node.attrs.captionAutoNumber === false || !String(node.attrs.caption || '').trim()) return
    const label = String(node.attrs.captionLabel || '图')
    counts[label] = (counts[label] || 0) + 1
    const number = String(counts[label])
    if (node.attrs.captionNumber !== number) {
      tr.setNodeMarkup(pos, node.type, { ...node.attrs, captionNumber: number }, node.marks)
      changed = true
    }
  })
  if (changed) e.view.dispatch(tr)
}
function deleteImage() {
  if (!canEditDoc.value) return
  editor.value?.chain().focus().deleteSelection().run()
}

function selectedImage() {
  const e = editor.value
  return e && e.state.selection instanceof NodeSelection && e.state.selection.node.type.name === 'image' ? e.state.selection.node : null
}
function selectedImageRow() {
  const e = editor.value
  if (!e || !selectedImage()) return null
  const $selection = e.state.selection.$from
  for (let depth = $selection.depth; depth > 0; depth -= 1) {
    if ($selection.node(depth).type.name === 'govImageRow') return { node: $selection.node(depth), pos: $selection.before(depth) }
  }
  return null
}
const hasSelectedImage = computed(() => {
  void tick.value
  return !!selectedImage()
})
// 光标所在行是否含图片：图片在编辑器里是独立块（govImage/image 行），光标
// 常停在块边界（parent 不是文本块）——先看紧邻的前/后块是否图片，再看所在
// 文本块（段落/标题）是否含 image 后代。图片页签上下文自动点亮/回落的依据。
const caretLineHasImage = computed(() => {
  void tick.value
  const state = editor.value?.state
  if (!state) return false
  const { $from, $to } = state.selection
  const lineHasImage = (pos: typeof $from): boolean => {
    const adjacent = [pos.nodeBefore, pos.nodeAfter]
    for (const node of adjacent) {
      if (node && (node.type.name === 'image' || node.type.name === 'govImageRow')) return true
    }
    for (let depth = pos.depth; depth >= 1; depth -= 1) {
      const node = pos.node(depth)
      if (node.type.name === 'govImageRow') return true
      if (node.isTextblock) {
        let found = false
        node.descendants(child => {
          if (child.type.name === 'image') {
            found = true
            return false
          }
          return !found
        })
        return found
      }
    }
    return false
  }
  return lineHasImage($from) || lineHasImage($to)
})
// 图片上下文：图片被选中，或光标停在含图行
const imageContextActive = computed(() => hasSelectedImage.value || caretLineHasImage.value)
const activeImageAlignment = computed<ImageAlignment>(() => {
  void tick.value
  const image = selectedImage()
  const row = selectedImageRow()
  const value = row?.node.attrs.alignment ?? image?.attrs.alignment
  return isImageAlignment(value) ? value : 'center'
})
const activeImageWrap = computed<ImageWrapMode>(() => {
  void tick.value
  const image = selectedImage()
  const row = selectedImageRow()
  const value = row?.node.attrs.wrapMode ?? image?.attrs.wrapMode
  return isImageWrapMode(value) ? value : 'none'
})
const activeImageRotation = computed<ImageRotation>(() => {
  void tick.value
  const image = selectedImage()
  return image ? normalizeImageRotation(Number(image.attrs.rotation) || 0) : 0
})
const activeImagePictureStyle = computed<ImagePictureStyle>(() => {
  void tick.value
  const value = selectedImage()?.attrs.pictureStyle
  // “细线边框”是旧版本的图片样式值，现已迁移到独立边框属性；效果菜单只保留阴影。
  return value === 'shadow' ? 'shadow' : 'none'
})
const activeImageBorderStyle = computed<ImageBorderStyle>(() => {
  void tick.value
  const image = selectedImage()
  const value = image?.attrs.pictureBorderStyle
  if (isImageBorderStyle(value) && value !== 'none') return value
  // 兼容旧文档中只保存 data-picture-style="line" 的图片。
  return image?.attrs.pictureStyle === 'line' ? 'solid' : 'none'
})
const activeImageBorderWidth = computed<ImageBorderWidth>(() => {
  void tick.value
  return normalizeImageBorderWidth(selectedImage()?.attrs.pictureBorderWidth)
})
const activeImageBorderColor = computed(() => {
  void tick.value
  return normalizeImageBorderColor(selectedImage()?.attrs.pictureBorderColor)
})
const activeImageFlip = computed<ImageFlip>(() => {
  void tick.value
  const image = selectedImage()
  const horizontal = image?.attrs.flipHorizontal === true
  const vertical = image?.attrs.flipVertical === true
  if (horizontal && vertical) return 'both'
  if (horizontal) return 'horizontal'
  if (vertical) return 'vertical'
  return 'none'
})
const imageAlignLabel = computed(() => ({ left: '左对齐', center: '居中', right: '右对齐' })[activeImageAlignment.value])
const imageWrapLabel = computed(() => ({ none: '嵌入型', left: '左侧环绕', right: '右侧环绕' })[activeImageWrap.value])
const imageRotationLabel = computed(() => (activeImageRotation.value ? `${activeImageRotation.value}°` : '旋转'))
const imagePictureStyleLabel = computed(() => ({ none: '效果', line: '效果', shadow: '阴影' })[activeImagePictureStyle.value])
const imageBorderSummary = computed(() => {
  if (activeImageBorderStyle.value === 'none') return '当前：无边框'
  const label = IMAGE_BORDER_STYLES.find(item => item.value === activeImageBorderStyle.value)?.label || '实线'
  return `当前：${label} · ${activeImageBorderWidth.value} · ${activeImageBorderColor.value}`
})
function imageBorderLineStyle(style: ImageBorderStyle): CSSProperties {
  return style === 'none' ? {} : { borderTop: `${activeImageBorderWidth.value} ${style} ${activeImageBorderColor.value}` }
}
function setImageWrap(wrapMode: ImageWrapMode) {
  const e = editor.value
  const image = selectedImage()
  if (!e || !image || !canEditDoc.value) return
  const row = selectedImageRow()
  if (row) {
    const tr = e.state.tr.setNodeMarkup(row.pos, row.node.type, { ...row.node.attrs, wrapMode })
    tr.setSelection(NodeSelection.create(tr.doc, e.state.selection.from))
    e.view.dispatch(tr)
    e.view.focus()
    return
  }
  e.chain().focus().updateAttributes('image', { wrapMode }).run()
}
function setImageRotation(rotation: ImageRotation) {
  if (!selectedImage() || !canEditDoc.value) return
  editor.value?.chain().focus().updateAttributes('image', { rotation }).run()
}
function rotateImage(degrees: number) {
  if (!selectedImage()) return
  setImageRotation(normalizeImageRotation(activeImageRotation.value + degrees))
}
function imagePictureStyleForUpdate() {
  return activeImagePictureStyle.value === 'shadow' ? 'shadow' : 'none'
}
function setImageBorderStyle(borderStyle: ImageBorderStyle) {
  if (!selectedImage() || !canEditDoc.value) return
  editor.value?.chain().focus().updateAttributes('image', { pictureBorderStyle: borderStyle, pictureStyle: imagePictureStyleForUpdate() }).run()
}
function setImageBorderWidth(width: ImageBorderWidth) {
  if (!selectedImage() || !canEditDoc.value) return
  editor.value
    ?.chain()
    .focus()
    .updateAttributes('image', {
      pictureBorderStyle: activeImageBorderStyle.value === 'none' ? 'solid' : activeImageBorderStyle.value,
      pictureBorderWidth: width,
      pictureStyle: imagePictureStyleForUpdate(),
    })
    .run()
}
function setImageBorderColor(color: string) {
  if (!selectedImage() || !canEditDoc.value) return
  editor.value
    ?.chain()
    .focus()
    .updateAttributes('image', {
      pictureBorderStyle: activeImageBorderStyle.value === 'none' ? 'solid' : activeImageBorderStyle.value,
      pictureBorderColor: normalizeImageBorderColor(color),
      pictureStyle: imagePictureStyleForUpdate(),
    })
    .run()
}
function applyImageBorderPreset(borderStyle: Exclude<ImageBorderStyle, 'none'>, width: ImageBorderWidth) {
  if (!selectedImage() || !canEditDoc.value) return
  editor.value
    ?.chain()
    .focus()
    .updateAttributes('image', {
      pictureBorderStyle: borderStyle,
      pictureBorderWidth: width,
      pictureStyle: imagePictureStyleForUpdate(),
    })
    .run()
}
function resetImageBorder() {
  if (!selectedImage() || !canEditDoc.value) return
  editor.value
    ?.chain()
    .focus()
    .updateAttributes('image', {
      pictureBorderStyle: 'none',
      pictureBorderWidth: IMAGE_BORDER_DEFAULT_WIDTH,
      pictureBorderColor: IMAGE_BORDER_DEFAULT_COLOR,
      pictureStyle: imagePictureStyleForUpdate(),
    })
    .run()
}
function openImageBorderSettings() {
  onRibbonTabClick('image')
  imageBorderOpen.value = true
}
function setImagePictureStyle(pictureStyle: ImagePictureStyle) {
  if (!selectedImage() || !canEditDoc.value) return
  if (pictureStyle === 'line') {
    setImageBorderStyle('solid')
    return
  }
  editor.value?.chain().focus().updateAttributes('image', { pictureStyle }).run()
}
function setImageFlip(flipHorizontal: boolean, flipVertical: boolean) {
  if (!selectedImage() || !canEditDoc.value) return
  editor.value?.chain().focus().updateAttributes('image', { flipHorizontal, flipVertical }).run()
}
function onImageAlignCommand(command: string) {
  if (isImageAlignment(command)) setImageAlign(command)
}
function onImageWrapCommand(command: string) {
  if (isImageWrapMode(command)) setImageWrap(command)
}
function onImageRotateCommand(command: string) {
  if (command === 'left') rotateImage(-90)
  else if (command === 'right') rotateImage(90)
  else if (command === '180') rotateImage(180)
  else if (command === 'reset') setImageRotation(0)
}
function onImageStyleCommand(command: string) {
  if (isImagePictureStyle(command)) setImagePictureStyle(command)
}
function onImageFlipCommand(command: string) {
  const current = activeImageFlip.value
  if (command === 'horizontal') {
    setImageFlip(current === 'horizontal' || current === 'both' ? false : true, current === 'vertical' || current === 'both')
  } else if (command === 'vertical') {
    setImageFlip(current === 'horizontal' || current === 'both', current === 'vertical' || current === 'both' ? false : true)
  } else if (command === 'reset') {
    setImageFlip(false, false)
  }
}
function updateImageSize(width: number, height: number) {
  const e = editor.value
  const image = selectedImage()
  if (!e || !image || !canEditDoc.value || !Number.isFinite(width) || !Number.isFinite(height)) return
  // 上限预留 figure 的 8px padding（border-box + max-width:100% 钳制下内容区
  // 会少 8px），否则贴满页宽的图每轮调整递缩
  const maxWidth = Math.max(24, Math.floor(getPageContentWidth()) - 8)
  const nextWidth = Math.max(24, Math.min(Math.round(width), maxWidth))
  const nextHeight = Math.max(24, Math.round(height))
  e.chain()
    .focus()
    .updateAttributes('image', { width: nextWidth, height: nextHeight, originalWidth: Number(image.attrs.originalWidth) || nextWidth, originalHeight: Number(image.attrs.originalHeight) || nextHeight })
    .run()
}
function getImageOriginalSize(image: ProseMirrorNode) {
  let width = Number(image.attrs.originalWidth) || 0
  let height = Number(image.attrs.originalHeight) || 0
  if ((!width || !height) && editor.value) {
    const figure = editor.value.view.nodeDOM(editor.value.state.selection.from) as HTMLElement | null
    const img = figure?.querySelector('img') as HTMLImageElement | null
    width = width || Number(img?.naturalWidth) || 0
    height = height || Number(img?.naturalHeight) || 0
  }
  width = width || Number(image.attrs.width) || 0
  height = height || Number(image.attrs.height) || 0
  return width > 0 && height > 0 ? { width, height } : null
}
function restoreImageOriginalSize() {
  const image = selectedImage()
  const size = image ? getImageOriginalSize(image) : null
  if (!image || !size || !canEditDoc.value) return
  const width = Math.max(24, Math.min(Math.round(size.width), Math.max(24, Math.floor(getPageContentWidth()) - 8)))
  updateImageSize(width, Math.round((width * size.height) / size.width))
}
function resetImageLayout() {
  const e = editor.value
  const image = selectedImage()
  if (!e || !image || !canEditDoc.value) return
  const size = getImageOriginalSize(image)
  const maxWidth = Math.max(24, Math.floor(getPageContentWidth()) - 8)
  let width = Number(image.attrs.width) || 0
  let height = Number(image.attrs.height) || 0
  if (size) {
    width = Math.max(24, Math.min(Math.round(size.width), maxWidth))
    height = Math.max(24, Math.round((width * size.height) / size.width))
  }
  const tr = e.state.tr
  const imagePos = e.state.selection.from
  tr.setNodeMarkup(
    imagePos,
    image.type,
    {
      ...image.attrs,
      ...(width > 0 && height > 0 ? { width, height, originalWidth: size?.width || width, originalHeight: size?.height || height } : {}),
      alignment: 'center',
      wrapMode: 'none',
      rotation: 0,
      pictureStyle: 'none',
      pictureBorderStyle: 'none',
      pictureBorderWidth: IMAGE_BORDER_DEFAULT_WIDTH,
      pictureBorderColor: IMAGE_BORDER_DEFAULT_COLOR,
      flipHorizontal: false,
      flipVertical: false,
      lockAspect: true,
    },
    image.marks,
  )
  const row = selectedImageRow()
  if (row) tr.setNodeMarkup(row.pos, row.node.type, { ...row.node.attrs, alignment: 'center', wrapMode: 'none' })
  tr.setSelection(NodeSelection.create(tr.doc, imagePos))
  e.view.dispatch(tr)
  e.view.focus()
}
/** 宽度输入即时应用：锁定纵横比时按原始比例推高度。 */
function applyImageWidth() {
  const image = selectedImage()
  const width = Number(imagePanelDrafts.width)
  if (!image || !Number.isFinite(width) || width <= 0) return
  const ow = Number(image.attrs.originalWidth) || 0
  const oh = Number(image.attrs.originalHeight) || 0
  if (imagePanelDrafts.lockAspect && ow > 0 && oh > 0) updateImageSize(width, Math.round((width * oh) / ow))
  else updateImageSize(width, Number(imagePanelDrafts.height))
}
/** 高度输入即时应用：锁定纵横比时按原始比例推宽度。 */
function applyImageHeight() {
  const image = selectedImage()
  const height = Number(imagePanelDrafts.height)
  if (!image || !Number.isFinite(height) || height <= 0) return
  const ow = Number(image.attrs.originalWidth) || 0
  const oh = Number(image.attrs.originalHeight) || 0
  if (imagePanelDrafts.lockAspect && ow > 0 && oh > 0) updateImageSize(Math.round((height * ow) / oh), height)
  else updateImageSize(Number(imagePanelDrafts.width), height)
}
function applyImageLockAspect() {
  editor.value?.chain().focus().updateAttributes('image', { lockAspect: imagePanelDrafts.lockAspect }).run()
  // 手柄即时增减：锁定→仅四角等比，解锁→出现四边中点可单轴拉伸
  if (imageResizeHandle.value) imageResizeHandle.value = { ...imageResizeHandle.value, locked: imagePanelDrafts.lockAspect }
}

// ── 图片拖拽缩放：锁定时四角等比；解锁后角点双向自由、边点单轴拉伸。松手单事务提交 ──
function startImageResize(event: MouseEvent, kind: ResizeKind) {
  const handle = imageResizeHandle.value
  const e = editor.value
  if (!handle || !e || props.readonly || props.diffMode) return
  const figure = e.view.nodeDOM(handle.pos) as HTMLElement | null
  const img = figure?.querySelector('img') as HTMLImageElement | null
  const node = e.state.doc.nodeAt(handle.pos)
  if (!figure || !img || !node || node.type.name !== 'image') return
  const startWidth = img.clientWidth || Number(node.attrs.width) || 0
  const startHeight = img.clientHeight || Number(node.attrs.height) || 0
  if (startWidth <= 0 || startHeight <= 0) return
  // 预览期解除 img 的 max-width:100%（相对 figure 内容区）钳制：figure 已收缩到
  // 旧图宽且预览期不更新，不解除则放大拖拽被旧宽度顶死（只能缩不能放）。
  // 行内图的 CSS 钳制带 !important，行内样式必须同样带 important 才压得过；
  // 不能在 PM 拥有的 img 上加 data-* 标记让 CSS 让位——PM 属性对账会剥掉外来
  // 属性并重建元素，拖拽会话持有的 img 引用会中途失效
  img.style.setProperty('max-width', 'none', 'important')
  // 提交定位信息存进会话：拖拽期间分页引擎可能重排文档，选区映射会退化、
  // imageResizeHandle 被置空——松手时靠 pos/src 重新定位，不依赖句柄存活
  imageResizeSession = { img, kind, startX: event.clientX, startY: event.clientY, startWidth, startHeight, maxWidth: Math.max(24, Math.floor(getPageContentWidth()) - 8), pos: handle.pos, src: String(node.attrs.src || '') }
  imageResizeLive = null
  window.addEventListener('mousemove', onImageResizeMove)
  window.addEventListener('mouseup', endImageResize)
  document.body.style.cursor = resizeCursor(kind)
  // 预览期冻结分页并放行页面裁剪（CSS :deep(.layout-drag-frozen)）：拖拽中重排会
  // 跨页搬移图片、中断拖拽；松手提交事务后再恢复，一次回流归位
  e.view.dom.classList.add('layout-drag-frozen')
}
function resizeCursor(kind: ResizeKind) {
  if (kind === 't' || kind === 'b') return 'ns-resize'
  if (kind === 'l' || kind === 'r') return 'ew-resize'
  return kind === 'tl' || kind === 'br' ? 'nwse-resize' : 'nesw-resize'
}
function syncResizeHandles(img: HTMLImageElement) {
  const handle = imageResizeHandle.value
  if (!handle) return
  imageResizeHandle.value = { ...handle, ...cornersFromRect(img.getBoundingClientRect()) }
}
function onImageResizeMove(event: MouseEvent) {
  const s = imageResizeSession
  if (!s) return
  const ratio = s.startHeight / s.startWidth
  // 根级 zoom 下鼠标位移是视觉像素，宽度是布局像素：换算后再参与尺寸计算
  const dx = (event.clientX - s.startX) / uiZoom.value
  const dy = (event.clientY - s.startY) / uiZoom.value
  const widthSign = s.kind === 'br' || s.kind === 'tr' || s.kind === 'r' ? 1 : s.kind === 'bl' || s.kind === 'tl' || s.kind === 'l' ? -1 : 0
  const heightSign = s.kind === 'bl' || s.kind === 'br' || s.kind === 'b' ? 1 : s.kind === 'tl' || s.kind === 'tr' || s.kind === 't' ? -1 : 0
  const locked = imageResizeHandle.value?.locked !== false
  let width: number
  let height: number
  if (locked) {
    // 锁定纵横比：角点统一按水平位移驱动宽度，高度按起始比例推
    width = Math.max(24, Math.min(s.maxWidth, Math.round(s.startWidth + widthSign * dx)))
    height = Math.max(24, Math.round(width * ratio))
  } else if (heightSign !== 0 && widthSign !== 0) {
    // 解锁态角点：宽高各自独立跟随鼠标
    width = Math.max(24, Math.min(s.maxWidth, Math.round(s.startWidth + widthSign * dx)))
    height = Math.max(24, Math.round(s.startHeight + heightSign * dy))
  } else if (widthSign !== 0) {
    // 左/右边中点：仅拉宽
    width = Math.max(24, Math.min(s.maxWidth, Math.round(s.startWidth + widthSign * dx)))
    height = s.startHeight
  } else {
    // 上/下边中点：仅拉高
    width = s.startWidth
    height = Math.max(24, Math.round(s.startHeight + heightSign * dy))
  }
  // 实时预览：直接改 img 内联样式，松手才落节点属性（important 压过行内图的
  // max-width:100% !important 钳制，见 startImageResize 注释）
  s.img.style.setProperty('width', `${width}px`, 'important')
  s.img.style.setProperty('height', `${height}px`, 'important')
  // 锁定纵横比兜底：img 有 max-width:100% 的 CSS 约束（表格单元格内等场景实际可用宽
  // 小于按页宽算的上限），浏览器把显示宽压回去时，按实际显示宽回推高度，比例恒定。
  // clientWidth 是布局像素（不受根级 zoom 影响），与 width 同口径比较
  const shown = s.img.clientWidth
  if (shown < width - 0.5) {
    width = shown
    if (locked) height = Math.max(24, Math.round(width * ratio))
    s.img.style.setProperty('height', `${height}px`, 'important')
  }
  imageResizeLive = { width, height }
  syncResizeHandles(s.img)
}
function endImageResize() {
  window.removeEventListener('mousemove', onImageResizeMove)
  window.removeEventListener('mouseup', endImageResize)
  document.body.style.cursor = ''
  // 先摘冻结类再提交：提交事务触发的重排要能正常跑（本行对所有退出路径生效）
  editor.value?.view.dom.classList.remove('layout-drag-frozen')
  const s = imageResizeSession
  const live = imageResizeLive
  imageResizeSession = null
  imageResizeLive = null
  const e = editor.value
  const handle = imageResizeHandle.value
  // 无论走提交还是早退，都清掉预览内联样式（含预览期解除的 max-width 钳制），
  // 避免脏样式残留导致显示尺寸与节点属性脱节
  if (s) {
    s.img.style.removeProperty('width')
    s.img.style.removeProperty('height')
    s.img.style.removeProperty('max-width')
  }
  if (!s || !e || !live) {
    updateObjectBars()
    return
  }
  // 定位提交目标：句柄可能因拖拽期间的分页重排被置空/漂移，优先用句柄，
  // 失效时会话里记录的 pos 与 src 兜底（src 唯一定位被重排移动的图片）
  let pos = handle ? handle.pos : s.pos
  let node: ProseMirrorNode | null = pos >= 0 ? e.state.doc.nodeAt(pos) : null
  if (!node || node.type.name !== 'image') {
    node = null
    pos = -1
    e.state.doc.descendants((candidate, candidatePos) => {
      if (node || candidate.type.name !== 'image' || candidate.attrs.src !== s.src) return !node
      node = candidate
      pos = candidatePos
      return false
    })
  }
  if (!node || pos < 0) {
    updateObjectBars()
    return
  }
  if (node.attrs.width === live.width && node.attrs.height === live.height) {
    updateObjectBars()
    return
  }
  // 单事务提交：拖拽一次 = 一步撤销；只改拖拽的这张图，同行其它图不受影响，
  // 放不下的图由行的 flex-wrap 自然换行（缩小后自动回到同一行）
  e.view.dispatch(e.state.tr.setNodeMarkup(pos, null, { ...node.attrs, width: live.width, height: live.height }, node.marks))
  // 提交后 PM 重建 img 元素，立即按新位置刷新悬浮条与四角手柄
  updateObjectBars()
}
function fitImageToPage() {
  const e = editor.value
  const image = selectedImage()
  if (!e || !image || !canEditDoc.value) return
  const figure = e.view.nodeDOM(e.state.selection.from) as HTMLElement | null
  const img = figure?.querySelector('img') as HTMLImageElement | null
  if (!figure || !img) return
  const originalWidth = Number(image.attrs.originalWidth) || Number(image.attrs.width) || 0
  const originalHeight = Number(image.attrs.originalHeight) || Number(image.attrs.height) || 0
  if (originalWidth <= 0 || originalHeight <= 0) return
  // 实测可用宽：临时把 figure 和 img 都撑到 100%，让浏览器沿 max-width 约束链
  // 算出当前容器（页面内容区 / 表格单元格）的真实可用宽度——figure 现已收缩到
  // 图片宽，只重置 img 量到的是旧图宽而非容器宽
  const prevFigWidth = figure.style.width
  const prevWidth = img.style.width
  const prevHeight = img.style.height
  const prevTransform = img.style.transform
  figure.style.width = '100%'
  // 旋转只改变视觉外接矩形，不应影响“适应页宽”的内容区测量。
  img.style.transform = 'none'
  img.style.width = '100%'
  img.style.height = 'auto'
  const available = Math.max(24, Math.floor(img.getBoundingClientRect().width))
  figure.style.width = prevFigWidth
  img.style.width = prevWidth
  img.style.height = prevHeight
  img.style.transform = prevTransform
  updateImageSize(available, Math.round((available * originalHeight) / originalWidth))
}

// 表格命令层：与协同编辑器共用 useTableCommands（选区包装/定位/薄命令）；
// 跨页续表整链操作（链查找/整删/整选/均分/样式预设）留在本文件
const { getTableCellSelection, runTableCommand, currentTableInfo, addRowBefore, addRowAfter, addColumnBefore, addColumnAfter, deleteRow, deleteColumn, toggleHeaderCell, mergeCells, splitCell, setCellVerticalAlign, setCellShading } = useTableCommands(editor)
const toggleHeaderCellCmd = toggleHeaderCell
/** 选中当前行/列：用 TableMap 的矩形选区复用 prosemirror-tables 的多格操作链路。 */
function selectTableAxis(axis: 'row' | 'column') {
  const e = editor.value
  const info = currentTableInfo()
  const selection = getTableCellSelection()
  if (!e || !info || !selection) return
  const map = TableMap.get(info.node)
  const relativeCellPos = selection.$anchorCell.pos - (info.pos + 1)
  try {
    const rect = map.findCell(relativeCellPos)
    const anchorRelative = axis === 'row' ? map.positionAt(rect.top, 0, info.node) : map.positionAt(0, rect.left, info.node)
    const headRelative = axis === 'row' ? map.positionAt(rect.top, map.width - 1, info.node) : map.positionAt(map.height - 1, rect.left, info.node)
    const nextSelection = CellSelection.create(e.state.doc, info.pos + 1 + anchorRelative, info.pos + 1 + headRelative)
    e.view.dispatch(e.state.tr.setSelection(nextSelection))
    e.view.focus()
  } catch {
    /* 表格刚被分页事务重建时端点可能暂时失效，不打断编辑。 */
  }
}
function selectTableRow() {
  selectTableAxis('row')
}
function selectTableColumn() {
  selectTableAxis('column')
}
// ===== 平均分布行/列（对标 WPS「布局→分布」；作用于光标所在的表格分段）=====
function distributeColumns() {
  const info = currentTableInfo()
  if (!info || !editor.value) return
  // 整链写：列宽只写当前段会让续段列宽不一致，跨页错位且回流时被归一化拉回
  const targets = currentChainTargets(info)
  const cols = TableMap.get(targets[0].node).width
  if (cols < 2) return
  const base = Math.floor(info.el.getBoundingClientRect().width / cols)
  if (base < 36) return
  const tr = editor.value.state.tr
  targets.forEach(segment => {
    const seen = new Set<number>()
    TableMap.get(segment.node).map.forEach(relativeCellPos => {
      if (seen.has(relativeCellPos)) return
      seen.add(relativeCellPos)
      const cell = segment.node.nodeAt(relativeCellPos)
      if (!cell) return
      const colspan = Math.max(1, Number(cell.attrs.colspan) || 1)
      const colwidth = Array.from({ length: colspan }, () => base)
      tr.setNodeMarkup(segment.pos + 1 + relativeCellPos, null, { ...cell.attrs, colwidth })
    })
  })
  if (!tr.docChanged) return
  editor.value.view.dispatch(tr)
  editor.value.view.focus()
}
function distributeRows() {
  const e = editor.value
  const info = currentTableInfo()
  if (!e || !info) return
  // 整链实测均摊（WPS「平均分布各行」作用于整表）：跨页表只量当前段会把
  // 段高（≈页高）误当全表高，行高被放大后跨页边界 overflow 推行、行回流
  // 又拉回，表现为持续抖动；全表等高后剩余空间小于任意一行，回流通道自然失活。
  const targets = currentChainTargets(info)
  let total = 0
  let count = 0
  const rows: Array<{ pos: number; node: ProseMirrorNode }> = []
  targets.forEach(segment => {
    const tableEl = tableElForSegment(segment.pos)
    const trEls = tableEl ? Array.from(tableEl.rows) : []
    let rowIndex = 0
    segment.node.forEach((row, rowOffset) => {
      // 克隆表头行是布局层显示产物：不参与测量，但随表头行同步写高保持显示一致
      if (row.attrs.paginationHeaderClone !== true) {
        const trEl = trEls[rowIndex]
        // offsetHeight 是布局像素（rowHeight attr 的口径）；getBoundingClientRect
        // 在视口整体缩放下是渲染像素，量出的行高会整体偏小，跨页判断随之失效
        total += trEl ? trEl.offsetHeight : 0
        count += 1
      }
      rows.push({ pos: segment.pos + 1 + rowOffset, node: row })
      rowIndex += 1
    })
  })
  if (count < 2 || !(total > 0)) return
  const avg = Math.max(24, Math.round(total / count))
  const tr = e.state.tr
  rows.forEach(({ pos, node }) => {
    if ((node.attrs.rowHeight ?? null) === avg) return
    tr.setNodeMarkup(pos, null, { ...node.attrs, rowHeight: avg })
  })
  if (!tr.docChanged) return
  e.view.dispatch(tr)
  e.view.focus()
}
// ===== 自动调整（对标 WPS 表格工具「自动调整」）：窗口/内容自适应、行列互换 =====
/** 光标所在逻辑表的整链分段（跨页续表一起算）；链查找失败退回单段。 */
function currentChainTargets(info: { pos: number; node: ProseMirrorNode }): Array<{ pos: number; node: ProseMirrorNode }> {
  const e = editor.value
  if (!e) return [{ pos: info.pos, node: info.node }]
  const segments = findTableChainSegments(e.state, info.pos)
  return segments.length ? segments : [{ pos: info.pos, node: info.node }]
}
/** 分段表格的 DOM <table>（TableView 外层是 tableWrapper，需下探一层）。 */
function tableElForSegment(pos: number): HTMLTableElement | null {
  const e = editor.value
  if (!e) return null
  const dom = e.view.nodeDOM(pos)
  if (!dom) return null
  return dom instanceof HTMLTableElement ? dom : ((dom as HTMLElement).querySelector('table') ?? null)
}
/** 版心宽（px）：实测首张纸内宽，页面未挂载时按首节几何（含方向）与页边距估算（与表格归一化同源）。 */
function pageContentWidthPx(): number {
  let contentWidth = 0
  const pageEl = pagesEl.value?.querySelector('.gov-pagination-page')
  if (pageEl) {
    const cs = getComputedStyle(pageEl)
    contentWidth = pageEl.clientWidth - parseFloat(cs.paddingLeft) - parseFloat(cs.paddingRight)
  }
  if (!(contentWidth > 0)) {
    // 纸宽 px 去边框 2px，再扣左右边距：按首节几何与纸张方向换算（横向/A3 等
    // 非默认纸张不能按 A4 纵向估，否则表格归一化/自动调整会按错误版心压宽）
    const g = firstSectionGeometry.value
    const paper = resolvePaperDimensions(g.widthMm, g.heightMm, g.orientation)
    const gm = g.margins ?? props.pageMargins ?? DEFAULT_MARGINS
    contentWidth = mmToPxNumber(paper.widthMm) - 2 - mmToPxNumber(gm.left) - mmToPxNumber(gm.right)
  }
  contentWidth = Math.floor(contentWidth)
  return contentWidth > 0 ? contentWidth : 0
}
/** 根据窗口自动调整表格：总宽等比缩放为版心宽，末列吸收取整误差。 */
function autofitTableWindow() {
  const e = editor.value
  const info = currentTableInfo()
  if (!e || !info) return
  const targets = currentChainTargets(info)
  const head = targets[0]
  const headEl = tableElForSegment(head.pos)
  if (!headEl) return
  const widths = readTableColumnWidthsPx({ pos: head.pos, node: head.node, el: headEl })
  const contentWidth = pageContentWidthPx()
  if (!widths || !(contentWidth > 0)) return
  const sum = widths.reduce((acc, w) => acc + w, 0)
  if (!(sum > 0)) return
  const wanted = widths.map(w => Math.max(1, Math.round((w * contentWidth) / sum)))
  wanted[wanted.length - 1] += contentWidth - wanted.reduce((acc, w) => acc + w, 0)
  if (wanted[wanted.length - 1] < 1) wanted[wanted.length - 1] = 1
  const tr = e.state.tr
  writeChainColwidths(tr, targets, wanted)
  if (tr.docChanged) {
    e.view.dispatch(tr)
    e.view.focus()
  }
}
/** 逐段实测每列内容自然宽：对格内块级子元素临时设 width:max-content 后读
 *  clientWidth（布局像素，不受视口缩放影响；scrollWidth 恒 ≥ clientWidth，
 *  会把短列量成当前列宽导致只放不收），跨行合并格用占位数组换算逻辑列号。 */
function measureContentColumnWidths(tableEl: HTMLTableElement, out: number[]) {
  const restore: Array<{ el: HTMLElement; width: string; maxWidth: string }> = []
  try {
    const rowspans: number[] = []
    Array.from(tableEl.rows).forEach(trEl => {
      let col = 0
      Array.from(trEl.cells).forEach(cellEl => {
        while (rowspans[col] > 0) col += 1
        const colspan = Math.max(1, cellEl.colSpan || 1)
        const rowspan = Math.max(1, cellEl.rowSpan || 1)
        let inner = 0
        Array.from(cellEl.children).forEach(child => {
          const el = child as HTMLElement
          const width = el.style.width
          const maxWidth = el.style.maxWidth
          el.style.width = 'max-content'
          el.style.maxWidth = 'none'
          restore.push({ el, width, maxWidth })
          inner = Math.max(inner, el.clientWidth)
        })
        if (!inner) inner = cellEl.scrollWidth
        const cs = getComputedStyle(cellEl)
        const natural = Math.ceil(inner + parseFloat(cs.paddingLeft || '0') + parseFloat(cs.paddingRight || '0') + parseFloat(cs.borderLeftWidth || '0') + parseFloat(cs.borderRightWidth || '0'))
        const per = Math.ceil(natural / colspan)
        for (let j = 0; j < colspan; j += 1) {
          rowspans[col + j] = rowspan - 1
          out[col + j] = Math.max(out[col + j] ?? 0, per)
        }
        col += colspan
      })
      for (let c = 0; c < rowspans.length; c += 1) rowspans[c] = Math.max(0, rowspans[c] - 1)
    })
  } finally {
    restore.forEach(({ el, width, maxWidth }) => {
      el.style.width = width
      el.style.maxWidth = maxWidth
    })
  }
}
/** 根据内容自动调整表格：各列按内容重新分配；纸面恒满版心，总宽超版心时等比压回。 */
function autofitTableContent() {
  const e = editor.value
  const info = currentTableInfo()
  if (!e || !info) return
  const targets = currentChainTargets(info)
  const colCount = TableMap.get(targets[0].node).width
  const naturals: number[] = new Array(colCount).fill(0)
  for (const segment of targets) {
    const tableEl = tableElForSegment(segment.pos)
    if (tableEl) measureContentColumnWidths(tableEl, naturals)
  }
  const contentWidth = pageContentWidthPx()
  if (!(contentWidth > 0) || !naturals.some(w => w > 0)) return
  const MIN_COL = 36 // 与 columnResizing cellMinWidth 同口径
  let wanted = naturals.map(w => Math.min(contentWidth, Math.max(MIN_COL, Math.round(w))))
  const sum = wanted.reduce((acc, w) => acc + w, 0)
  if (sum > contentWidth) {
    const scale = contentWidth / sum
    wanted = wanted.map(w => Math.max(1, Math.round(w * scale)))
    wanted[wanted.length - 1] += contentWidth - wanted.reduce((acc, w) => acc + w, 0)
    if (wanted[wanted.length - 1] < 1) wanted[wanted.length - 1] = 1
  }
  const tr = e.state.tr
  writeChainColwidths(tr, targets, wanted)
  if (tr.docChanged) {
    e.view.dispatch(tr)
    e.view.focus()
  }
}
/** 行列互换：整链逻辑表（剔除克隆表头行）按占位矩阵转置重建，合并格的
 *  colspan/rowspan 随轴互换；一次事务整体替换，跨页拆分交给分页引擎重排。 */
function transposeTable() {
  const e = editor.value
  const info = currentTableInfo()
  if (!e || !info) return
  const targets = currentChainTargets(info)
  const rows: ProseMirrorNode[] = []
  targets.forEach(segment => {
    segment.node.forEach(row => {
      if (row.attrs.paginationHeaderClone !== true) rows.push(row)
    })
  })
  if (!rows.length) return
  type CellDesc = { node: ProseMirrorNode; colspan: number; rowspan: number }
  const grid: Array<Array<CellDesc | 'covered' | undefined>> = []
  rows.forEach((row, r) => {
    let col = 0
    row.forEach(cell => {
      while (grid[r]?.[col]) col += 1
      const colspan = Math.max(1, Number(cell.attrs.colspan) || 1)
      const rowspan = Math.max(1, Number(cell.attrs.rowspan) || 1)
      for (let dr = 0; dr < rowspan; dr += 1) {
        for (let dc = 0; dc < colspan; dc += 1) {
          if (!grid[r + dr]) grid[r + dr] = []
          grid[r + dr][col + dc] = dr === 0 && dc === 0 ? { node: cell, colspan, rowspan } : 'covered'
        }
      }
      col += colspan
    })
  })
  const newRowTotal = grid.reduce((max, row) => Math.max(max, row.length), 0) // 新行数 = 原列数
  const newColTotal = grid.length // 新列数 = 原行数
  if (!newRowTotal || !newColTotal || (newRowTotal === 1 && newColTotal === 1)) return
  const cellType = e.state.schema.nodes.tableCell
  if (!cellType) return
  const newRows: ProseMirrorNode[] = []
  for (let i = 0; i < newRowTotal; i += 1) {
    const cells: ProseMirrorNode[] = []
    for (let j = 0; j < newColTotal; j += 1) {
      // 转置：新表 (i, j) = 原表 (行 j, 列 i)
      const desc = grid[j]?.[i]
      if (desc === 'covered') continue // 锚点格的跨度已覆盖此位
      if (!desc) {
        // 原表占位矩阵理应完整；稀疏洞兜底补空格保证表结构合法
        const spare = cellType.createAndFill()
        if (!spare) return
        cells.push(spare)
        continue
      }
      // 转置后跨轴互换：原 colspan（横向跨几列）变成新 rowspan（纵向跨几行）
      const attrs = { ...desc.node.attrs, colspan: desc.rowspan, rowspan: desc.colspan, colwidth: null }
      cells.push(desc.node.type.create(attrs, desc.node.content, desc.node.marks))
    }
    newRows.push(rows[0].type.create(null, Fragment.fromArray(cells)))
  }
  const head = targets[0]
  const headAttrs = { ...head.node.attrs, paginationContinuation: false, paginationBaseRow: 0 }
  const newTable = head.node.type.create(headAttrs, Fragment.fromArray(newRows), head.node.marks)
  const last = targets[targets.length - 1]
  const from = head.pos
  const tr = e.state.tr.replaceWith(from, last.pos + last.node.nodeSize, newTable)
  try {
    // 光标放回新表首格（from+2 = 表开标记 + 首行开标记，near 向后落进格内）
    tr.setSelection(TextSelection.near(tr.doc.resolve(from + 2)))
  } catch {
    /* 结构异常时保持默认选区 */
  }
  e.view.dispatch(tr)
  e.view.focus()
}
// ===== 表格属性对话框：自包含组件 parts/TablePropsDialog.vue，宿主只管开关与分布命令 =====
const tablePropsVisible = ref(false)
function openTableProps() {
  tablePropsVisible.value = true
}

// ===== 行高拖拽手柄（prosemirror-tables 无行高拖拽，自研）=====
// 命中判定在 editorProps.handleDOMEvents；拖拽期间直接改 tr 内联高度做实时预览
// （零事务），松手一次性 setNodeMarkup 提交 rowHeight——单事务、内容不动、可撤销。
let rowResizeDrag: { rowPos: number; rowEl: HTMLTableRowElement; startY: number; startHeight: number } | null = null
// 右键菜单由 mousedown → contextmenu 两个事件组成。ProseMirror 的默认
// mousedown 可能在 contextmenu 之前把 CellSelection 折叠成当前单元格，
// 因此在按下阶段暂存端点，右键菜单打开时再恢复整片选区。
let tableContextMenuSelection: { anchor: number; head: number } | null = null
/** 表格右键菜单打开期间暂存的框选（anchor/head）：菜单渲染等引发的 DOM 选区
 *  同步会把 CellSelection 打回文本选区，动作执行前须按此恢复。 */
let tableMenuCellSelection: { anchor: number; head: number } | null = null
function tableRowBorderHit(target: EventTarget | null, clientX: number, clientY: number): HTMLTableCellElement | null {
  const cell = target instanceof Element ? target.closest('td,th') : null
  if (!(cell instanceof HTMLTableCellElement)) return null
  const rect = cell.getBoundingClientRect()
  // 命中下边缘 ±4px；右缘 8px 内是列宽把手领地，让位
  if (clientY < rect.bottom - 4 || clientY > rect.bottom + 3) return null
  if (clientX > rect.right - 8) return null
  return cell
}
const inTable = computed(() => {
  void tick.value
  const e = editor.value
  if (!e) return false
  return e.state.selection instanceof CellSelection || !!cellAround(e.state.selection.$from) || e.isActive('table')
})
function activeTableCellNode(): ProseMirrorNode | null {
  const e = editor.value
  if (!e) return null
  const selection = getTableCellSelection()
  return selection?.$anchorCell.nodeAfter || null
}
function activeTableCellAttrs(): Record<string, unknown> | null {
  return (activeTableCellNode()?.attrs as Record<string, unknown> | undefined) || null
}
function activeTableBorderSideSpec() {
  const sides = activeTableCellAttrs()?.borderSides as TableBorderSides | null | undefined
  return sides ? Object.values(sides).find(item => item && item !== '0') || null : null
}
const activeTableRepeatHeader = computed(() => {
  void tick.value
  const info = currentTableInfo()
  return info?.node.attrs.repeatHeader === true
})
/** 光标所在表格行（右键「不允许跨页断行」的状态源与写入目标） */
function activeTableRowNode(): { node: ProseMirrorNode; pos: number } | null {
  const e = editor.value
  const $from = e?.state.selection.$from
  if (!e || !$from) return null
  for (let depth = $from.depth; depth > 0; depth -= 1) {
    const node = $from.node(depth)
    if (node.type.name === 'tableRow') return { node, pos: $from.before(depth) }
  }
  return null
}
const activeRowCantSplit = computed(() => {
  void tick.value
  return activeTableRowNode()?.node.attrs.cantSplit === true
})
/** 行级「不允许跨页断行」（w:cantSplit 同语义）：分页引擎行本为原子，
 *  此开关把状态写入行属性并随导入导出与 Word/WPS 往返 */
function setTableRowCantSplit(enabled: boolean) {
  const e = editor.value
  const row = activeTableRowNode()
  if (!e || !row || !canEditDoc.value) return
  const tr = e.state.tr.setNodeMarkup(row.pos, null, { ...row.node.attrs, cantSplit: enabled })
  e.view.dispatch(tr)
  e.view.focus()
}
/** 当前格垂直对齐状态（默认 top）：对齐按钮组的主态高亮。 */
const activeTableCellValign = computed<'top' | 'middle' | 'bottom'>(() => {
  void tick.value
  const value = activeTableCellAttrs()?.verticalAlign
  return value === 'middle' || value === 'bottom' ? value : 'top'
})
/** 表头行按钮态：逻辑表（跨页取首段）首行是否已全部是表头单元格。 */
const tableHeadRowIsHeader = computed(() => {
  void tick.value
  const e = editor.value
  const info = currentTableInfo()
  if (!e || !info) return false
  const segs = findTableChainSegments(e.state, info.pos)
  const head = segs.length ? segs[0] : { node: info.node }
  const firstRow = head.node.firstChild
  if (!firstRow || !firstRow.childCount) return false
  return Array.from({ length: firstRow.childCount }, (_, i) => firstRow.child(i).type.name === 'tableHeader').every(Boolean)
})
/** 是否框选了多个单元格（合并按钮的可用/高亮条件）。 */
const tableSelectionMulti = computed(() => {
  void tick.value
  const selection = editor.value?.state.selection
  return selection instanceof CellSelection && selection.$anchorCell.pos !== selection.$headCell.pos
})
const activeTableCellShading = computed(() => {
  const value = activeTableCellAttrs()?.backgroundColor
  return typeof value === 'string' && value ? value : null
})
const activeTableCellBorderColor = computed(() => {
  const value = activeTableCellAttrs()?.borderColor
  if (typeof value === 'string' && value) return value
  const sideValue = activeTableBorderSideSpec()
  const match = typeof sideValue === 'string' ? sideValue.match(/(#[0-9a-f]{3,8}|rgba?\([^)]*\))/i) : null
  return match?.[1] || ''
})
const activeTableCellBorderWidth = computed(() => {
  const attrs = activeTableCellAttrs()
  const value = attrs?.borderWidth
  if (typeof value === 'string' && value) return value
  const sideValue = activeTableBorderSideSpec()
  const match = typeof sideValue === 'string' ? sideValue.match(/[\d.]+(?:pt|px)/) : null
  return match?.[0] || '1pt'
})
// 右键菜单/表格操作下拉的图标与命令处理器：装配逻辑在 parts/tableContextMenu.ts
const TABLE_MENU_ICONS: TableMenuIcons = {
  insert: TableRowAddAboveIcon,
  merge: Grid,
  split: Scissor,
  valign: CellAlignMiddleIcon,
  valignTop: CellAlignTopIcon,
  valignMiddle: CellAlignMiddleIcon,
  valignBottom: CellAlignBottomIcon,
  halign: AlignCenterIcon,
  autofit: AutofitWindowIcon,
  transpose: TransposeIcon,
  header: TableHeaderIcon,
  select: SelectAllIcon,
  stylePreset: Brush,
  shading: Grid,
  props: Setting,
  deleteRow: TableRowDeleteIcon,
  deleteColumn: TableColumnDeleteIcon,
  deleteTable: CloseIcon,
}
const tableMenuHandlers: TableMenuHandlers = {
  addRowBefore,
  addRowAfter,
  addColumnBefore,
  addColumnAfter,
  deleteRow,
  deleteColumn,
  mergeCells,
  splitCell,
  setCellVerticalAlign,
  setAlign,
  autofitTableWindow,
  autofitTableContent,
  transposeTable,
  distributeRows,
  distributeColumns,
  toggleHeaderRow: () => toggleHeaderRowCmd(),
  toggleHeaderColumn: () => toggleHeaderColumnCmd(),
  toggleHeaderCell: toggleHeaderCellCmd,
  setRepeatHeader: on => setTableRepeatHeader(on),
  setRowCantSplit: on => setTableRowCantSplit(on),
  selectTableRow,
  selectTableColumn,
  selectWholeTable,
  applyStylePreset: applyTableStylePreset,
  setCellShading,
  openProps: openTableProps,
  deleteWholeTable,
}
function requestComment() {
  const e = editor.value
  if (!e || e.state.selection.empty) return
  const { from, to } = e.state.selection
  emit('request-comment', e.state.doc.textBetween(from, to, ' ').trim())
}
function addComment(commentId: string) {
  editor.value?.chain().focus().setMark('comment', { commentId, resolved: false }).run()
}
function setCommentResolved(commentId: string, resolved: boolean) {
  const e = editor.value
  if (!e) return
  const matched: Array<{ from: number; to: number; mark: ProseMirrorMark }> = []
  e.state.doc.descendants((node, pos) => {
    if (!node.isText) return
    const mark = node.marks.find(item => item.type.name === 'comment' && item.attrs.commentId === commentId)
    if (mark) matched.push({ from: pos, to: pos + node.nodeSize, mark })
  })
  if (!matched.length) return
  const tr = e.state.tr
  for (const range of matched) {
    tr.removeMark(range.from, range.to, range.mark)
    tr.addMark(range.from, range.to, e.state.schema.marks.comment.create({ commentId, resolved }))
  }
  e.view.dispatch(tr)
}
function removeComment(commentId: string) {
  const e = editor.value
  if (!e) return
  const ranges: Array<{ from: number; to: number }> = []
  e.state.doc.descendants((node, pos) => {
    if (!node.isText) return
    const mark = node.marks.find(item => item.type.name === 'comment' && item.attrs.commentId === commentId)
    if (mark) ranges.push({ from: pos, to: pos + node.nodeSize })
  })
  if (!ranges.length) return
  const tr = e.state.tr
  for (const range of ranges) {
    tr.removeMark(range.from, range.to, e.state.schema.marks.comment)
  }
  e.view.dispatch(tr)
}
function getCommentIds() {
  const e = editor.value
  if (!e) return []
  const ids = new Set<string>()
  e.state.doc.descendants(node => {
    if (!node.isText) return
    for (const mark of node.marks) {
      if (mark.type.name === 'comment' && mark.attrs.commentId) ids.add(String(mark.attrs.commentId))
    }
  })
  return Array.from(ids)
}
// ── 对象右键菜单 ──
const objectContextMenu = ref<{ type: 'image' | 'table'; x: number; y: number } | null>(null)
function closeObjectContextMenu() {
  objectContextMenu.value = null
  window.removeEventListener('mousedown', closeObjectContextMenu)
  window.removeEventListener('scroll', closeObjectContextMenu, true)
}
function openObjectContextMenu(type: 'image' | 'table', x: number, y: number) {
  imageBorderOpen.value = false
  closeEditorContextMenu()
  closeObjectContextMenu()
  objectContextMenu.value = { type, x: Math.max(8, Math.min(window.innerWidth - 190, x)), y: Math.max(8, Math.min(window.innerHeight - 360, y)) }
  window.setTimeout(() => {
    window.addEventListener('mousedown', closeObjectContextMenu)
    window.addEventListener('scroll', closeObjectContextMenu, true)
  }, 0)
}
function runObjectMenu(action: () => void | Promise<void>) {
  closeObjectContextMenu()
  void action()
}

const editorContextMenu = ref<{ x: number; y: number } | null>(null)
function closeEditorContextMenu() {
  if (!editorContextMenu.value) return
  editorContextMenu.value = null
  window.removeEventListener('mousedown', closeEditorContextMenu)
  window.removeEventListener('scroll', closeEditorContextMenu, true)
}
function openEditorContextMenu(x: number, y: number) {
  closeObjectContextMenu()
  closeEditorContextMenu()
  editorContextMenu.value = { x: Math.max(8, Math.min(window.innerWidth - 230, x)), y: Math.max(8, Math.min(window.innerHeight - 320, y)) }
  window.setTimeout(() => {
    window.addEventListener('mousedown', closeEditorContextMenu)
    window.addEventListener('scroll', closeEditorContextMenu, true)
  }, 0)
}
const editorContextMenuItems = computed<ContextMenuItem[]>(() =>
  buildEditorContextMenuItems(
    {
      undo: RefreshLeft,
      redo: RefreshRight,
      cut: Scissor,
      copy: CopyDocument,
      clipboard: ClipboardIcon,
      clearFormat: Eraser,
      link: LinkIcon,
      font: Type,
      para: Ruler,
    },
    {
      undo: () => undo(),
      redo: () => redo(),
      cut: () => cutSelection(),
      copy: () => copySelection(),
      paste: () => void applyPasteVariant('rich'),
      pasteText: () => void applyPasteVariant('text'),
      clearFormat: () => clearInlineStyle(),
      openLinkPopover: () => openLinkPopover(),
      openFontDialog: () => openFontDialog(),
      openParaDialog: () => openParaDialog(),
      insertPageBreak: () => insertFlowBreak('page'),
      insertSectionBreak: () => insertFlowBreak('section'),
      insertPageSectionBreak: () => insertFlowBreak('page-section'),
      requestPageLayout: () => emit('request-page-layout'),
    },
    { hasSelection: hasSelection.value, canUndo: canUndo.value, canRedo: canRedo.value, embedMode: props.embedMode },
  ),
)
function onEditorContextMenuSelect(item: ContextMenuItem) {
  closeEditorContextMenu()
  void item.action?.()
}

/** 右键菜单数据（数据驱动，ContextMenu 组件渲染）：图片含“对齐方式”二级子菜单 */
const objectMenuItems = computed<ContextMenuItem[]>(() => {
  if (objectContextMenu.value?.type === 'image') {
    return [
      { key: 'replace', label: '替换图片', icon: Refresh, action: () => void replaceImage() },
      { key: 'caption', label: '添加或编辑题注', icon: EditPen, action: () => openImageCaptionProperties() },
      { key: 'fit', label: '适应页面宽度', icon: FullScreen, action: () => fitImageToPage() },
      { key: 'original-size', label: '恢复原始大小', icon: Picture, action: () => restoreImageOriginalSize() },
      {
        key: 'align',
        label: '对齐方式',
        icon: Menu,
        children: [
          { key: 'align-left', label: '左对齐', icon: Back, action: () => setImageAlign('left') },
          { key: 'align-center', label: '居中', icon: Minus, action: () => setImageAlign('center') },
          { key: 'align-right', label: '右对齐', icon: Right, action: () => setImageAlign('right') },
        ],
      },
      {
        key: 'wrap',
        label: '文字环绕',
        icon: Menu,
        children: [
          { key: 'wrap-none', label: '嵌入型（独占一行）', action: () => setImageWrap('none') },
          { key: 'wrap-left', label: '左侧环绕', action: () => setImageWrap('left') },
          { key: 'wrap-right', label: '右侧环绕', action: () => setImageWrap('right') },
        ],
      },
      {
        key: 'border',
        label: '图片边框',
        icon: Brush,
        children: [
          { key: 'border-none', label: '无边框', action: () => setImageBorderStyle('none') },
          { key: 'border-solid-thin', label: '实线 · 细', action: () => applyImageBorderPreset('solid', '0.5px') },
          { key: 'border-solid', label: '实线 · 标准', action: () => applyImageBorderPreset('solid', '1px') },
          { key: 'border-dashed', label: '虚线 · 标准', action: () => applyImageBorderPreset('dashed', '1px') },
          { key: 'border-dotted', label: '点线 · 标准', action: () => applyImageBorderPreset('dotted', '1px') },
          { key: 'border-double', label: '双线 · 标准', action: () => applyImageBorderPreset('double', '1px') },
          { key: 'border-more', label: '更多边框设置', action: () => openImageBorderSettings() },
        ],
      },
      {
        key: 'rotate',
        label: '旋转',
        icon: RefreshRight,
        children: [
          { key: 'rotate-left', label: '向左旋转 90°', icon: RefreshLeft, action: () => rotateImage(-90) },
          { key: 'rotate-right', label: '向右旋转 90°', icon: RefreshRight, action: () => rotateImage(90) },
          { key: 'rotate-reset', label: '重置旋转', action: () => setImageRotation(0) },
        ],
      },
      {
        key: 'flip',
        label: '翻转',
        icon: Refresh,
        children: [
          { key: 'flip-horizontal', label: '水平翻转', action: () => onImageFlipCommand('horizontal') },
          { key: 'flip-vertical', label: '垂直翻转', action: () => onImageFlipCommand('vertical') },
          { key: 'flip-reset', label: '重置翻转', action: () => onImageFlipCommand('reset') },
        ],
      },
      { key: 'props', label: '图片属性', icon: Setting, action: () => openImageProperties() },
      { key: 'reset-layout', label: '重置图片格式', icon: Refresh, action: () => resetImageLayout() },
      { key: 'delete', label: '删除图片', icon: Delete, danger: true, action: () => deleteImage() },
    ]
  }
  return buildTableContextMenuItems(TABLE_MENU_ICONS, tableMenuHandlers, { repeatHeader: activeTableRepeatHeader.value, rowCantSplit: activeRowCantSplit.value, shadeColors: TABLE_SHADE_COLORS })
})
function onObjectMenuSelect(item: ContextMenuItem) {
  const isTableMenu = objectContextMenu.value?.type === 'table'
  const e = editor.value
  // 菜单打开期间 PM 可能把框选同步回文本选区：执行动作前按暂存恢复
  if (isTableMenu && tableMenuCellSelection && e && !(e.state.selection instanceof CellSelection)) {
    try {
      e.view.dispatch(e.state.tr.setSelection(CellSelection.create(e.state.doc, tableMenuCellSelection.anchor, tableMenuCellSelection.head)))
    } catch {
      /* 端点失效则按当前选区执行 */
    }
  }
  tableMenuCellSelection = null
  runObjectMenu(() => item.action?.())
}

// ── 修订留痕编排：区间扫描/右键菜单/审阅条/计数导航/整篇接受拒绝（parts/useTrackChanges）──
const { trackMenu, trackBar, trackChangeCount, openTrackMenu, closeTrackMenu, openTrackBarAt, closeTrackBar, findTrackRangeAt, navigateTrack, applyTrackBar, applyTrackMenu, refreshTrackCount, resetTrackNav, toolbarNavigateTrack, resolveToolbarCurrent, acceptAllChanges, rejectAllChanges } = useTrackChanges({
  editor,
  flattenHtml: flattenPagedHtml,
  countEnabled: () => props.trackChanges || props.diffMode,
  onResolved: payload => emit('track-resolved', payload),
})
function toggleBold() {
  if (routeChromeToggle('bold')) return
  editor.value?.chain().focus().toggleBold().run()
}
function toggleItalic() {
  if (routeChromeToggle('italic')) return
  editor.value?.chain().focus().toggleItalic().run()
}
function toggleStrike() {
  if (routeChromeToggle('strikeThrough')) return
  editor.value?.chain().focus().toggleStrike().run()
}
/** 光标祖先链上的有序列表信息：跨页续段片段切前缀时保持编号用 */
function ancestorOrderedInfo(): { start: number; continuation: boolean } | null {
  const e = editor.value
  if (!e) return null
  const { $from } = e.state.selection
  for (let depth = $from.depth; depth >= 1; depth -= 1) {
    const node = $from.node(depth)
    if (node.type.name === 'orderedList') {
      return { start: Number(node.attrs.start) || 1, continuation: node.attrs.listContinuation === true }
    }
  }
  return null
}
/** 把光标所在（祖先链）有序列表节点的 start/续段标记写回（前缀切换后编号不回落 1） */
function restoreOrderedListStart() {
  const e = editor.value
  if (!e) return
  const info = ancestorOrderedInfo()
  if (!info) return
  const { $from } = e.state.selection
  for (let depth = $from.depth; depth >= 1; depth -= 1) {
    const node = $from.node(depth)
    if (node.type.name === 'orderedList') {
      const pos = $from.before(depth)
      const attrs = { ...node.attrs, start: info.start, listContinuation: info.continuation || node.attrs.listContinuation === true }
      e.view.dispatch(e.state.tr.setNodeMarkup(pos, null, attrs, node.marks))
      return
    }
  }
}
/** 页首新 ol 的续段标记：切前缀经 ul 中转后祖先链已断，若新 ol 恰是页面
 *  首节点且前页末尾也是有序列表，按跨页续段标记（编号由规整 pass 接续） */
function markPageTopListContinuation() {
  const e = editor.value
  if (!e) return
  const { $from } = e.state.selection
  let depth = $from.depth
  while (depth >= 1 && $from.node(depth).type.name !== 'orderedList') depth -= 1
  if (depth < 1) return
  const node = $from.node(depth)
  const olPos = $from.before(depth)
  const $ol = e.state.doc.resolve(olPos)
  if ($ol.parentOffset !== 0 || $ol.parent.type.name !== 'paginationPage') return
  // 找前一个页节点的末子节点（页顶层子级 = 各块，前页末块是有序列表才接续）；
  // 索引循环而非 forEach：闭包赋值会被 CFA 忽略，prevLast 收窄成 never
  const pagePos = olPos - 1
  let prevLast: ProseMirrorNode | null = null
  let childOffset = 0
  for (let i = 0; i < e.state.doc.childCount; i += 1) {
    const child = e.state.doc.child(i)
    if (childOffset + child.nodeSize === pagePos) prevLast = child.lastChild || null
    childOffset += child.nodeSize
  }
  if (!prevLast || prevLast.type.name !== 'orderedList') return
  e.view.dispatch(e.state.tr.setNodeMarkup(olPos, null, { ...node.attrs, listContinuation: true }, node.marks))
}
function toggleOrderedList() {
  const keep = ancestorOrderedInfo()
  editor.value?.chain().focus().toggleOrderedList().run()
  // 跨页续段片段切前缀会丢 start（Tiptap 新建列表从 1 起算）——回写编号
  if (keep) restoreOrderedListStart()
  else markPageTopListContinuation()
}
function toggleBulletList() {
  editor.value?.chain().focus().toggleBulletList().run()
}
function setListStyle(style: ListStyle) {
  const e = editor.value
  if (!e) return
  const isOrdered = ORDERED_LIST_STYLES.some(item => item.value === style)
  const targetName = isOrdered ? 'orderedList' : 'bulletList'
  const otherName = isOrdered ? 'bulletList' : 'orderedList'
  const chain = e.chain().focus()

  // 先切换列表类型，再写入样式属性；这样从有序切无序、从无序切有序都能一步完成。
  if (e.isActive(otherName)) {
    if (isOrdered) chain.toggleOrderedList()
    else chain.toggleBulletList()
  } else if (!e.isActive(targetName)) {
    if (isOrdered) chain.toggleOrderedList()
    else chain.toggleBulletList()
  }
  chain.updateAttributes(targetName, isOrdered ? { listStyleType: style, type: null } : { listStyleType: style }).run()
}
function onListCommand(command: string) {
  const [kind, style] = command.split(':')
  if ((kind === 'ul' || kind === 'ol') && style) setListStyle(style as ListStyle)
}
function liftListItem() {
  editor.value?.chain().focus().liftListItem('listItem').run()
}
function sinkListItem() {
  editor.value?.chain().focus().sinkListItem('listItem').run()
}
// 工具栏 select 回调
function onFontFamily(v: string) {
  setFontFamily(v)
}
// ===== 选项卡工具栏状态 =====
const activeTab = ref<'start' | 'insert' | 'page' | 'review' | 'view' | 'table' | 'image'>('start')

const RIBBON_TABS = [
  { key: 'start', name: '开始' },
  { key: 'insert', name: '插入' },
  { key: 'page', name: '页面' },
  { key: 'review', name: '审阅' },
  { key: 'view', name: '视图' },
  { key: 'table', name: '表格' },
  { key: 'image', name: '图片' },
] as const
// 嵌入模式与协同模式：审阅（批注/修订/校对）依赖账号体系与内部面板，整页签
// 隐藏；协同的页面几何经共享 PageLayout + 派生分页引擎生效，「页面」页签开放
// （分栏/竖排/套红等引擎未覆盖项在页签内部按 isCollab 局部隐藏）
const ribbonTabs = computed(() => {
  if (isCollab || props.embedMode) return RIBBON_TABS.filter(tab => tab.key !== 'review')
  return RIBBON_TABS
})

// ── WPS 式上下文页签状态机 ──
// baseTab：进入表格/图片上下文前所在的常规页签，离开上下文时的回落目标；
// 手动点击常规页签即更新。tableTabArmed：「表格」页签被手动点亮后为 true，
// 此后光标进出表格自动跟随——进表格亮「表格」、出表格回落、再进再亮；
// 未点燃时光标放进表格行不抢页签（光标路过不改变用户所在工具页）。
// 图片上下文全自动：光标位于含图行或图片被选中即亮「图片」，离开即回落。
const baseTab = ref<RibbonTabKey>('start')
const tableTabArmed = ref(false)

function saveBaseTab(tab: RibbonTabKey) {
  if (tab !== 'table' && tab !== 'image') baseTab.value = tab
}

// 页签点击：常规页签更新回落目标；「表格」点击即点燃自动跟随
function onRibbonTabClick(key: RibbonTabKey) {
  activeTab.value = key
  if (key === 'table') {
    tableTabArmed.value = true
    return
  }
  if (key !== 'image') baseTab.value = key
}

watch([imageContextActive, inTable], ([imgCtx, inTbl], [prevImgCtx, prevInTbl]) => {
  // 进入图片行/选中图片：记住回落页签并点亮「图片」（所见对象优先于表格）
  if (imgCtx && !prevImgCtx) {
    if (activeTab.value !== 'image') {
      saveBaseTab(activeTab.value)
      activeTab.value = 'image'
    }
    return
  }
  // 离开图片行：身处已点燃表格则表格优先，否则回落
  if (!imgCtx && prevImgCtx && activeTab.value === 'image') {
    activeTab.value = inTbl && tableTabArmed.value ? 'table' : baseTab.value
    return
  }
  // 进入表格：仅已点燃才自动跟随
  if (inTbl && !prevInTbl && tableTabArmed.value) {
    if (activeTab.value !== 'table' && activeTab.value !== 'image') {
      saveBaseTab(activeTab.value)
      activeTab.value = 'table'
    }
    return
  }
  // 离开表格：停在「表格」页签则回落
  if (!inTbl && prevInTbl && activeTab.value === 'table') {
    activeTab.value = baseTab.value
  }
})
watch([inTable, activeTab], ([value, tab]) => {
  if (!value || tab !== 'table') closeTableMenus()
})
watch([hasSelectedImage, activeTab], ([value, tab]) => {
  if (!value || tab !== 'image') imageBorderOpen.value = false
})
const fileBusy = computed(() => !props.docActive || props.generating)
const canEditDoc = computed(() => props.docActive && !props.diffMode && !props.readonly)
function onFileCommand(command: string) {
  if (command === 'export') emit('export-docx')
  else if (command === 'export-pdf') emit('export-pdf')
  else if (command === 'export-ofd') emit('export-ofd')
  else if (command === 'print') emit('print-doc')
  else if (command === 'print-preview') emit('print-preview-doc')
  else if (command === 'copy') emit('copy-all')
  else if (command === 'clear') emit('clear-doc')
}
// ===== 剪贴板（开始页签）：选区文本走 Clipboard API，失败降级 execCommand =====
const hasSelection = computed(() => {
  void tick.value
  const sel = editor.value?.state.selection
  return !!sel && !sel.empty
})
function selectionPlainText() {
  const e = editor.value
  if (!e) return ''
  const { from, to } = e.state.selection
  return e.state.doc.textBetween(from, to, '\n')
}
async function copySelection() {
  const text = selectionPlainText()
  if (!text) return
  const ok = await copyTextToClipboard(text, () => editor.value?.commands.focus())
  if (ok) ElMessage.success('已复制')
  else ElMessage.warning('复制失败，请用 Ctrl+C')
}
async function cutSelection() {
  const text = selectionPlainText()
  if (!text) return
  const ok = await copyTextToClipboard(text, () => editor.value?.commands.focus())
  if (!ok) {
    ElMessage.warning('剪切失败，请用 Ctrl+X')
    return
  }
  editor.value?.chain().focus().deleteSelection().run()
}
// ── 粘贴 split-button（保留源格式/合并格式/仅文本/选择性粘贴，WPS 同构）──
// 读 ClipboardItems 需安全上下文 + 授权；失败提示走 Ctrl+V（与旧行为一致）。
const pasteClipboardItems = ref<ClipboardItem[] | null>(null)
const pasteCap = ref({ hasHtml: false, hasText: false, hasImage: false })
const selectivePasteVisible = ref(false)
const selectivePasteKind = ref<PasteVariant>('rich')

async function readClipboardItems(): Promise<ClipboardItem[] | null> {
  try {
    if (!navigator.clipboard || typeof navigator.clipboard.read !== 'function') throw new Error('insecure')
    const items = await navigator.clipboard.read()
    if (!items.length) {
      ElMessage.info('剪贴板为空')
      return null
    }
    return items
  } catch {
    ElMessage.warning('浏览器未授权读取剪贴板，请在正文按 Ctrl+V 粘贴')
    return null
  }
}

function onPasteMenuVisible(visible: boolean) {
  if (!visible) return
  void (async () => {
    const items = await readClipboardItems()
    pasteClipboardItems.value = items
    if (!items) return
    const types = new Set(items.flatMap(item => item.types as string[]))
    pasteCap.value = {
      hasHtml: types.has('text/html'),
      hasText: types.has('text/plain'),
      hasImage: Array.from(types).some(t => t.startsWith('image/')),
    }
    selectivePasteKind.value = pasteCap.value.hasHtml ? 'rich' : pasteCap.value.hasImage ? 'image' : 'text'
  })()
}

async function pasteItemHtml(items: ClipboardItem[]): Promise<string> {
  for (const item of items) {
    if (item.types.includes('text/html')) return await (await item.getType('text/html')).text()
  }
  return ''
}
async function pasteItemText(items: ClipboardItem[]): Promise<string> {
  for (const item of items) {
    if (item.types.includes('text/plain')) return await (await item.getType('text/plain')).text()
  }
  return ''
}
async function pasteItemBlob(items: ClipboardItem[]): Promise<Blob | null> {
  for (const item of items) {
    const t = (item.types as string[]).find(t => t.startsWith('image/'))
    if (t) return await item.getType(t)
  }
  return null
}

/** 合并格式：结构语义（标题降级/粗斜体/列表）保留，行内装饰（颜色/字体/字号等 style）剥离 */
function mergePastedHtml(html: string): string {
  const container = document.createElement('div')
  container.innerHTML = cleanPastedHtml(html)
  container.querySelectorAll('[style]').forEach(el => el.removeAttribute('style'))
  return container.innerHTML
}

async function applyPasteVariant(kind: PasteVariant) {
  const e = editor.value
  if (!e) return
  const items = pasteClipboardItems.value ?? (await readClipboardItems())
  if (!items) return
  e.commands.focus()
  if (kind === 'image') {
    const blob = await pasteItemBlob(items)
    if (!blob) {
      ElMessage.info('剪贴板中没有图片')
      return
    }
    const ext = blob.type.split('/')[1] || 'png'
    const url = await uploadImageFile(new File([blob], `pasted.${ext}`, { type: blob.type }))
    if (url) await insertImageAt(url)
    return
  }
  const html = await pasteItemHtml(items)
  const text = await pasteItemText(items)
  if (kind !== 'text' && html) {
    const cleaned = kind === 'merge' ? mergePastedHtml(html) : cleanPastedHtml(html)
    // 与 Ctrl+V 同等待遇：记录负载供粘贴选项胶囊切换（保留/仅文本）
    const from = e.state.selection.from
    e.commands.insertContent(cleaned)
    window.setTimeout(() => {
      const to = e.state.selection.to
      const coords = e.view.coordsAtPos(Math.min(to, e.state.doc.content.size))
      pasteChoice.value = { from, to, applied: 'html', html, text, x: Math.max(8, coords.left), y: coords.bottom + 6 }
    }, 0)
    return
  }
  if (text) e.commands.insertContent(plainTextToHtml(text))
  else ElMessage.info('剪贴板为空')
}

function onPasteMenuCommand(command: string) {
  if (command === 'selective') {
    selectivePasteVisible.value = true
    return
  }
  void applyPasteVariant(command as PasteVariant)
}

function confirmSelectivePaste() {
  selectivePasteVisible.value = false
  void applyPasteVariant(selectivePasteKind.value)
}
function selectAllDoc() {
  editor.value?.chain().focus().selectAll().run()
}

// ===== 选择大按钮下拉（开始页签）：相似格式选择 / 全选标题 / 全选表格 =====
function onSelectMenuCommand(command: string) {
  if (command === 'similar') selectSimilarFormatting()
  else if (command === 'headings') selectAllHeadings()
  else if (command === 'table') selectWholeTable()
}

/** 相似格式选择：以光标处字符为基准（折叠时取光标前一字符），选中全文与其
 *  字符格式一致的文本。格式一致 = marks 集合相同 且 所在块的字体属性
 *  （fontFamily/fontSize/fontWeight/color，govBlockFontStyle 组）相同。
 *  PM 选区连续：匹配散布时选中首处至末处的连续范围（提示条数，见高亮判断）。
 */
function selectSimilarFormatting() {
  const e = editor.value
  if (!e) return
  const { state } = e
  const { from, empty } = state.selection
  const docSize = state.doc.content.size
  const basePos = empty ? Math.max(0, Math.min(from - 1, docSize)) : Math.min(from, docSize)
  const $base = state.doc.resolve(basePos)
  const markSignature = (marks: readonly ProseMirrorMark[]) =>
    marks
      .map(m => `${m.type.name}:${JSON.stringify(m.attrs)}`)
      .sort()
      .join('|')
  const baseMarks = markSignature($base.marks())
  // 字符格式还包含所在块的字体组属性（字体/字号/加粗/颜色作用于整段的语义）
  const fontAttrs = ['fontFamily', 'fontSize', 'fontWeight', 'color'] as const
  const blockSignature = (node: ProseMirrorNode | null) => JSON.stringify(fontAttrs.map(k => node?.attrs?.[k] ?? null))
  const baseBlock = $base.parent
  const base = baseMarks + '#' + blockSignature(baseBlock)
  let first = -1
  let last = -1
  let count = 0
  let runs = 0
  let prevEnd = -1
  state.doc.descendants((node, pos, parent) => {
    if (!node.isText || !node.text) return
    if (markSignature(node.marks) + '#' + blockSignature(parent) !== base) return
    count += 1
    if (first < 0) first = pos
    last = pos + node.nodeSize
    // 相邻匹配合并为同一段：段数>1 说明首末之间夹有其他格式
    if (pos > prevEnd) runs += 1
    prevEnd = pos + node.nodeSize
  })
  if (count === 0) {
    ElMessage.info('光标处没有可作为基准的文字格式')
    return
  }
  e.commands.setTextSelection({ from: first, to: last })
  e.commands.focus()
  if (count === 1) ElMessage.success('已选中 1 处相似格式文本')
  else ElMessage.success(`已选中 ${count} 处相似格式文本${runs > 1 ? `（分布在 ${runs} 段，已按首末连续选中）` : ''}`)
}

/** 全选标题：选中从第一个到最后一个标题节点的连续范围（PM 选区连续；
 *  标题间夹有正文时一并落在选区内，提示条数供确认）。 */
function selectAllHeadings() {
  const e = editor.value
  if (!e) return
  const { state } = e
  let first = -1
  let last = -1
  let count = 0
  state.doc.descendants((node, pos) => {
    if (node.type.name !== 'heading') return
    count += 1
    if (first < 0) first = pos
    last = pos + node.nodeSize
  })
  if (count === 0) {
    ElMessage.info('文档中没有标题')
    return
  }
  e.commands.setTextSelection({ from: first, to: last })
  e.commands.focus()
  ElMessage.success(count === 1 ? '已选中唯一的标题' : `已选中 ${count} 个标题（首至末连续范围）`)
}

/** 全选表格：选中光标所在逻辑表——复用右键菜单同名命令（表格命令区实现，
 *  跨页续表链整链覆盖）。 */

// ===== 插入日期时间（公文落款）=====
const dateTimeSamples = computed<Record<'cn-date' | 'iso-date' | 'cn-datetime', string>>(() => {
  const now = new Date()
  const pad = (n: number) => String(n).padStart(2, '0')
  const cn = `${now.getFullYear()}年${now.getMonth() + 1}月${now.getDate()}日`
  return {
    'cn-date': cn,
    'iso-date': `${now.getFullYear()}-${pad(now.getMonth() + 1)}-${pad(now.getDate())}`,
    'cn-datetime': `${cn} ${pad(now.getHours())}:${pad(now.getMinutes())}`,
  }
})
function insertDateTimeKind(kind: 'cn-date' | 'iso-date' | 'cn-datetime') {
  const text = dateTimeSamples.value[kind]
  if (text) editor.value?.chain().focus().insertContent(text).run()
}

// ===== 页边距预设（页面页签大按钮下拉；档位口径对齐 WPS/Word「页边距」面板）=====
const activeMarginPreset = computed<MarginPresetKey | null>(() => {
  const m = activeSectionGeometry.value.margins
  if (!m) return null
  for (const [key, preset] of Object.entries(MARGIN_PRESETS) as Array<[MarginPresetKey, (typeof MARGIN_PRESETS)[MarginPresetKey]]>) {
    const v = preset.value
    if (m.top === v.top && m.right === v.right && m.bottom === v.bottom && m.left === v.left) return key
  }
  return null
})
function onMarginCommand(command: string) {
  if (command in MARGIN_PRESETS) {
    // 预设写入当前节几何（导入文档逐节还原，编辑所在节即改所在节版面）
    updateSectionGeometry({ margins: { ...MARGIN_PRESETS[command as MarginPresetKey].value } })
  }
}

// ===== 页面页签：纸张大小/方向、分栏、文字方向、背景、水印（WPS 版式组）=====
// 纸张预设唯一源在 pageLayout.ts（打印/导入归一化共用同一份）

function onOrientationCommand(command: string) {
  if (command === 'portrait' || command === 'landscape') {
    updateSectionGeometry({ orientation: command })
  }
}
function onPaperSizeCommand(size: string) {
  const preset = PAPER_SIZE_PRESETS.find(item => item.size === size)
  if (!preset) return
  updateSectionGeometry({ size: preset.size, widthMm: preset.widthMm, heightMm: preset.heightMm })
}
function onColumnsCommand(count: number) {
  updateSectionGeometry({ columns: count })
}
function onTextDirectionCommand(command: string) {
  if (command === 'horizontal' || command === 'vertical') {
    updateSectionGeometry({ textDirection: command })
  }
}
function onBackgroundCommand(color: string) {
  updateSectionGeometry({ background: color })
}

// 页边距数值框（cm，precision=2 固定两位小数）：mm↔cm 换算。
// 提交挂 @update:model-value 而非 @change：type=number 下原生 change 在 Enter /
// 粘贴 / 非法中间态时经常不触发，输入值会在失焦时被组件打回旧值（两位小数丢失）；
// update:model-value 由组件内部同步发出，每次合法值都会到达（值域 0~55.8 内，
// 挂载时不会触发回写，无 25.4mm 被规范化抹平的问题）。
function updateMarginCm(side: 'top' | 'right' | 'bottom' | 'left', cm: number | null | undefined) {
  if (cm === null || cm === undefined || Number.isNaN(cm) || cm < 0) return
  updateSectionGeometry({ margins: { ...activeSectionGeometry.value.margins, [side]: Math.round(cm * 100) / 10 } })
}

// 水印开关：系统默认水印（登录名+日期）的显示/隐藏，本地记忆
const { watermarkVisible, setWatermarkVisible } = useEditorWatermark()
function onWatermarkCommand(command: string) {
  setWatermarkVisible(command !== 'hide')
}

// ===== 文档统计（审阅页签字数统计弹层；口径与状态栏一致：去空白字数 + 文本块段落）=====
const docStatsOpen = ref(false)
const docStats = computed(() => {
  void tick.value
  const doc = editor.value?.state.doc
  if (!doc) return { chars: 0, paragraphs: 0 }
  let chars = 0
  let paragraphs = 0
  // 正文被分页节点（PaginationPage）包裹：descendants 全树下沉才能拿到文本块；口径与状态栏一致（去空白）
  doc.descendants(node => {
    if (node.isText && node.text) chars += node.text.replace(/\s/g, '').length
    else if (node.isLeaf && node.isInline) chars += 1
    if (node.isTextblock) paragraphs += 1
  })
  return { chars, paragraphs }
})

// ===== 格式校验（审阅页签；基准=当前所选模板 style_rules，内置/自定义同链路）=====
const formatCheckOpen = ref(false)
const formatCheckIssues = ref<FormatCheckIssue[]>([])
const formatCheckProfile = ref<GovStructureProfile>('gov')
/** 弹层开合唯一入口（按钮点击与点击外部关闭都经 el-popover 的 update:visible
 *  到达这里）：打开即自动重跑校验，清单始终按当前文档与所选模板即时生成。
 *  未显式选择排版模板时不打开，提示并引导到右侧「格式排版」面板选择。 */
function setFormatCheckOpen(open: boolean) {
  if (open && !props.formatTemplateSelected) {
    ElMessage.warning('未选择排版模板，请先在右侧「格式排版」面板选择')
    emit('open-right-panel', 'props')
    return
  }
  formatCheckOpen.value = open
  if (open) refreshFormatCheck()
}
// 弹层保持打开期间模板规则变化（右侧重选模板/改档位后一键排版）：自动重跑
watch(
  () => props.formatTemplateRules,
  () => {
    if (formatCheckOpen.value) refreshFormatCheck()
  },
)
function refreshFormatCheck() {
  const e = editor.value
  if (!e) return
  const rules = activeFormatRules.value
  formatCheckProfile.value = structureProfileOf(rules)
  // 页边距取当前节几何；纯协同平文（无页面几何）时缺省不比页边距
  formatCheckIssues.value = runFormatCheck(e.view.dom as HTMLElement, rules, { margins: activeSectionGeometry.value?.margins })
}
function locateFormatIssue(issue: FormatCheckIssue) {
  let el = issue.el
  // 锚点可能因面板打开期间的重绘/重排失联：优先按块序号重新识别拿新鲜元素；
  // 序号对不上（清单已变化）时退回「重新校验 + 按 key 匹配」，仍无则提示已失效
  if (!el || !el.isConnected) {
    const e = editor.value
    if (e) {
      const profile = structureProfileOf(activeFormatRules.value)
      const fresh = recognizeGovComponents(e.view.dom as HTMLElement, profile)
      el = (typeof issue.blockIndex === 'number' ? fresh.find(j => j.index === issue.blockIndex) : null)?.el ?? null
    }
  }
  if (!el || !el.isConnected) {
    refreshFormatCheck()
    el = formatCheckIssues.value.find(i => i.key === issue.key)?.el ?? null
  }
  if (!el || !el.isConnected) {
    ElMessage.info('该问题对应的段落已不存在，清单已重新校验')
    refreshFormatCheck()
    return
  }
  el.scrollIntoView({ behavior: 'smooth', block: 'center' })
  // 闪烁：点击/滚动会让 ProseMirror 重绘替换节点（类随旧节点丢失）——
  // 按「块文本」周期性重找节点补挂高亮类，直至总时长结束
  const text = (el.textContent || '').trim()
  const paint = () => {
    const pmDom = editor.value?.view.dom
    if (!pmDom) return
    const node = Array.from(pmDom.querySelectorAll('p, h1, h2, h3, h4, h5')).find(n => (n.textContent || '').trim() === text)
    if (node) node.classList.add('format-check-flash')
  }
  paint()
  const repaint = window.setInterval(paint, 200)
  window.setTimeout(() => {
    window.clearInterval(repaint)
    editor.value?.view.dom.querySelectorAll('.format-check-flash').forEach(n => n.classList.remove('format-check-flash'))
  }, 1700)
}

// ===== 字号步进（A⁺/A⁻）：在预设档位间移动 =====
function stepFontSize(direction: 1 | -1) {
  const values = FONT_SIZES.map(s => s.value)
  const current = values.indexOf(activeFontSize.value)
  // 当前值不在预设里（如外部设置的自定义字号）时，从三号(16pt)附近起算
  const index = current >= 0 ? current : values.indexOf('16pt')
  const next = Math.min(values.length - 1, Math.max(0, (index < 0 ? 2 : index) + direction))
  const value = values[next]
  if (value && value !== activeFontSize.value) setFontSize(value)
}

// ===== 上标/下标 =====
const isSup = computed(() => Boolean(editor.value?.isActive('govSuperscript')))
const isSub = computed(() => Boolean(editor.value?.isActive('govSubscript')))
function toggleSup() {
  editor.value?.chain().focus().toggleMark('govSuperscript').run()
}
function toggleSub() {
  editor.value?.chain().focus().toggleMark('govSubscript').run()
}

// ===== 常用符号面板 =====
function insertSymbol(symbol: string) {
  editor.value?.chain().focus().insertContent(symbol).run()
}

// ===== 字体/段落详细设置弹窗（分组右下角启动器，确定/取消模式，对标 WPS）=====
const fontDialogRef = ref<InstanceType<typeof FontDialog> | null>(null)
const paraDialogRef = ref<InstanceType<typeof ParaDialog> | null>(null)
const fontDialogVisible = ref(false)
const paraDialogVisible = ref(false)

function openFontDialog() {
  const e = editor.value
  if (!e) return
  // 光标/选区未落在文本块（段落/标题等）时不打开
  if (!e.state.selection.$from.parent.isTextblock) {
    ElMessage.warning('请先将光标置于文字中或选中文字')
    return
  }
  // 选区失效（DOM selection 不在编辑器，如刚操作过工具栏）时
  // activeFontFamily/Size 为空，回填会显示「请选择」、预览退回系统
  // 默认字体——先取 DOM 选区元素，取不到再从编辑器 state 光标处解析。
  let el = getSelectionStyleElement()
  if (!el) {
    try {
      const node = e.view.domAtPos(e.state.selection.from).node
      el = node.nodeType === 1 ? (node as HTMLElement) : node.parentElement
    } catch {
      el = null
    }
  }
  const fallbackFamily = el ? normalizeFontFamilyForSelect(getComputedStyle(el).fontFamily) : ''
  const fallbackSize = el ? normalizeFontSizeForSelect(getComputedStyle(el).fontSize) : ''
  fontDialogRef.value?.open({
    family: activeFontFamily.value || fallbackFamily,
    size: activeFontSize.value || fallbackSize,
    bold: isBold.value,
    italic: isItalic.value,
    underline: isUnderline.value,
    strike: isStrike.value,
    sup: isSup.value,
    sub: isSub.value,
    color: activeColor.value,
    highlight: activeHighlight.value,
  })
}
function applyFontDialog(f: FontDialogDraft) {
  const chain = editor.value?.chain().focus()
  if (!chain) return
  // 字体/字号走 textStyle mark 一次性写入（当前版本扩展不提供
  // setFontFamily/setFontSize 链式命令，调用会抛异常导致弹窗卡死）
  const styleAttrs: Record<string, unknown> = {}
  if (f.family) styleAttrs.fontFamily = f.family
  if (f.size) styleAttrs.fontSize = f.size
  if (Object.keys(styleAttrs).length) chain.setMark('textStyle', styleAttrs)
  // 形态开关按草稿与当前态差异切换
  if (f.bold !== isBold.value) chain.toggleBold()
  if (f.italic !== isItalic.value) chain.toggleItalic()
  if (f.underline !== isUnderline.value) chain.toggleUnderline()
  if (f.strike !== isStrike.value) chain.toggleStrike()
  if (f.sup !== isSup.value) chain.toggleMark('govSuperscript')
  if (f.sub !== isSub.value) chain.toggleMark('govSubscript')
  // 颜色/背景色：草稿空 = 自动（清除），非空 = 设置/切换
  if (f.color) chain.setColor(f.color)
  else if (activeColor.value) chain.unsetColor()
  if (f.highlight) chain.setHighlight({ color: f.highlight })
  else if (activeHighlight.value) chain.unsetHighlight()
  chain.run()
}
function openParaDialog() {
  const e = editor.value
  if (!e) return
  // 选区含任一段落即放行。此前用 isActive('paragraph')：tiptap isNodeActive
  // 对非空选区要求段落覆盖 ≥ 全选区范围，框选跨段（中间夹标题/表格等非段落
  // 块）时被误判 false，弹「请先将光标置于段落中」——段落右下角箭头打不开。
  const selection = e.state.selection
  let hasParagraph = false
  e.state.doc.nodesBetween(selection.from, selection.to, node => {
    if (node.type.name === 'paragraph') {
      hasParagraph = true
      return false
    }
    return true
  })
  if (!hasParagraph) {
    ElMessage.warning('请先将光标置于段落中或选中段落')
    return
  }
  const attrs = e.getAttributes('paragraph') as Record<string, unknown> | undefined
  // 无显式属性时回退计算样式：正文默认首行缩进 2 字符是 CSS 级默认
  // （.gov-tiptap-content p { text-indent: 2em }），attrs 里不存在，
  // 只读 attrs 会把「生效中」的缩进/间距显示成 0。
  let computed = { indentChar: 0, beforeChar: 0, afterChar: 0, leftChar: 0, rightChar: 0, lineHeight: '', fontPx: 16 }
  try {
    const node = e.view.domAtPos(e.state.selection.from).node
    const element = node.nodeType === 1 ? (node as HTMLElement) : node.parentElement
    const p = element?.closest('p')
    if (p) {
      const cs = getComputedStyle(p)
      const fontPx = parseFloat(cs.fontSize) || 16
      const indentPx = parseFloat(cs.textIndent) || 0
      computed = {
        indentChar: Math.round((indentPx / fontPx) * 10) / 10,
        beforeChar: Math.round(((parseFloat(cs.marginTop) || 0) / fontPx) * 10) / 10,
        afterChar: Math.round(((parseFloat(cs.marginBottom) || 0) / fontPx) * 10) / 10,
        leftChar: Math.round(((parseFloat(cs.marginLeft) || 0) / fontPx) * 10) / 10,
        rightChar: Math.round(((parseFloat(cs.marginRight) || 0) / fontPx) * 10) / 10,
        // 行距同样回退：选区失效时 activeLineHeight 为空（px→pt 归一到档位）
        lineHeight: normalizeLineHeightForSelect(cs.lineHeight),
        fontPx,
      }
    }
  } catch {
    /* 取不到 DOM 时按 0 处理 */
  }
  // 当前块大纲级别（body/h1-h5）：段落对话框「大纲级别」下拉回显
  let selOutline = 'body'
  try {
    const nd = e.view.domAtPos(e.state.selection.from).node
    const element = nd.nodeType === 1 ? (nd as HTMLElement) : nd.parentElement
    const block = element?.closest('h1,h2,h3,h4,h5,p')
    if (block && block.tagName !== 'P') selOutline = block.tagName.toLowerCase()
  } catch {
    /* 取不到块按正文处理 */
  }
  paraDialogRef.value?.open({
    attrs,
    computed,
    selAlign: selAlign.value || 'left',
    selOutline,
    activeLineHeight: activeLineHeight.value,
  })
}
function applyParaDialog(patch: ParaDialogPatch) {
  const editorInstance = editor.value
  if (!editorInstance) return
  const chain = editorInstance.chain().focus().setTextAlign(patch.align).setLineHeight(patch.lineHeight)
  // 大纲级别：正文文本=段落；h1-h5=标题（间距等段落属性随节点保留）
  if (patch.outlineLevel === 'body') chain.setParagraph()
  else if (/^h[1-5]$/.test(patch.outlineLevel)) chain.setHeading({ level: Number(patch.outlineLevel.slice(1)) as 1 | 2 | 3 | 4 | 5 })
  chain.updateAttributes('paragraph', patch.attrs).run()
}

// ── 多级列表（公文式 一、（一）、1.、（1））：顶层 ol 挂 govMl 类，编号是
// CSS 渲染层（::before 计数器），结构仍为真列表——Tab 调层级、docx 导出
// 写 Word 多级编号（numbering.xml 四层 lvlText），导出后依然是列表对象 ──
const activeGovMl = computed(() => {
  void tick.value
  const e = editor.value
  const s = e?.state.selection
  if (!e || !s) return false
  let hasMl = false
  for (let depth = s.$from.depth; depth > 0; depth -= 1) {
    const node = s.$from.node(depth)
    if (node.type.name === 'bulletList' || node.type.name === 'orderedList') {
      hasMl = node.attrs.govMl === true
      break
    }
  }
  return hasMl
})
/** 光标所在列表的顶层列表节点（govMl 挂顶层，嵌套子层经 CSS 后代选择器继承样式） */
function topLevelListNode() {
  const e = editor.value
  const s = e?.state.selection
  if (!e || !s) return null
  let top = -1
  for (let depth = s.$from.depth; depth > 0; depth -= 1) {
    const name = s.$from.node(depth).type.name
    if (name === 'bulletList' || name === 'orderedList') top = depth
  }
  return top > 0 ? { pos: s.$from.before(top), node: s.$from.node(top) } : null
}
function toggleGovMl() {
  const e = editor.value
  const top = topLevelListNode()
  if (!e || !top || !canEditDoc.value) return
  const govMl = top.node.attrs.govMl !== true
  const tr = e.state.tr.setNodeMarkup(top.pos, null, { ...top.node.attrs, govMl, listStyleType: null })
  e.view.dispatch(tr)
  e.view.focus()
}

function onFontSize(v: string) {
  // allow-create 键入任意值：纯数字/带单位均可，缺省按 pt；范围 1~1638（Word 同款上限）
  const raw = String(v || '').trim()
  const m = raw.match(/^(\d+(?:\.\d+)?)\s*(pt|px)?$/i)
  if (m) {
    const n = Number.parseFloat(m[1])
    if (n < 1 || n > 1638) {
      ElMessage.warning('字号请在 1 ~ 1638 之间')
      return
    }
    const unit = (m[2] || 'pt').toLowerCase()
    setFontSize(`${n}${unit}`)
    return
  }
  setFontSize(v)
}
function onLineHeight(v: string) {
  setLineHeight(v)
}
function onHeading(v: string) {
  if (v === '正文') {
    setParagraph()
    return
  }
  const target = HEADINGS.find(h => h.name === v)
  if (target) setHeading(Number(target.value.slice(1)) as HeadingLevel)
}
/** 导出/复制/打印用：把 h2-h5 自动编号拼进文本（移植 headingNumbering）。
 *  编号格式与正文 CSS/大纲同一份推导（numberingConfigFromRules），模板选
 *  「无编号」时导出同样不带编号。 */
function getNumberedHtml() {
  const html = getHtml()
  if (typeof document === 'undefined') return html
  const container = document.createElement('div')
  container.innerHTML = html
  const numbering = computeHeadingNumbering(container, props.numberingMode, numberingConfigFromRules(props.formatTemplateRules as FormatStyleRules | undefined))
  numbering.forEach(({ num }, el) => {
    if (num) el.textContent = num + (el.textContent || '')
  })
  return container.innerHTML
}
function toggleFindReplace() {
  // Ctrl+H 语义：面板未开 → 带替换行打开；已开 → 切换替换行显隐
  if (!fr.isActive.value) {
    fr.showReplace.value = true
    fr.toggle()
  } else {
    fr.showReplace.value = !fr.showReplace.value
  }
}
/** Ctrl+F：复用同一面板仅显示查找行（WPS 同构；再按在替换态时切回查找态） */
function openFindOnly() {
  if (!fr.isActive.value) {
    fr.showReplace.value = false
    fr.toggle()
  } else if (fr.showReplace.value) {
    fr.showReplace.value = false
  }
}
function onFrSearch() {
  fr.performSearch(editor.value)
  fr.highlightMatches(editor.value, rootEl.value)
}
function onFrNavigate(d: 'prev' | 'next') {
  fr.navigateMatch(editor.value, d)
  fr.highlightMatches(editor.value, rootEl.value)
  fr.scrollToCurrentHighlight(rootEl.value)
}
function onFrReplace() {
  fr.replaceCurrent(editor.value)
  fr.highlightMatches(editor.value, rootEl.value)
}
function onFrReplaceAll() {
  fr.replaceAll(editor.value)
  fr.highlightMatches(editor.value, rootEl.value)
}
/** 字体相关 CSS 属性（一键排版下放到表格单元格时按属性合并，
 *  不动单元格的背景色/边框等用户装饰；清除排版时也只剔除这些） */
const FONT_STYLE_PROPS = ['font-family', 'font-size', 'font-weight', 'line-height']

/** 把 incoming 中的字体声明合入 existing：剔除 existing 里的字体属性后拼接。
 *  incoming 为空串时即「只剔除字体属性」（清除排版用）。 */
function mergeFontStyle(existing: string | null, incoming: string): string {
  const kept = (existing || '')
    .split(';')
    .map(s => s.trim())
    .filter(Boolean)
    .filter(decl => {
      const prop = decl.split(':')[0]?.trim().toLowerCase()
      return !FONT_STYLE_PROPS.includes(prop)
    })
  const added = incoming
    .split(';')
    .map(s => s.trim())
    .filter(Boolean)
  return [...kept, ...added].join('; ')
}

/** 当前生效的排版模板规则：页面传入（所选模板/页面默认）> GB/T 9704 兜底；
 *  一键排版与格式校验共用此单一来源 */
const activeFormatRules = computed<FormatStyleRules>(() => (props.formatTemplateRules as FormatStyleRules | undefined) || (props.defaultFormatRules as FormatStyleRules | undefined) || GBT9704_DEFAULT_RULES)

/** 成分改判表：按块文本指纹锚定的手动成分指定。一键排版时优先于自动判定。
 *  块序号会随增删段落漂移（按序号索引会把改判套到错误块上），故以规范化
 *  文本前缀为锚，原序号仅作同名块消歧并在每次命中后重锚定；
 *  外部换稿（modelValue/setHtml）时清空。改判入口在格式排版面板。 */
interface RoleOverrideEntry {
  fp: string
  index: number
  role: GovComponentRole
}
const formatRoleOverrides = ref<RoleOverrideEntry[]>([])

/** 块文本指纹：规范化空白后的前缀。识别只读文本，锚不含样式信息 */
function blockTextFingerprint(el: Element): string {
  return (el.textContent || '').replace(/\s+/g, '').slice(0, 120)
}

/** 取块的手动改判（有则应用）：同文重名块取距原序号最近者，命中后重锚定 */
function takeRoleOverride(j: { index: number; el: Element }): GovComponentRole | undefined {
  const list = formatRoleOverrides.value
  if (!list.length) return undefined
  const fp = blockTextFingerprint(j.el)
  let best: RoleOverrideEntry | null = null
  for (const o of list) {
    if (o.fp !== fp) continue
    if (!best || Math.abs(o.index - j.index) < Math.abs(best.index - j.index)) best = o
  }
  if (!best) return undefined
  best.index = j.index
  return best.role
}

/** 识别当前文档的成分分布（格式排版面板「成分识别与改判」列表数据源） */
function getStructurePreview() {
  const e = editor.value
  if (!e) return []
  const profile = structureProfileOf(activeFormatRules.value)
  return recognizeGovComponents(e.view.dom as HTMLElement, profile).map(j => ({
    index: j.index,
    text: (j.el.textContent || '').replace(/\s+/g, ' ').trim().slice(0, 24),
    role: j.role,
    confidence: j.confidence,
  }))
}

/** 面板改判：记录覆盖并立即按成分重排（改判后样式/标题级别同步生效）。
 *  index 为面板识别列表的当前序号——按序号定位到块后立刻换算成文本指纹存表。 */
function reassignComponent(index: number, role: GovComponentRole | 'auto') {
  const e = editor.value
  const judged = e ? recognizeGovComponents(e.view.dom as HTMLElement, structureProfileOf(activeFormatRules.value)) : []
  const hit = judged.find(j => j.index === index)
  if (hit) {
    const fp = blockTextFingerprint(hit.el)
    formatRoleOverrides.value = formatRoleOverrides.value.filter(o => o.fp !== fp)
    if (role !== 'auto') formatRoleOverrides.value.push({ fp, index, role })
  }
  applyFormatTemplate()
}

/** 采样各成分档位代表块的实际样式（面板「识别文本块」用）。面板此前显示的
 *  是所选模板/文体组默认规则（即"将应用的样式"），与文档内容的真实字体
 *  字号脱节——识别时把每档首个代表块的样式写回面板规则，保证「所见即规则」，
 *  保存模板/一键排版不再悄悄改变文档字号。
 *  取值顺序：优先读节点内联样式（工具栏/一键排版写入的作者值，如
 *  font-size: 22pt / line-height: 28pt / text-indent: 2em）——与工具栏回显
 *  同源同单位，不经 computed 反推、不受根级 zoom 污染；无内联的属性再退
 *  computed 反推（导入文档未物化样式的块），反推的 px 须先除掉根级 zoom。 */
function getElementStylesFromContent(): FormatStyleRules {
  const out: Record<string, ElementStyle> = {}
  const e = editor.value
  if (!e) return out as FormatStyleRules
  const container = e.view.dom as HTMLElement
  const hasText = (el: HTMLElement) => !!el.textContent?.trim()
  // 每档取首个代表块：h1-h5 按标签；正文跳过角色段/列表表格内/跨页续段；
  // 列表与表格取其内部首个文本块（档位只有字体/字号/行高）
  const pick = (selector: string, filter?: (el: HTMLElement) => boolean): HTMLElement | null => {
    for (const el of Array.from(container.querySelectorAll<HTMLElement>(selector))) {
      if (!filter || filter(el)) return el
    }
    return null
  }
  const notInListTable = (el: HTMLElement) => !el.closest('li, table')
  // 角色优先：导入文档常见“标题是普通段落”（无 h1-h5 标签），识别器判定的
  // title/headingN 块按成分归入对应档位采样，否则文档标题/各级标题采样不到、
  // 面板回落模板默认值。仅取各档位主角色（主送/落款等次角色不定义档位样式）；
  // 无判定块的档位退回按标签挑选。
  const judgedReps: Record<string, HTMLElement> = {}
  try {
    const PRIMARY_ROLE_SEC: Record<string, string> = { title: 'h1', heading1: 'h2', heading2: 'h3', heading3: 'h4', heading4: 'h5', body: 'p' }
    for (const j of recognizeGovComponents(container, structureProfileOf(activeFormatRules.value))) {
      const sec = PRIMARY_ROLE_SEC[j.role]
      if (sec && !judgedReps[sec] && hasText(j.el as HTMLElement)) judgedReps[sec] = j.el as HTMLElement
    }
  } catch {
    /* 识别引擎异常时退回按标签挑选 */
  }
  const reps: Record<string, HTMLElement | null> = {
    h1: judgedReps.h1 || pick('h1', hasText),
    h2: judgedReps.h2 || pick('h2', hasText),
    h3: judgedReps.h3 || pick('h3', hasText),
    h4: judgedReps.h4 || pick('h4', hasText),
    h5: judgedReps.h5 || pick('h5', hasText),
    p: judgedReps.p || pick('p', el => hasText(el) && !el.getAttribute('data-gov-role') && notInListTable(el) && el.getAttribute('data-pagination-continuation') !== 'true'),
    li: pick('li p', hasText) || pick('li', hasText),
    table: pick('td p', hasText) || pick('td, th', hasText),
  }
  // 注意：实测（Chrome 130+）根级 zoom 不改变 getComputedStyle 的逻辑 px
  // （29.33px=22pt 实测），pt 换算无需抵消 zoom；行高/缩进的「倍数」换算
  // 分子分母同倍相抵，天然不受影响。内联作者值同样是逻辑值。
  const ptFromPx = (px: number) => String(Math.round((px / PT_TO_PX) * 100) / 100)
  /** 内联作者值（pt/px）→ 逻辑 px（em 换算用） */
  const authoredPx = (raw: string): number => {
    const pt = /([\d.]+)pt/.exec(raw)
    if (pt) return parseFloat(pt[1]) * PT_TO_PX
    const px = /([\d.]+)px/.exec(raw)
    return px ? parseFloat(px[1]) : 0
  }
  /** 行距归一：优先命中档位（固定值 28pt 等），其余按块字号折算成无单位倍数
   *  （两位小数，如 23.76pt@12pt → 1.98）——面板/工具栏/段落对话框三处同值 */
  const lhPresetOrRatio = (lhRaw: string, blockFontPt: number): string => {
    const v = String(lhRaw || '')
      .trim()
      .toLowerCase()
    if (!v) return ''
    if (v === 'normal') return 'normal'
    if (/^\d+(\.\d+)?$/.test(v)) {
      const preset = LINE_HEIGHTS.find(l => l.value === v)
      return preset ? preset.value : v
    }
    const px = /(-?[\d.]+)px$/.exec(v)
    const pt = /(-?[\d.]+)pt$/.exec(v)
    const ptValue = pt ? parseFloat(pt[1]) : px ? parseFloat(px[1]) / PT_TO_PX : NaN
    if (!Number.isFinite(ptValue)) return v
    const ptStr = `${Math.round(ptValue * 100) / 100}pt`
    const preset = LINE_HEIGHTS.find(l => l.value === ptStr)?.value
    if (preset) return preset
    const ratio = blockFontPt > 0 ? Math.round((ptValue / blockFontPt) * 100) / 100 : 0
    return ratio > 0 ? String(ratio) : v
  }
  /** 块内首个「直接含非空文本」的后代元素（字符格式真实宿主）；无则返回块元素 */
  const findTextHost = (root: HTMLElement): HTMLElement => {
    for (const child of Array.from(root.children)) {
      const hasDirectText = Array.from(child.childNodes).some(n => n.nodeType === 3 && n.textContent && n.textContent.trim())
      if (hasDirectText) return child as HTMLElement
      const deep = findTextHost(child as HTMLElement)
      if (deep !== child) return deep
    }
    return root
  }
  for (const [key, el] of Object.entries(reps)) {
    if (!el) continue
    const cs = getComputedStyle(el)
    const inline = el.style
    // 字符属性（字体/字号/加粗）下钻到首个直接含文本的元素：导入 DOCX 的
    // 字体字号常在块内 span/strong 上（块元素自身是另一字号），工具栏回显
    // 读的也是字符格式——取样必须同源，否则面板与工具栏必然对不上。
    const charEl = findTextHost(el)
    const charInline = charEl === el ? inline : charEl.style
    const charComputed = charEl === el ? cs : getComputedStyle(charEl)
    const sec: ElementStyle = {}
    // ── 内联作者值优先（与工具栏回显一致） ──
    if (charInline.fontFamily) {
      sec.fontFamily = normalizeFontFamilyForSelect(charInline.fontFamily) || charInline.fontFamily.replace(/^["']+|["']+$/g, '').trim()
    }
    if (charInline.fontSize) {
      const px = /([\d.]+)px/.exec(charInline.fontSize)
      sec.fontSize = px ? ptFromPx(parseFloat(px[1])) : charInline.fontSize.replace(/pt$/i, '')
    }
    if (inline.lineHeight) {
      // 作者值优先：块元素内联行高（1.98 / 28pt 等）原样或归一档位，
      // 与段落属性/工具栏/段落对话框同一来源，三处同值
      const blockFontPt = (authoredPx(inline.fontSize) || parseFloat(cs.fontSize) || 16) / PT_TO_PX
      sec.lineHeight = lhPresetOrRatio(inline.lineHeight, blockFontPt)
    } else if (charInline.lineHeight) {
      const blockFontPt = (authoredPx(charInline.fontSize) || parseFloat(charComputed.fontSize) || 16) / PT_TO_PX
      sec.lineHeight = lhPresetOrRatio(charInline.lineHeight, blockFontPt)
    }
    if (inline.textIndent) {
      // 缩进一律折算成字符（em，按块自身字号）：用户要求缩进优先字符单位，
      // pt/px 作者值都换算 em，接近整数字符取整，其余保留 1 位小数
      const px = /(-?[\d.]+)px/.exec(inline.textIndent)
      const pt = /(-?[\d.]+)pt/.exec(inline.textIndent)
      const valPx = px ? parseFloat(px[1]) : pt ? parseFloat(pt[1]) * PT_TO_PX : NaN
      const nearZero = (Number.isFinite(valPx) && Math.abs(valPx) <= 0.5) || /(^[\s]*0(\.\d+)?(pt|px|em)?[\s]*$)/.test(inline.textIndent)
      if (nearZero) {
        // 顶格：显式写 0（面板显示「无」），避免合并继承基准规则的 2em
        sec.textIndent = '0'
      } else if (Number.isFinite(valPx)) {
        const fontPx = authoredPx(inline.fontSize) || parseFloat(cs.fontSize) || 16
        const em = valPx / fontPx
        sec.textIndent = Math.abs(em - Math.round(em)) < 0.15 ? `${Math.round(em)}em` : `${Math.round(em * 10) / 10}em`
      } else {
        sec.textIndent = inline.textIndent
      }
    }
    if (inline.textAlign && ['left', 'center', 'right', 'justify'].includes(inline.textAlign)) sec.textAlign = inline.textAlign
    if (parseInt(inline.fontWeight, 10) >= 600 || parseInt(charInline.fontWeight, 10) >= 600) sec.fontWeight = 'bold'
    // ── computed 反推兜底 ──
    if (!sec.fontFamily) {
      // 字体：计算样式栈优先映射回面板字体栈（显示中文名、排版写出同源栈值），
      // 未收录字体退回工具栏标准名。候选按 token 长度降序——「长城小标宋体A」
      // 栈内也含「宋体」，短 token 先命中会误配
      const famRaw = charComputed.fontFamily.toLowerCase()
      const panelFont = FONT_OPTIONS.map(o => ({ o, token: o.value.split(',')[0].replace(/['"]/g, '').trim().toLowerCase() }))
        .filter(({ token }) => token && famRaw.includes(token))
        .sort((a, b) => b.token.length - a.token.length)[0]?.o
      sec.fontFamily = panelFont ? panelFont.value : normalizeFontFamilyForSelect(charComputed.fontFamily) || ''
    }
    const sizePx = /([\d.]+)px/.exec(charComputed.fontSize)
    const sizeNum = sizePx ? parseFloat(sizePx[1]) : 0
    if (!sec.fontSize && sizePx && sizeNum > 0) sec.fontSize = ptFromPx(sizeNum)
    // 行高：按「行高/字号」倍数换算（同缩放相抵）：接近 0.5 步进写无单位倍数
    // （1.5 倍行距），否则写 pt 固定值
    if (!sec.lineHeight) {
      if (cs.lineHeight === 'normal') sec.lineHeight = 'normal'
      else {
        const lhPx = /([\d.]+)px/.exec(cs.lineHeight)
        if (lhPx && sizeNum > 0) {
          const blockFontPt = sizeNum / PT_TO_PX
          sec.lineHeight = lhPresetOrRatio(`${parseFloat(lhPx[1])}px`, blockFontPt)
        }
      }
    }
    if (!sec.textIndent) {
      const indentPx = /(-?[\d.]+)px/.exec(cs.textIndent)
      if (indentPx) {
        const px = parseFloat(indentPx[1])
        if (Math.abs(px) > 0.5) {
          const fontPx = sizeNum || 16
          const em = px / fontPx
          sec.textIndent = Math.abs(em - Math.round(em)) < 0.15 ? `${Math.round(em)}em` : `${Math.round(em * 10) / 10}em`
        }
      }
    }
    if (!sec.textAlign && ['left', 'center', 'right', 'justify'].includes(cs.textAlign)) sec.textAlign = cs.textAlign
    if (!sec.fontWeight && parseInt(cs.fontWeight, 10) >= 600) sec.fontWeight = 'bold'
    // 段前/段后（margin-top/bottom）：内联作者值优先（pt 原样），computed
    // 兜底折算 pt（逻辑 px，不受根级 zoom 影响）；近零写 0 与「无」档位一致
    for (const [propKey, cssKey] of [
      ['marginTop', 'margin-top'],
      ['marginBottom', 'margin-bottom'],
    ] as const) {
      if (sec[propKey]) continue
      // el.style 是 CSSStyleDeclaration：命名索引须转通用字典才能按下标取
      const inlineMargin = (inline as unknown as Record<string, string>)[cssKey]
      if (inlineMargin) {
        const pt = /(-?[\d.]+)pt/.exec(inlineMargin)
        const px = /(-?[\d.]+)px/.exec(inlineMargin)
        if (pt) sec[propKey] = `${Math.round(parseFloat(pt[1]) * 100) / 100}pt`
        else if (px) sec[propKey] = ptFromPx(parseFloat(px[1]))
        else sec[propKey] = inlineMargin
        continue
      }
      const marginPx = parseFloat(cs[cssKey === 'margin-top' ? 'marginTop' : 'marginBottom']) || 0
      if (Math.abs(marginPx) > 0.5) sec[propKey] = ptFromPx(marginPx)
      else sec[propKey] = '0'
    }
    if (Object.keys(sec).length) out[key] = sec
  }
  return out as FormatStyleRules
}

/** 一键排版（WPS 式按成分重排）：先经文稿结构识别引擎判定每块的成分
 *  （文件标题/四层序数小标题/主送机关/附件说明/落款/成文日期/正文），
 *  按成分取格式模板样式并升级标题级别（纯段落文档也能得到正确的
 *  h1-h5 层级，编号/大纲/导出随之正确）；规则档配置了自动编号时剥离
 *  手打序号防重复。未判定块（列表/表格/角色段）沿用原 tag 映射。
 *  字体/字号/段距等块级样式经 GovBlockFontStyle 全局属性落入 schema，
 *  随文档持久化；编号走 CSS 类矩阵（headingNumberingClasses），不写进内容。 */
function applyFormatTemplate() {
  const e = editor.value
  if (!e) return
  const rules = activeFormatRules.value
  const map = buildInlineStyleMap(rules)
  const html = e.getHTML()
  if (typeof document === 'undefined') return
  const container = document.createElement('div')
  container.innerHTML = html
  // ── 成分块：识别（按所选模板的文体分型）→ 升级标签 → 按成分套样式 ──
  const profile = structureProfileOf(rules)
  const judgedEls = new WeakSet<Element>()
  const judgments = recognizeGovComponents(container, profile)
  for (const j of judgments) {
    // 面板手动改判优先：按文本指纹匹配（序号随增删段落漂移，不可作键）
    const forced = takeRoleOverride(j)
    if (forced && forced !== j.role) {
      j.role = forced
      j.ruleKey = govRoleRuleKey(forced)
      j.ordinalPrefix = null
      j.stripRe = null
    }
    judgedEls.add(j.el)
    const style = expectedStyleForRole(j, rules)
    if (!style) continue
    const el = promoteBlockTag(j.el, j.ruleKey)
    judgedEls.add(el)
    // 规则档配置了自动编号时剥离手打序号（编号交 CSS 计数器，防「一、一、」重复）
    if (j.ordinalPrefix && j.stripRe) {
      const numbering = rules[j.ruleKey]?.numbering
      if (numbering && numbering !== 'none') stripLeadingOrdinal(el, j.stripRe)
    }
    const inline = styleToInlineAttr(style)
    if (inline) el.setAttribute('style', inline)
  }
  // 改判表瘦身：指纹已不命中任何候选块的条目（块被删除）随手清出
  if (formatRoleOverrides.value.length) {
    const seenFps = new Set(judgments.map(j => blockTextFingerprint(j.el)))
    formatRoleOverrides.value = formatRoleOverrides.value.filter(o => seenFps.has(o.fp))
  }
  // ── 未判定块（列表/表格/嵌套段落）：原 tag 映射 ──
  container.querySelectorAll('p,h1,h2,h3,h4,h5,li,ul,ol,table').forEach(el => {
    if (judgedEls.has(el)) return
    // 版头/版记角色段有专属样式，不参与一键排版
    if (el.tagName.toLowerCase() === 'p' && el.getAttribute('data-gov-role')) return
    const key = el.tagName.toLowerCase()
    // 列表项/单元格内的段落由 li 与表格规则管辖（表格字体下放单元格），
    // 不吃正文 p 规则——否则给正文加缩进会连带列表、表格整体缩进
    if (key === 'p' && el.closest('li, td, th')) return
    const inline = map[key]
    if (!inline) return
    if (key === 'table') {
      // resizable 模式的 TableView 手工构建表格 DOM、不渲染节点 style——
      // 表格模板样式下放到单元格（td/th 走标准 renderHTML，立即可见）；
      // 按属性合并，保留单元格背景色/边框等装饰
      el.querySelectorAll('td,th').forEach(cell => cell.setAttribute('style', mergeFontStyle(cell.getAttribute('style'), inline)))
      return
    }
    el.setAttribute('style', inline)
  })
  suppressTrack.value = true
  e.commands.setContent(container.innerHTML, true)
  suppressTrack.value = false
}

// ── 公文版头/版记要素（一键套红）──
const HEADER_ROLES = ['secret', 'urgent', 'org', 'docno', 'signer', 'redline']
const FOOTER_ROLES = ['copyto', 'blackline', 'printinfo']

function escapeGovText(value: string) {
  return String(value).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;')
}

// 删除既有角色段（重复套红时替换而非叠加）
function removeGovRoleParagraphs(roles: string[]) {
  const e = editor.value
  if (!e) return
  const positions: Array<{ from: number; to: number }> = []
  e.state.doc.descendants((node, pos) => {
    if (node.type.name !== 'paragraph') return
    if (roles.includes(String(node.attrs.govRole))) positions.push({ from: pos, to: pos + node.nodeSize })
  })
  if (!positions.length) return
  const tr = e.state.tr
  for (const { from, to } of positions.reverse()) tr.delete(from, to)
  tr.setMeta(trackChangeKey, 'skip')
  e.view.dispatch(tr)
}

interface GovRedHeaderFields {
  org: string
  docNo?: string
  secret?: string
  urgent?: string
  signer?: string
}

function applyGovHeader(fields: GovRedHeaderFields) {
  const e = editor.value
  if (!e) return
  removeGovRoleParagraphs(HEADER_ROLES)
  const parts: string[] = []
  if (fields.secret) parts.push(`<p data-gov-role="secret">${escapeGovText(fields.secret)}</p>`)
  if (fields.urgent) parts.push(`<p data-gov-role="urgent">${escapeGovText(fields.urgent)}</p>`)
  if (fields.org) parts.push(`<p data-gov-role="org">${escapeGovText(fields.org)}</p>`)
  if (fields.docNo) parts.push(`<p data-gov-role="docno">${escapeGovText(fields.docNo)}</p>`)
  if (fields.signer) parts.push(`<p data-gov-role="signer">签发人：${escapeGovText(fields.signer)}</p>`)
  parts.push('<p data-gov-role="redline"></p>')
  e.chain()
    .command(({ tr }) => {
      tr.setMeta(trackChangeKey, 'skip')
      return true
    })
    .insertContentAt(1, parts.join(''))
    .run()
}

interface GovFooterFields {
  copyTo?: string
  printer?: string
  printDate?: string
}

function applyGovFooter(fields: GovFooterFields) {
  const e = editor.value
  if (!e) return
  removeGovRoleParagraphs(FOOTER_ROLES)
  const parts: string[] = []
  if (fields.copyTo) parts.push(`<p data-gov-role="blackline"></p><p data-gov-role="copyto">抄送：${escapeGovText(fields.copyTo)}</p>`)
  const printText = [fields.printer, fields.printDate ? `${escapeGovText(fields.printDate)}印发` : ''].filter(Boolean).join('　　')
  if (printText) parts.push(`<p data-gov-role="blackline"></p><p data-gov-role="printinfo">${printText}</p>`)
  if (!parts.length) return
  e.chain()
    .command(({ tr }) => {
      tr.setMeta(trackChangeKey, 'skip')
      return true
    })
    .insertContentAt(Math.max(1, e.state.doc.content.size - 1), parts.join(''))
    .run()
}

function onEditorScroll() {
  fr.onScroll(editor.value, rootEl.value)
  updateScrollPage()
  updateActiveHeading()
  // 拖拽缩放中途滚动：先按松手语义提交本次拖拽。若先清手柄，松手时 endImageResize
  // 走早退分支，img 上的预览内联样式残留且尺寸变更静默丢失
  if (imageResizeSession) endImageResize()
  closeObjectContextMenu()
  closeImageProperties()
  // 手柄/表格条锚点按新滚动位置重算（fixed 定位跟随内容，滚出视口由
  // updateObjectBars 的 inViewport 隐藏）。此前直接清空，而并排缩放/行宽
  // 变化引起的内容回流会让浏览器钳制 scrollTop 触发 scroll 事件——刚选中
  // 的手柄被"瞬间清掉"即此路径
  updateObjectBars()
  aiBtnVisible.value = false
}

// 大纲 scroll-spy 与标题跳转：与协同编辑器共用 useOutlineScrollSpy
const { pauseScrollSpy, updateActiveHeading, scrollToHeading } = useOutlineScrollSpy({
  rootEl,
  scrollSelector: '.gov-tiptap-scroll',
  onActiveHeadingChange: index => emit('active-heading', index),
})

function updateScrollPage() {
  const scrollEl = rootEl.value?.querySelector('.gov-tiptap-scroll')
  // 本地分页查页节点；协同派生分页查引擎自绘的纸张覆盖层（同为逐页 DOM）
  const pages = scrollEl ? Array.from(scrollEl.querySelectorAll('.gov-pagination-page, .gov-collab-sheet')) : []
  if (!scrollEl || !pages.length) return

  const viewportTop = scrollEl.getBoundingClientRect().top
  let visiblePage = layoutStats.value.pageCount
  for (let index = 0; index < pages.length; index += 1) {
    const rect = pages[index].getBoundingClientRect()
    if (rect.bottom > viewportTop + 10) {
      visiblePage = index + 1
      break
    }
  }
  // 状态栏「第 X 页」跟视口口径（visiblePage）：滚动时页码跟随可见页；
  // currentPage 保留引擎的光标口径，两个字段各表其义不再互相覆盖
  if (visiblePage !== layoutStats.value.visiblePage) {
    layoutStats.value = { ...layoutStats.value, visiblePage }
    emit('layout-change', layoutStats.value)
  }
}

// ---- AI 局部改写（选中浮层 + AiRewritePopover，替代 GovWangEditor hover-bar）----
const { selRect, selectedText, aiBtnVisible, aiPopoverVisible, aiBtnStyle, openAiPopover, hideAiBtnWhenFocusOutside } = useSelectionAiOverlay({
  rootEl,
  fixedCoord,
})

function updateObjectBars() {
  const e = editor.value
  if (!e || typeof document === 'undefined') return
  imageResizeHandle.value = null
  if (props.readonly || props.diffMode) return
  // 悬浮层 position:fixed：锚点滚出编辑器视口时必须隐藏，
  // 否则 Math.max(8, …) 会把条钉在屏幕顶部（悬浮窗"飞到最外层"的根因）
  const scrollEl = rootEl.value?.querySelector('.gov-tiptap-scroll')
  const viewport = scrollEl?.getBoundingClientRect()
  const inViewport = (r: DOMRect) => !!viewport && r.bottom > viewport.top + 8 && r.top < viewport.bottom - 8
  if (e.state.selection instanceof NodeSelection && e.state.selection.node.type.name === 'image') {
    const pos = e.state.selection.from
    const figure = e.view.nodeDOM(pos) as HTMLElement | null
    const imageElement = figure?.querySelector('img') as HTMLImageElement | null
    if (!figure || !imageElement) return
    // 锚点取 img 矩形：题注不参与悬浮条/属性面板/缩放手柄的定位
    const rect = imageElement.getBoundingClientRect()
    if (!inViewport(rect)) return
    propsAnchorRect.value = rect
    imageResizeHandle.value = { pos, locked: e.state.selection.node.attrs.lockAspect !== false, ...cornersFromRect(rect) }
    // 草稿同步：面板打开期间输入题注/尺寸时 selectionchange 高频触发，
    // 无条件回写草稿会吃掉按键——仅在面板未开或换选了另一张图片时同步
    if (!imagePropertiesOpen.value || propsSyncedPos !== pos) {
      propsSyncedPos = pos
      const attrs = e.state.selection.node.attrs
      imagePanelDrafts.width = attrs.width ? String(attrs.width) : String(Math.round(imageElement.naturalWidth || 0) || '')
      imagePanelDrafts.height = attrs.height ? String(attrs.height) : String(Math.round(imageElement.naturalHeight || 0) || '')
      imagePanelDrafts.alt = String(attrs.alt || '')
      imagePanelDrafts.lockAspect = attrs.lockAspect !== false
      imagePanelDrafts.align = attrs.alignment === 'left' || attrs.alignment === 'right' ? attrs.alignment : 'center'
      imagePanelDrafts.captionDraft = String(attrs.caption || '')
      imagePanelDrafts.captionEnabled = String(attrs.caption || '').trim() !== ''
      imagePanelDrafts.captionLabel = String(attrs.captionLabel || '图')
      imagePanelDrafts.captionPosition = attrs.captionPosition === 'above' ? 'above' : 'below'
      imagePanelDrafts.captionAutoNumber = attrs.captionAutoNumber !== false
      imagePanelDrafts.captionFont = String(attrs.captionFontFamily || '')
      imagePanelDrafts.captionSize = String(attrs.captionFontSize || '')
      imagePanelDrafts.captionBold = attrs.captionBold === true
      imagePanelDrafts.captionItalic = attrs.captionItalic === true
    }
    return
  }
  // 选中已不是图片/表格：属性面板随之收起（草稿保留在状态里，重开不丢）
  closeImageProperties()
}

function updateSelection() {
  updateObjectBars()
  const e = editor.value
  if (!e) return
  if (e.state.selection instanceof CellSelection) {
    aiBtnVisible.value = false
    return
  }
  const total = countText(e.state.doc.textContent)
  const domSelection = document.getSelection()
  const domRange = domSelection && domSelection.rangeCount > 0 ? domSelection.getRangeAt(0) : null
  const selectionInsideEditor = !!domRange && !!rootEl.value?.contains(domRange.commonAncestorContainer)
  const { from, to, empty } = e.state.selection
  const selected = selectionInsideEditor && !empty && from !== to ? countText(e.state.doc.textBetween(from, to, '\n')) : 0
  if (selectionStats.value.selected !== selected || selectionStats.value.total !== total) {
    selectionStats.value = { selected, total }
    emit('selection-change', selectionStats.value)
  }
  if (empty || from === to) {
    aiBtnVisible.value = false
    return
  }
  const text = e.state.doc.textBetween(from, to, '\n')
  if (!text.trim()) {
    aiBtnVisible.value = false
    return
  }
  // 焦点已离开编辑器（点击了弹窗/工具栏/其他输入框）时不再显示悬浮按钮：
  // PM 失焦后仍保留 stored selection、浏览器文档选区也不清除，
  // 不加此判定按钮会一直浮在别的浮层上面挡操作。
  if (!e.isFocused) {
    aiBtnVisible.value = false
    return
  }
  selectedText.value = text
  const domSel = document.getSelection()
  const range = domSel && domSel.rangeCount > 0 ? domSel.getRangeAt(0) : null
  selRect.value = range ? range.getBoundingClientRect() : null
  aiBtnVisible.value = !!selRect.value
}
function onAiReplace(text: string) {
  const e = editor.value
  if (!e) return
  const { from, to } = e.state.selection
  e.chain().focus().deleteRange({ from, to }).insertContent(text).run()
}
function onAiInsert(text: string) {
  editor.value?.chain().focus().insertContent(text).run()
}

onMounted(() => {
  document.addEventListener('selectionchange', updateSelection)
  // 焦点移入编辑器以外的控件（弹窗/工具栏/输入框）时立即收起 AI 悬浮按钮：
  // blur 不触发 selectionchange，等不到下一轮 selection 刷新
  document.addEventListener('focusin', hideAiBtnWhenFocusOutside)
  // 功能区横向滚动：视口/内容尺寸变化时重算箭头显隐
})

onBeforeUnmount(() => {
  // 分页补发 pending 时不等：编辑器销毁后 emit 无意义，且用户编辑路径
  // 的同步 emit 已覆盖最新内容
  if (layoutEmitTimer) {
    clearTimeout(layoutEmitTimer)
    layoutEmitTimer = null
  }
  // 协同派生分页引擎：停调度、摘纸张覆盖层（插件 view 的观察器随编辑器销毁）
  collabPagination?.api.destroy()
  document.removeEventListener('selectionchange', updateSelection)
  document.removeEventListener('focusin', hideAiBtnWhenFocusOutside)
  closeEditorContextMenu()
  closeTrackMenu()
  closeTrackBar()
  closeObjectContextMenu()
  closeImageProperties()
  closeLinkPopover()
  fr.cleanup()
  closeTableMenus()
  tableContextMenuSelection = null
  editor.value?.destroy()
})

// ===== 工具栏上下文（parts/EditorRibbon.vue）=====
// 激活态/回显 + 命令回调经单一 st 对象下发（props 经 toRefs 保持响应）；
// 宿主级命令由 EditorRibbon 以同名事件 re-emit，模板处原样转发。
const ribbonSt = reactive({
  ...toRefs(props),
  // 激活态与回显
  activeColor,
  activeFontFamily,
  activeFontSize,
  activeGovMl,
  activeHeading,
  activeHighlight,
  activeImageAlignment,
  activeImageBorderColor,
  activeImageBorderStyle,
  activeImageBorderWidth,
  activeImageFlip,
  activeImagePictureStyle,
  activeImageRotation,
  activeImageWrap,
  activeListStyle,
  activeMarginPreset,
  activePageNumber,
  activePaperDims,
  activeSectionGeometry,
  activeTab,
  activeTableCellBorderColor,
  activeTableCellBorderWidth,
  activeTableCellShading,
  activeTableCellValign,
  activeTableRepeatHeader,
  addColumnAfter,
  addColumnBefore,
  addRowAfter,
  addRowBefore,
  alignCenter,
  alignDistribute,
  alignJustify,
  alignLeft,
  alignRight,
  canEditDoc,
  canLiftListItem,
  canRedo,
  canRequestComment,
  canSetLink,
  canSinkListItem,
  canUndo,
  dateTimeSamples,
  deleteColumn,
  deleteRow,
  docStats,
  docStatsOpen,
  fileBusy,
  formatCheckIssues,
  formatCheckOpen,
  formatCheckProfile,
  formatPainterActive,
  formatPainterLocked,
  hasSelectedImage,
  hasSelection,
  highlightColorOpen,
  imageAlignLabel,
  imageBorderOpen,
  imageBorderSummary,
  imagePictureStyleLabel,
  imageRotationLabel,
  imageWrapLabel,
  inTable,
  isBold,
  isCollab,
  isItalic,
  isLink,
  isOL,
  isStrike,
  isSub,
  isSup,
  isUL,
  isUnderline,
  layoutStats,
  linkPopoverOpen,
  linkUrl,
  mergeCells,
  pageMenuFormat,
  pageMenuMode,
  resolveToolbarCurrent,
  ribbonTabs,
  setCellShading,
  setCellVerticalAlign,
  splitCell,
  tableHeadRowIsHeader,
  tableMenuOpen,
  tableSelectionMulti,
  textColorOpen,
  toolbarNavigateTrack,
  trackChangeCount,
  watermarkVisible,
  // 命令回调
  applyCellBorderPreset,
  applyLink,
  applyPasteVariant,
  applyTableStylePreset,
  autofitTableContent,
  autofitTableWindow,
  chooseTableSize,
  clearFormat: () => clearInlineStyle(),
  closeLinkPopover,
  lockFormatPainter,
  copySelection,
  cutSelection,
  deleteImage,
  deleteWholeTable,
  distributeColumns,
  distributeRows,
  fitImageToPage,
  imageBorderLineStyle,
  insertDateTimeKind,
  insertImage,
  insertSymbol,
  liftListItem,
  locateFormatIssue,
  onBackgroundCommand,
  onBreakCommand,
  onColumnsCommand,
  onFileCommand,
  onFontFamily,
  onFontSize,
  onHeading,
  onImageAlignCommand,
  onImageFlipCommand,
  onImageRotateCommand,
  onImageStyleCommand,
  onImageWrapCommand,
  onLineHeight,
  onListCommand,
  onMarginCommand,
  onSelectMenuCommand,
  selectWholeTable,
  onOrientationCommand,
  onPageNumberMenu,
  onPaperSizeCommand,
  onPasteMenuCommand,
  onPasteMenuVisible,
  onRibbonTabClick,
  onTextDirectionCommand,
  onToolbarMouseDown,
  onWatermarkCommand,
  openFontDialog,
  openImageCaptionProperties,
  openImageProperties,
  openLinkPopover,
  openParaDialog,
  openTableProps,
  redo,
  rememberFlowBreakSelection,
  replaceImage,
  requestComment,
  resetImageBorder,
  resetImageLayout,
  restoreImageOriginalSize,
  runTableMenuAction,
  selectAllDoc,
  selectHighlight,
  selectTextColor,
  setAlign,
  setCellBorderColor,
  setCellBorderWidth,
  setFormatCheckOpen,
  setHorizontalRule,
  setImageBorderColor,
  setImageBorderStyle,
  setImageBorderWidth,
  setTableMenuVisible,
  setTableRepeatHeader,
  sinkListItem,
  stepFontSize,
  toggleBlockquote,
  toggleBold,
  toggleBulletList,
  toggleCodeBlock,
  toggleFindReplace,
  toggleFormatPainter,
  toggleGovMl,
  toggleHeaderRowCmd,
  toggleItalic,
  toggleOrderedList,
  toggleStrike,
  toggleSub,
  toggleSup,
  toggleUnderline,
  transposeTable,
  undo,
  unsetLink,
  updateMarginCm,
})

defineExpose({
  getHtml,
  setHtml: (html: string) => {
    // 宿主外部换稿（协同=经事务同步全端；本地=走 modelValue 单向流）
    formatRoleOverrides.value = []
    if (isCollab) {
      suppressTrack.value = true
      editor.value?.commands.setContent(html || '<p></p>', false)
      suppressTrack.value = false
      const next = editor.value?.getHTML() || html
      lastEmittedHtml = next
      emit('update:modelValue', next)
    } else {
      lastEmittedHtml = html
      emit('update:modelValue', html)
    }
  },
  getText,
  getSelectedText,
  clear,
  getNumberedHtml,
  setHeading,
  setParagraph,
  setFontFamily,
  setFontSize,
  setLineHeight,
  clearInlineStyle,
  toggleBold,
  toggleItalic,
  toggleStrike,
  toggleOrderedList,
  toggleBulletList,
  toggleUnderline,
  toggleCodeBlock,
  setAlign,
  setTextColor,
  setHighlight,
  openLinkPopover,
  applyLink,
  unsetLink,
  toggleFindReplace,
  applyFormatTemplate,
  toggleFormatPainter,
  getPagedHtml,
  insertPageBreak: () => insertFlowBreak('page'),
  insertSectionBreak: () => insertFlowBreak('section'),
  insertPageSectionBreak: () => insertFlowBreak('page-section'),
  scrollToHeading,
  applyGovHeader,
  applyGovFooter,
  requestComment,
  addComment,
  setCommentResolved,
  removeComment,
  getCommentIds,
  acceptAllChanges,
  rejectAllChanges,
  getStructurePreview,
  reassignComponent,
  getElementStylesFromContent,
})
</script>

<style scoped src="./gov-tiptap-editor.scoped.css"></style>

<!-- tb-ribbon 功能区样式：文档/表格两套工具栏共用，非 scoped（teleport 弹层依赖全局命中） -->
<style src="./ribbon-shared.css"></style>

<style src="./gov-tiptap-editor.global.css"></style>
