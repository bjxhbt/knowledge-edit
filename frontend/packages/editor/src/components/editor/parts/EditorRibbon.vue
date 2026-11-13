<template>
  <div v-if="!st.readonly" class="tb-ribbon" role="toolbar" aria-label="文档编辑工具栏" @keydown.ctrl.k.prevent="st.openLinkPopover" @keydown.meta.k.prevent="st.openLinkPopover" @mousedown="st.onToolbarMouseDown">
    <div class="tb-ribbon__bigcol" :class="{ 'tb-ribbon__bigcol--embed': st.embedMode }">
      <button v-if="!st.embedMode" type="button" class="tb-big-btn tb-big-btn--file" title="返回列表" :disabled="st.generating" @click="emit('back-list')">
        <el-icon class="tb-big-btn__icon"><BackIcon /></el-icon>
        <span class="tb-big-btn__label">返回<br />列表</span>
      </button>
      <el-dropdown trigger="click" placement="right-start" @command="st.onFileCommand" :popper-options="popperZoomOptions">
        <!-- 嵌入模式没有列表可返回：文件操作直接以大按钮呈现，避免孤零零的下拉箭头 -->
        <button v-if="!st.embedMode" type="button" class="tb-big-btn__menu" title="文件操作" aria-label="文件操作">
          <el-icon><ArrowDown /></el-icon>
        </button>
        <button v-else type="button" class="tb-big-btn tb-big-btn--file" title="文件操作（导出 / 打印 / 复制全文 / 清空正文）" aria-label="文件操作">
          <el-icon class="tb-big-btn__icon"><FileText /></el-icon>
          <span class="tb-big-btn__label">文件</span>
        </button>
        <template #dropdown>
          <el-dropdown-menu>
            <el-dropdown-item command="export" :disabled="st.fileBusy">导出 DOCX</el-dropdown-item>
            <!-- PDF/OFD：前端打印 HTML → 后端 Chromium 渲染（PDF）/文本模式转换（OFD）；
                 协同派生分页按本地页带产出同一份分页稿，三端一致 -->
            <el-dropdown-item command="export-pdf" :disabled="st.fileBusy">导出 PDF</el-dropdown-item>
            <el-dropdown-item command="export-ofd" :disabled="st.fileBusy">导出 OFD</el-dropdown-item>
            <!-- 打印按分页稿逐页还原（协同由派生分页引擎产出页带分页稿） -->
            <el-dropdown-item command="print" :disabled="st.fileBusy">打印 <span class="tb-command-hint">Ctrl+P</span></el-dropdown-item>
            <el-dropdown-item v-if="!st.embedMode" command="print-preview" :disabled="st.fileBusy">打印预览</el-dropdown-item>
            <el-dropdown-item command="copy" divided :disabled="st.fileBusy">复制全文</el-dropdown-item>
            <el-dropdown-item command="clear" class="tb-menu-danger" :disabled="!st.canEditDoc">清空正文</el-dropdown-item>
            <!-- 嵌入模式：菜单尾部的静默提示，只交代编辑器的使用方式，不提内容来源 -->
            <el-dropdown-item v-if="st.embedMode" disabled class="tb-menu-note">修改后请记得保存或导出</el-dropdown-item>
          </el-dropdown-menu>
        </template>
      </el-dropdown>
    </div>

    <div class="tb-ribbon__main">
      <div class="tb-ribbon__tabs" role="tablist" aria-label="工具栏分类">
        <button v-for="tab in st.ribbonTabs" :key="tab.key" type="button" class="tb-ribbon__tab" :class="{ 'is-active': st.activeTab === tab.key }" role="tab" :aria-selected="st.activeTab === tab.key" :title="tab.key === 'table' && !st.inTable ? '点击文档中的表格单元格后使用表格工具' : tab.key === 'image' && !st.hasSelectedImage ? '选中图片后使用图片工具' : undefined" @click="st.onRibbonTabClick(tab.key)">{{ tab.name }}</button>
        <!-- 文档名：常驻页签行，竖线与页签分区；铅笔图标 + 输入框底纹示意可编辑（锁定态换锁图标） -->
        <div v-if="st.docTitle !== undefined" class="tb-ribbon__title-zone" :class="{ 'is-locked': st.docTitleDisabled, 'tb-ribbon__title-zone--end': st.embedMode && !$slots.actions }">
          <el-icon class="tb-ribbon__title-icon"><EditPen v-if="!st.docTitleDisabled" /><Lock v-else /></el-icon>
          <input :value="st.docTitle" class="tb-ribbon__doc-title" placeholder="输入文档标题" :disabled="st.docTitleDisabled" :title="st.docTitleDisabled ? '文档标题（当前不可编辑）' : '点击修改文档名，回车确认'" @input="emit('update:doc-title', ($event.target as HTMLInputElement).value)" @keydown.enter.prevent="($event.target as HTMLInputElement).blur()" />
        </div>
        <!-- 宿主动作区（页签行最右端）：协同在线人数/成员管理、保存至源文档等页面级动作注入点 -->
        <div v-if="$slots.actions" class="tb-ribbon__actions">
          <slot name="actions" />
        </div>
      </div>

      <div class="tb-ribbon__body-zone" :class="{ 'is-fade-l': ribbonCanScrollLeft, 'is-fade-r': ribbonCanScrollRight }">
        <div ref="ribbonBodyEl" class="tb-ribbon__body" :class="{ 'tb-ribbon__body--object': st.activeTab === 'table' || st.activeTab === 'image' }" role="tabpanel" @scroll="updateRibbonScrollState" @wheel="onRibbonWheel">
          <!-- ====== 开始 ====== -->
          <template v-if="st.activeTab === 'start'">
            <!-- 撤销/重做：最高频操作升大按钮（WPS 惯例）；剪贴板区小图标随之移除避免三重入口 -->
            <button type="button" class="tb-big-btn" :disabled="!st.canUndo" title="撤销 Ctrl+Z" @click="st.undo">
              <el-icon class="tb-big-btn__icon"><RefreshLeft /></el-icon>
              <span class="tb-big-btn__label">撤销</span>
            </button>
            <button type="button" class="tb-big-btn" :disabled="!st.canRedo" title="重做 Ctrl+Y" @click="st.redo">
              <el-icon class="tb-big-btn__icon"><RefreshRight /></el-icon>
              <span class="tb-big-btn__label">重做</span>
            </button>
            <button type="button" class="tb-big-btn" :class="{ 'is-active': st.formatPainterActive }" title="格式刷：单击复制后刷一次；双击锁定连续刷，Esc 退出" @click="st.toggleFormatPainter" @dblclick="st.lockFormatPainter">
              <el-icon class="tb-big-btn__icon"><FormatPainterIcon /></el-icon>
              <span class="tb-big-btn__label">格式刷</span>
            </button>
            <button type="button" class="tb-big-btn" :disabled="!st.canEditDoc || st.saveDisabled" :title="st.saveDisabled ? '该文档不支持在线保存' : '保存 Ctrl+S'" @click="emit('save-doc')">
              <el-icon class="tb-big-btn__icon"><SaveIcon /></el-icon>
              <span class="tb-big-btn__label">保存</span>
            </button>
            <!-- 定稿（仅文档中台导入文档）：保存并回传中台，追加为中台新版本 -->
            <button v-if="st.docassistFinalizable" type="button" class="tb-big-btn" :disabled="!st.canEditDoc || st.saveDisabled || st.docassistFinalizing" :title="st.docassistFinalizing ? '正在回传文档中台…' : '保存并回传文档中台，生成中台新版本'" @click="emit('finalize-doc')">
              <el-icon class="tb-big-btn__icon" :class="{ 'is-loading': st.docassistFinalizing }"><CloudUpload /></el-icon>
              <span class="tb-big-btn__label">{{ st.docassistFinalizing ? '定稿中…' : '定稿' }}</span>
            </button>
            <div class="tb-toolbar-section" role="group" aria-label="剪贴板">
              <div class="tb-toolbar-section__rows">
                <div class="tb-row">
                  <el-button class="tb-icon-btn" size="small" :disabled="!st.hasSelection" title="剪切 Ctrl+X" @click="st.cutSelection">
                    <el-icon><Scissor /></el-icon>
                  </el-button>
                  <el-button class="tb-icon-btn" size="small" :disabled="!st.hasSelection" title="复制 Ctrl+C" @click="st.copySelection">
                    <el-icon><CopyDocument /></el-icon>
                  </el-button>
                </div>
                <div class="tb-row">
                  <el-button-group class="tb-tool-group" aria-label="粘贴">
                    <el-button class="tb-icon-btn" size="small" title="粘贴：按剪贴板内容智能插入（Ctrl+V 同效）" @click="st.applyPasteVariant('rich')">
                      <el-icon><ClipboardIcon /></el-icon>
                    </el-button>
                    <el-dropdown trigger="click" @visible-change="st.onPasteMenuVisible" @command="st.onPasteMenuCommand" :popper-options="popperZoomOptions">
                      <el-button class="tb-icon-btn" size="small" title="粘贴选项">
                        <el-icon><ArrowDown /></el-icon>
                      </el-button>
                      <template #dropdown>
                        <el-dropdown-menu>
                          <el-dropdown-item command="rich">保留源格式</el-dropdown-item>
                          <el-dropdown-item command="merge">合并格式</el-dropdown-item>
                          <el-dropdown-item command="text">仅文本</el-dropdown-item>
                          <el-dropdown-item command="selective" divided>选择性粘贴…</el-dropdown-item>
                        </el-dropdown-menu>
                      </template>
                    </el-dropdown>
                  </el-button-group>
                </div>
              </div>
            </div>
            <div class="tb-toolbar-section" role="group" aria-label="字体与样式">
              <div class="tb-toolbar-section__rows">
                <div class="tb-row">
                  <el-select :model-value="st.activeFontFamily" size="small" class="tb-select tb-font" placeholder="字体" filterable allow-create default-first-option @change="st.onFontFamily" :popper-options="popperZoomOptions">
                    <el-option v-for="f in FONT_FAMILIES" :key="f.value" :label="f.name" :value="f.value" />
                  </el-select>
                  <el-select :model-value="st.activeFontSize" size="small" class="tb-select tb-size" placeholder="字号" filterable allow-create default-first-option @change="st.onFontSize" :popper-options="popperZoomOptions">
                    <el-option v-for="s in FONT_SIZES" :key="s.value" :label="s.name" :value="s.value" />
                  </el-select>
                  <el-button-group class="tb-tool-group" aria-label="字号步进">
                    <el-button class="tb-glyph-btn tb-glyph-btn--grow" size="small" title="增大字号" @click="st.stepFontSize(1)"><span class="tb-glyph-a">A</span><span class="tb-glyph-accent tb-glyph-accent--plus">＋</span></el-button>
                    <el-button class="tb-glyph-btn tb-glyph-btn--shrink" size="small" title="减小字号" @click="st.stepFontSize(-1)"><span class="tb-glyph-a">A</span><span class="tb-glyph-accent tb-glyph-accent--minus">−</span></el-button>
                  </el-button-group>
                </div>
                <div class="tb-row">
                  <el-button-group class="tb-tool-group" aria-label="文字样式">
                    <el-button class="tb-icon-btn" size="small" :type="st.isBold ? 'primary' : 'default'" :aria-pressed="st.isBold" aria-label="加粗" title="加粗 Ctrl+B" @click="st.toggleBold"
                      ><el-icon><BoldIcon /></el-icon
                    ></el-button>
                    <el-button class="tb-icon-btn" size="small" :type="st.isItalic ? 'primary' : 'default'" :aria-pressed="st.isItalic" aria-label="斜体" title="斜体 Ctrl+I" @click="st.toggleItalic"
                      ><el-icon><ItalicIcon /></el-icon
                    ></el-button>
                    <el-button class="tb-icon-btn" size="small" :type="st.isUnderline ? 'primary' : 'default'" :aria-pressed="st.isUnderline" aria-label="下划线" title="下划线 Ctrl+U" @click="st.toggleUnderline"
                      ><el-icon><UnderlineIcon /></el-icon
                    ></el-button>
                    <el-button class="tb-icon-btn" size="small" :type="st.isStrike ? 'primary' : 'default'" :aria-pressed="st.isStrike" aria-label="删除线" title="删除线" @click="st.toggleStrike"
                      ><el-icon><StrikethroughIcon /></el-icon
                    ></el-button>
                    <el-button class="tb-icon-btn tb-xscript-btn" size="small" :type="st.isSup ? 'primary' : 'default'" :aria-pressed="st.isSup" aria-label="上标" title="上标" @click="st.toggleSup">X<span class="tb-xscript-mark tb-xscript-mark--sup">2</span></el-button>
                    <el-button class="tb-icon-btn tb-xscript-btn" size="small" :type="st.isSub ? 'primary' : 'default'" :aria-pressed="st.isSub" aria-label="下标" title="下标" @click="st.toggleSub">X<span class="tb-xscript-mark tb-xscript-mark--sub">2</span></el-button>
                  </el-button-group>
                  <el-popover :visible="st.textColorOpen" @update:visible="emit('update:text-color-open', $event)" placement="bottom-start" trigger="click" :width="264" :popper-options="popperZoomOptions">
                    <template #reference>
                      <button type="button" class="tb-color-btn" :class="{ 'is-active': !!st.activeColor }" aria-label="字体颜色">
                        <span class="tb-color-btn__core">
                          <span class="tb-color-btn__icon">A</span>
                          <span class="tb-color-btn__bar" :style="{ background: st.activeColor || 'var(--color-text-primary)' }"></span>
                        </span>
                        <el-icon class="tb-color-btn__arrow"><ArrowDown /></el-icon>
                      </button>
                    </template>
                    <ColorPanel :model-value="st.activeColor" :presets="TEXT_COLOR_PRESETS" title="字体颜色" clearable clear-label="自动" more-label="其他字体颜色" @select="st.selectTextColor" />
                  </el-popover>
                  <el-popover :visible="st.highlightColorOpen" @update:visible="emit('update:highlight-color-open', $event)" placement="bottom-start" trigger="click" :width="264" :popper-options="popperZoomOptions">
                    <template #reference>
                      <button type="button" class="tb-color-btn" :class="{ 'is-active': !!st.activeHighlight }" aria-label="背景色">
                        <span class="tb-color-btn__core">
                          <span class="tb-color-btn__icon"
                            ><el-icon><Brush /></el-icon
                          ></span>
                          <span class="tb-color-btn__bar" :style="{ background: st.activeHighlight || 'transparent' }"></span>
                        </span>
                        <el-icon class="tb-color-btn__arrow"><ArrowDown /></el-icon>
                      </button>
                    </template>
                    <ColorPanel :model-value="st.activeHighlight" :presets="HIGHLIGHT_COLOR_PRESETS" title="背景色" clearable clear-label="无填充" more-label="其他背景色" @select="st.selectHighlight" />
                  </el-popover>
                  <el-tooltip content="清除格式 Ctrl+Shift+Z" placement="top">
                    <el-button class="tb-icon-btn" size="small" aria-label="清除格式" title="清除格式 Ctrl+Shift+Z" @click="st.clearFormat"
                      ><el-icon><Eraser /></el-icon
                    ></el-button>
                  </el-tooltip>
                </div>
              </div>
              <button type="button" class="tb-group-launcher" title="字体详细设置" aria-label="字体详细设置" @click="st.openFontDialog">
                <el-icon><ArrowRightDownIcon /></el-icon>
              </button>
            </div>
            <div class="tb-toolbar-section" role="group" aria-label="段落">
              <div class="tb-toolbar-section__rows">
                <div class="tb-row">
                  <el-select :model-value="st.activeHeading" size="small" class="tb-select tb-heading" placeholder="正文" @change="st.onHeading" :popper-options="popperZoomOptions">
                    <el-option label="正文" value="正文" />
                    <el-option v-for="h in HEADINGS" :key="h.value" :label="h.name" :value="h.name" />
                  </el-select>
                  <el-button-group class="tb-align-group" aria-label="对齐方式">
                    <el-button class="tb-icon-btn" size="small" :type="st.alignLeft ? 'primary' : 'default'" title="左对齐" @click="st.setAlign('left')"
                      ><el-icon><AlignLeftIcon /></el-icon
                    ></el-button>
                    <el-button class="tb-icon-btn" size="small" :type="st.alignCenter ? 'primary' : 'default'" title="居中" @click="st.setAlign('center')"
                      ><el-icon><AlignCenterIcon /></el-icon
                    ></el-button>
                    <el-button class="tb-icon-btn" size="small" :type="st.alignRight ? 'primary' : 'default'" title="右对齐" @click="st.setAlign('right')"
                      ><el-icon><AlignRightIcon /></el-icon
                    ></el-button>
                    <el-button class="tb-icon-btn" size="small" :type="st.alignJustify ? 'primary' : 'default'" title="两端对齐" @click="st.setAlign('justify')"
                      ><el-icon><AlignJustifyIcon /></el-icon
                    ></el-button>
                    <el-button class="tb-icon-btn" size="small" :type="st.alignDistribute ? 'primary' : 'default'" title="分散对齐" aria-label="分散对齐" @click="st.setAlign('distribute')"
                      ><el-icon><AlignDistributeIcon /></el-icon
                    ></el-button>
                  </el-button-group>
                </div>
                <div class="tb-row">
                  <el-dropdown trigger="click" @command="st.onLineHeight" :popper-options="popperZoomOptions" title="行距">
                    <el-button class="tb-icon-btn tb-lh-btn" size="small" title="行距" aria-label="行距">
                      <span class="tb-lh-btn__label">行距</span>
                      <el-icon class="el-icon--right"><ArrowDown /></el-icon>
                    </el-button>
                    <template #dropdown>
                      <el-dropdown-menu>
                        <el-dropdown-item v-for="l in LINE_HEIGHTS" :key="l.value" :command="l.value">{{ l.name }}</el-dropdown-item>
                      </el-dropdown-menu>
                    </template>
                  </el-dropdown>
                  <div class="tb-list-controls" role="group" aria-label="列表和缩进">
                    <el-dropdown split-button trigger="click" class="tb-list-dropdown" :type="st.isUL ? 'primary' : 'default'" title="无序列表" @click="st.toggleBulletList" @command="st.onListCommand" :popper-options="popperZoomOptions">
                      <span class="sr-only">无序列表</span>
                      <el-icon aria-hidden="true"><BulletListIcon /></el-icon>
                      <template #dropdown>
                        <el-dropdown-menu class="tb-list-menu">
                          <el-dropdown-item v-for="style in BULLET_LIST_STYLES" :key="style.value" :command="`ul:${style.value}`" :class="{ 'is-active': st.activeListStyle === style.value }">
                            <span class="tb-list-preview" :style="{ listStyleType: style.value }">{{ style.preview }}</span
                            >{{ style.label }}
                          </el-dropdown-item>
                        </el-dropdown-menu>
                      </template>
                    </el-dropdown>
                    <el-dropdown split-button trigger="click" class="tb-list-dropdown" :type="st.isOL ? 'primary' : 'default'" title="有序列表" @click="st.toggleOrderedList" @command="st.onListCommand" :popper-options="popperZoomOptions">
                      <span class="sr-only">有序列表</span>
                      <el-icon aria-hidden="true"><NumberedListIcon /></el-icon>
                      <template #dropdown>
                        <el-dropdown-menu class="tb-list-menu">
                          <el-dropdown-item v-for="style in ORDERED_LIST_STYLES" :key="style.value" :command="`ol:${style.value}`" :class="{ 'is-active': st.activeListStyle === style.value }">
                            <span class="tb-list-preview">{{ style.preview }}</span
                            >{{ style.label }}
                          </el-dropdown-item>
                        </el-dropdown-menu>
                      </template>
                    </el-dropdown>
                    <el-button class="tb-icon-btn tb-list-dropdown" size="small" :type="st.activeGovMl ? 'primary' : 'default'" :disabled="!st.isOL" title="多级列表（公文式 一、（一）、1.、（1））：对当前有序列表启用/取消" @click="st.toggleGovMl">
                      <span class="sr-only">多级列表</span>
                      <el-icon aria-hidden="true"><NumberedListIcon /></el-icon>
                    </el-button>
                    <el-button-group class="tb-list-indent-group">
                      <el-button class="tb-icon-btn" size="small" :disabled="!st.canLiftListItem" title="减少列表缩进" aria-label="减少列表缩进" @click="st.liftListItem">
                        <el-icon><IndentDecreaseIcon /></el-icon>
                      </el-button>
                      <el-button class="tb-icon-btn" size="small" :disabled="!st.canSinkListItem" title="增加缩进 Tab" aria-label="增加列表缩进" @click="st.sinkListItem">
                        <el-icon><IndentIncreaseIcon /></el-icon>
                      </el-button>
                    </el-button-group>
                  </div>
                </div>
              </div>
              <button type="button" class="tb-group-launcher" title="段落详细设置" aria-label="段落详细设置" @click="st.openParaDialog">
                <el-icon><ArrowRightDownIcon /></el-icon>
              </button>
            </div>
            <button type="button" class="tb-big-btn tb-ribbon__find" title="查找替换 Ctrl+H" @click="st.toggleFindReplace">
              <el-icon class="tb-big-btn__icon"><Search /></el-icon>
              <span class="tb-big-btn__label">查找替换</span>
            </button>
            <!-- 选择：本体=全选（Ctrl+A），▾=相似格式/全选标题/全选表格；
                   全选表格需光标在表格内（WPS 式上下文选择） -->
            <div class="tb-select-big">
              <button type="button" class="tb-big-btn tb-select-big__main" title="选择：全选 Ctrl+A" @click="st.selectAllDoc">
                <el-icon class="tb-big-btn__icon"><SelectAllIcon /></el-icon>
                <span class="tb-big-btn__label">选择</span>
              </button>
              <el-dropdown trigger="click" @command="st.onSelectMenuCommand" :popper-options="popperZoomOptions">
                <button type="button" class="tb-select-big__caret" title="更多选择方式" aria-label="更多选择方式">
                  <el-icon><ArrowDown /></el-icon>
                </button>
                <template #dropdown>
                  <el-dropdown-menu>
                    <el-dropdown-item command="similar">相似格式选择</el-dropdown-item>
                    <el-dropdown-item command="headings">全选标题</el-dropdown-item>
                    <el-dropdown-item command="table" :disabled="!st.inTable">全选表格</el-dropdown-item>
                  </el-dropdown-menu>
                </template>
              </el-dropdown>
            </div>
          </template>
          <!-- ====== 插入 ====== -->
          <template v-else-if="st.activeTab === 'insert'">
            <button type="button" class="tb-big-btn" :disabled="!st.canEditDoc" title="插入图片" @click="st.insertImage">
              <el-icon class="tb-big-btn__icon"><Picture /></el-icon>
              <span class="tb-big-btn__label">图片</span>
            </button>
            <TableGridPicker @pick="st.chooseTableSize">
              <button type="button" class="tb-big-btn" title="插入表格">
                <el-icon class="tb-big-btn__icon"><TableGridIcon /></el-icon>
                <span class="tb-big-btn__label">表格</span>
              </button>
            </TableGridPicker>
            <SymbolPalette @insert="st.insertSymbol">
              <button type="button" class="tb-big-btn" title="插入常用符号">
                <span class="tb-big-btn__glyph">Ω</span>
                <span class="tb-big-btn__label">符号</span>
              </button>
            </SymbolPalette>
            <div class="tb-toolbar-section" role="group" aria-label="链接与引用">
              <div class="tb-toolbar-section__rows">
                <div class="tb-row">
                  <el-popover :visible="st.linkPopoverOpen" @update:visible="emit('update:link-popover-open', $event)" placement="bottom-start" trigger="click" :width="280" :popper-options="popperZoomOptions">
                    <template #reference>
                      <el-button class="tb-icon-btn" :type="st.isLink ? 'primary' : 'default'" size="small" title="链接 Ctrl+K" aria-label="插入或编辑链接" :disabled="!st.canSetLink" @click="st.openLinkPopover">
                        <el-icon><LinkIcon /></el-icon>
                      </el-button>
                    </template>
                    <div class="tb-link-popover">
                      <div class="tb-color-popover__title">插入链接</div>
                      <el-input :model-value="st.linkUrl" placeholder="https://" clearable aria-label="链接地址" @update:model-value="emit('update:link-url', $event)" @keyup.enter="st.applyLink" @keyup.esc="st.closeLinkPopover" />
                      <div class="tb-link-popover__actions">
                        <el-button size="small" @click="st.closeLinkPopover">取消</el-button>
                        <el-button type="primary" size="small" :disabled="!st.linkUrl.trim()" @click="st.applyLink">应用</el-button>
                        <el-button v-if="st.isLink" size="small" type="danger" plain @click="st.unsetLink">取消链接</el-button>
                      </div>
                    </div>
                  </el-popover>
                  <el-button class="tb-icon-btn" size="small" title="分隔线" aria-label="插入分隔线" @click="st.setHorizontalRule">
                    <el-icon><Minus /></el-icon>
                  </el-button>
                  <el-dropdown trigger="click" @command="st.insertDateTimeKind" :popper-options="popperZoomOptions">
                    <el-button class="tb-icon-btn" size="small" title="插入日期时间（公文落款）" aria-label="插入日期时间（公文落款）">
                      <el-icon aria-hidden="true"><Calendar /></el-icon><el-icon class="el-icon--right" aria-hidden="true"><ArrowDown /></el-icon>
                    </el-button>
                    <template #dropdown>
                      <el-dropdown-menu>
                        <el-dropdown-item command="cn-date">{{ st.dateTimeSamples['cn-date'] }}</el-dropdown-item>
                        <el-dropdown-item command="iso-date">{{ st.dateTimeSamples['iso-date'] }}</el-dropdown-item>
                        <el-dropdown-item command="cn-datetime">{{ st.dateTimeSamples['cn-datetime'] }}</el-dropdown-item>
                      </el-dropdown-menu>
                    </template>
                  </el-dropdown>
                </div>
                <div class="tb-row">
                  <el-button class="tb-icon-btn" size="small" title="代码块" aria-label="插入代码块" @click="st.toggleCodeBlock">
                    <el-icon><CodeBlockIcon /></el-icon>
                  </el-button>
                  <el-button class="tb-icon-btn" size="small" title="引用块" aria-label="插入引用块" @click="st.toggleBlockquote">
                    <el-icon><QuoteIcon /></el-icon>
                  </el-button>
                </div>
              </div>
            </div>
            <!-- 分页/分节符是真实内容节点，两种模式一致（协同下随 Yjs 同步，
                 派生分页引擎按其强制换页；分节符 v1 不切分节几何） -->
            <div class="tb-toolbar-section" role="group" aria-label="分页与分节">
              <div class="tb-toolbar-section__rows">
                <div class="tb-row">
                  <button type="button" class="tb-pill-btn" :disabled="st.diffMode" title="插入分页符 Ctrl+Enter" @mousedown.capture="st.rememberFlowBreakSelection" @click="st.onBreakCommand('page')">分页符</button>
                  <button type="button" class="tb-pill-btn" :disabled="st.diffMode" title="插入分节符（连续）" @mousedown.capture="st.rememberFlowBreakSelection" @click="st.onBreakCommand('section')">分节符</button>
                </div>
                <div class="tb-row">
                  <button type="button" class="tb-pill-btn" :disabled="st.diffMode" title="插入分页分节符（下一页起新节）" @mousedown.capture="st.rememberFlowBreakSelection" @click="st.onBreakCommand('page-section')">分页分节</button>
                </div>
              </div>
            </div>
          </template>

          <!-- ====== 页面 ====== -->
          <template v-else-if="st.activeTab === 'page'">
            <el-dropdown trigger="click" placement="bottom-start" :disabled="!st.canEditDoc" @command="st.onMarginCommand" :popper-options="popperZoomOptions">
              <button type="button" class="tb-big-btn" :class="{ 'is-on': !!st.activeMarginPreset }" :disabled="!st.canEditDoc" title="页边距预设：常规 / 适中 / 窄 / 宽 / 公文版式" aria-label="页边距">
                <el-icon class="tb-big-btn__icon"><Ruler /></el-icon>
                <span class="tb-big-btn__label">页边距</span>
              </button>
              <template #dropdown>
                <el-dropdown-menu>
                  <el-dropdown-item v-for="(preset, key) in MARGIN_PRESETS" :key="key" :command="key">
                    <span class="tb-margin-item">
                      <span class="tb-margin-item__name">
                        {{ preset.label }}
                        <el-icon v-if="st.activeMarginPreset === key" class="tb-margin-item__check"><CheckIcon /></el-icon>
                      </span>
                      <span class="tb-margin-item__dims">{{ preset.desc }}</span>
                    </span>
                  </el-dropdown-item>
                </el-dropdown-menu>
              </template>
            </el-dropdown>
            <!-- 页边距数值：上/下/左/右（cm，步进 0.1，框内带单位 + 右侧上下箭头） -->
            <div class="tb-toolbar-section" role="group" aria-label="页边距数值">
              <div class="tb-toolbar-section__rows">
                <div class="tb-row tb-margin-inputs">
                  <label class="tb-margin-field"><span class="tb-margin-field__tag">上:</span><el-input-number class="tb-margin-num" :model-value="cmFromMm(st.activeSectionGeometry.margins.top)" @update:model-value="st.updateMarginCm('top', $event)" :min="0" :max="55.8" :step="0.1" :precision="2" controls-position="right" :disabled="!st.canEditDoc" aria-label="上边距（厘米）" /><span class="tb-margin-unit">cm</span></label>
                  <label class="tb-margin-field"><span class="tb-margin-field__tag">下:</span><el-input-number class="tb-margin-num" :model-value="cmFromMm(st.activeSectionGeometry.margins.bottom)" @update:model-value="st.updateMarginCm('bottom', $event)" :min="0" :max="55.8" :step="0.1" :precision="2" controls-position="right" :disabled="!st.canEditDoc" aria-label="下边距（厘米）" /><span class="tb-margin-unit">cm</span></label>
                </div>
                <div class="tb-row tb-margin-inputs">
                  <label class="tb-margin-field"><span class="tb-margin-field__tag">左:</span><el-input-number class="tb-margin-num" :model-value="cmFromMm(st.activeSectionGeometry.margins.left)" @update:model-value="st.updateMarginCm('left', $event)" :min="0" :max="55.8" :step="0.1" :precision="2" controls-position="right" :disabled="!st.canEditDoc" aria-label="左边距（厘米）" /><span class="tb-margin-unit">cm</span></label>
                  <label class="tb-margin-field"><span class="tb-margin-field__tag">右:</span><el-input-number class="tb-margin-num" :model-value="cmFromMm(st.activeSectionGeometry.margins.right)" @update:model-value="st.updateMarginCm('right', $event)" :min="0" :max="55.8" :step="0.1" :precision="2" controls-position="right" :disabled="!st.canEditDoc" aria-label="右边距（厘米）" /><span class="tb-margin-unit">cm</span></label>
                </div>
              </div>
            </div>
            <!-- 纸张方向 / 纸张大小：按节几何（导入文档逐节还原） -->
            <el-dropdown trigger="click" placement="bottom-start" :disabled="!st.canEditDoc" @command="st.onOrientationCommand" :popper-options="popperZoomOptions">
              <button type="button" class="tb-big-btn" :class="{ 'is-on': st.activeSectionGeometry.orientation === 'landscape' }" :disabled="!st.canEditDoc" title="设置纸张方向：纵向 / 横向" aria-label="纸张方向">
                <el-icon class="tb-big-btn__icon"><component :is="st.activeSectionGeometry.orientation === 'landscape' ? RectangleHorizontal : RectangleVertical" /></el-icon><span class="tb-big-btn__label">纸张方向</span>
              </button>
              <template #dropdown>
                <el-dropdown-menu>
                  <el-dropdown-item command="portrait"
                    ><el-icon v-if="st.activeSectionGeometry.orientation === 'portrait'" class="tb-margin-item__check"><CheckIcon /></el-icon>纵向</el-dropdown-item
                  >
                  <el-dropdown-item command="landscape"
                    ><el-icon v-if="st.activeSectionGeometry.orientation === 'landscape'" class="tb-margin-item__check"><CheckIcon /></el-icon>横向</el-dropdown-item
                  >
                </el-dropdown-menu>
              </template>
            </el-dropdown>
            <el-dropdown trigger="click" placement="bottom-start" :disabled="!st.canEditDoc" @command="st.onPaperSizeCommand" :popper-options="popperZoomOptions">
              <button type="button" class="tb-big-btn" :disabled="!st.canEditDoc" :title="`纸张大小：${st.activeSectionGeometry.size}（${st.activeSectionGeometry.orientation === 'landscape' ? '横向 ' : ''}${st.activePaperDims.widthMm}×${st.activePaperDims.heightMm}mm）`" aria-label="纸张大小">
                <el-icon class="tb-big-btn__icon"><FileText /></el-icon>
                <span class="tb-big-btn__label">纸张大小</span>
              </button>
              <template #dropdown>
                <el-dropdown-menu>
                  <el-dropdown-item v-for="preset in PAPER_SIZE_PRESETS" :key="preset.size" :command="preset.size">
                    <span class="tb-margin-item">
                      <span class="tb-margin-item__name">
                        {{ preset.size }}
                        <el-icon v-if="st.activeSectionGeometry.size === preset.size" class="tb-margin-item__check"><CheckIcon /></el-icon>
                      </span>
                      <span class="tb-margin-item__dims">{{ preset.widthMm }}×{{ preset.heightMm }} mm</span>
                    </span>
                  </el-dropdown-item>
                </el-dropdown-menu>
              </template>
            </el-dropdown>
            <!-- 分栏 / 文字方向 / 背景 / 水印：WPS 页面版式组。
                 分栏与竖排依赖布局引擎的行盒装箱支持，协同派生分页 v1 未支持，隐藏防误配 -->
            <el-dropdown v-if="!st.isCollab" trigger="click" placement="bottom-start" :disabled="!st.canEditDoc" @command="st.onColumnsCommand" :popper-options="popperZoomOptions">
              <button type="button" class="tb-big-btn" :class="{ 'is-on': st.activeSectionGeometry.columns > 1 }" :disabled="!st.canEditDoc" title="分栏：一栏 / 两栏 / 三栏" aria-label="分栏">
                <el-icon class="tb-big-btn__icon"><Columns3 /></el-icon><span class="tb-big-btn__label">分栏</span>
              </button>
              <template #dropdown>
                <el-dropdown-menu>
                  <el-dropdown-item v-for="(label, count) in { 1: '一栏', 2: '两栏', 3: '三栏' }" :key="count" :command="Number(count)">
                    <el-icon v-if="st.activeSectionGeometry.columns === Number(count)" class="tb-margin-item__check"><CheckIcon /></el-icon>{{ label }}
                  </el-dropdown-item>
                </el-dropdown-menu>
              </template>
            </el-dropdown>
            <el-dropdown v-if="!st.isCollab" trigger="click" placement="bottom-start" :disabled="!st.canEditDoc" @command="st.onTextDirectionCommand" :popper-options="popperZoomOptions">
              <button type="button" class="tb-big-btn" :class="{ 'is-on': st.activeSectionGeometry.textDirection === 'vertical' }" :disabled="!st.canEditDoc" title="文字方向：水平 / 垂直" aria-label="文字方向">
                <el-icon class="tb-big-btn__icon"><ArrowUpDown /></el-icon><span class="tb-big-btn__label">文字方向</span>
              </button>
              <template #dropdown>
                <el-dropdown-menu>
                  <el-dropdown-item command="horizontal"
                    ><el-icon v-if="st.activeSectionGeometry.textDirection === 'horizontal'" class="tb-margin-item__check"><CheckIcon /></el-icon>水平</el-dropdown-item
                  >
                  <el-dropdown-item command="vertical"
                    ><el-icon v-if="st.activeSectionGeometry.textDirection === 'vertical'" class="tb-margin-item__check"><CheckIcon /></el-icon>垂直</el-dropdown-item
                  >
                </el-dropdown-menu>
              </template>
            </el-dropdown>
            <el-dropdown trigger="click" placement="bottom-start" :disabled="!st.canEditDoc" @command="st.onBackgroundCommand" :popper-options="popperZoomOptions">
              <button type="button" class="tb-big-btn" :class="{ 'is-on': !!st.activeSectionGeometry.background }" :disabled="!st.canEditDoc" title="设置页面背景颜色" aria-label="背景">
                <el-icon class="tb-big-btn__icon"><Paintbrush /></el-icon><span class="tb-big-btn__label">背景</span>
              </button>
              <template #dropdown>
                <el-dropdown-menu class="tb-background-menu">
                  <el-dropdown-item command="">
                    <span class="tb-background-swatch tb-background-swatch--none" />无背景
                    <el-icon v-if="!st.activeSectionGeometry.background" class="tb-margin-item__check"><CheckIcon /></el-icon>
                  </el-dropdown-item>
                  <el-dropdown-item v-for="color in PAGE_BACKGROUND_COLORS" :key="color.value" :command="color.value">
                    <span class="tb-background-swatch" :style="{ background: color.value }" />{{ color.label }}
                    <el-icon v-if="st.activeSectionGeometry.background === color.value" class="tb-margin-item__check"><CheckIcon /></el-icon>
                  </el-dropdown-item>
                </el-dropdown-menu>
              </template>
            </el-dropdown>
            <el-dropdown trigger="click" placement="bottom-start" @command="st.onWatermarkCommand" :popper-options="popperZoomOptions">
              <button type="button" class="tb-big-btn" :class="{ 'is-on': st.watermarkVisible }" title="页面水印：系统默认水印的显示与隐藏" aria-label="水印">
                <el-icon class="tb-big-btn__icon"><Droplets /></el-icon><span class="tb-big-btn__label">水印</span>
              </button>
              <template #dropdown>
                <el-dropdown-menu>
                  <el-dropdown-item command="show"
                    ><el-icon v-if="st.watermarkVisible" class="tb-margin-item__check"><CheckIcon /></el-icon>添加水印</el-dropdown-item
                  >
                  <el-dropdown-item command="hide"
                    ><el-icon v-if="!st.watermarkVisible" class="tb-margin-item__check"><CheckIcon /></el-icon>去除水印</el-dropdown-item
                  >
                </el-dropdown-menu>
              </template>
            </el-dropdown>
            <button type="button" class="tb-big-btn" :disabled="!st.docActive || st.diffMode" title="设置页眉页脚与页码" @click="emit('request-page-layout')">
              <el-icon class="tb-big-btn__icon"><HeaderFooterIcon /></el-icon>
              <span class="tb-big-btn__label">页眉页脚</span>
            </button>
            <button v-if="!st.isCollab" type="button" class="tb-big-btn" :disabled="!st.canEditDoc || st.generating || !st.redHeaderEnabled" :title="st.redHeaderEnabled ? '插入版头与版记（套红）' : '公文文体专用，当前文档类型不可用'" @click="emit('open-red-header')">
              <el-icon class="tb-big-btn__icon"><RedHeaderIcon /></el-icon>
              <span class="tb-big-btn__label">套红</span>
            </button>
            <!-- 标题编号：h2~h5 计数器「每级重编 / 全文连续」。此前文案误写成
                 页码语义（真页码在下方「页码」大按钮，走 pageLayout.pageNumber） -->
            <div class="tb-toolbar-section" role="group" aria-label="标题编号">
              <div class="tb-toolbar-section__rows">
                <div class="tb-row">
                  <span class="tb-section-text">标题编号</span>
                  <button type="button" class="tb-pill-btn" :class="{ 'is-on': st.numberingMode === 'restart' }" title="下级编号随上级标题重新从 1 计数" @click="emit('set-numbering-mode', 'restart')">每级重编</button>
                  <button type="button" class="tb-pill-btn" :class="{ 'is-on': st.numberingMode === 'continue' }" title="下级编号在全文范围连续累计，不随上级标题重置" @click="emit('set-numbering-mode', 'continue')">全文连续</button>
                </div>
              </div>
            </div>
            <!-- 页码：大按钮 + 下拉（WPS 同构），写光标所在节的 pageLayout.pageNumber
                 （显示开关/编号模式/页码格式/起始页码），与设置面板同链路落库 -->
            <el-dropdown trigger="click" :disabled="!st.docActive || st.diffMode" @command="st.onPageNumberMenu">
              <button type="button" class="tb-big-btn" :disabled="!st.docActive || st.diffMode" title="页码：显示 / 编号模式 / 页码格式 / 起始页码">
                <el-icon class="tb-big-btn__icon"><PageNumberIcon /></el-icon>
                <span class="tb-big-btn__label">页码</span>
              </button>
              <template #dropdown>
                <el-dropdown-menu>
                  <el-dropdown-item command="toggle-enabled"
                    ><span class="tb-menu-check" :class="{ 'is-checked': st.activePageNumber?.enabled !== false }">{{ st.activePageNumber?.enabled !== false ? '✓' : '' }}</span
                    >显示页码</el-dropdown-item
                  >
                  <el-dropdown-item command="mode:restart" divided
                    ><span class="tb-menu-check" :class="{ 'is-checked': st.pageMenuMode === 'restart' }">{{ st.pageMenuMode === 'restart' ? '✓' : '' }}</span
                    >本节重新编号</el-dropdown-item
                  >
                  <el-dropdown-item command="mode:continue"
                    ><span class="tb-menu-check" :class="{ 'is-checked': st.pageMenuMode === 'continue' }">{{ st.pageMenuMode === 'continue' ? '✓' : '' }}</span
                    >全文连续编号</el-dropdown-item
                  >
                  <el-dropdown-item divided disabled class="tb-menu-note">页码格式</el-dropdown-item>
                  <el-dropdown-item v-for="f in PAGE_NUMBER_FORMAT_OPTIONS" :key="f.value" :command="`format:${f.value}`"
                    ><span class="tb-menu-check" :class="{ 'is-checked': st.pageMenuFormat === f.value }">{{ st.pageMenuFormat === f.value ? '✓' : '' }}</span
                    >{{ f.label }}</el-dropdown-item
                  >
                  <el-dropdown-item command="start-at" divided>起始页码…</el-dropdown-item>
                  <el-dropdown-item command="settings">页码设置…</el-dropdown-item>
                </el-dropdown-menu>
              </template>
            </el-dropdown>
          </template>

          <!-- ====== 审阅 ====== -->
          <template v-else-if="st.activeTab === 'review'">
            <button type="button" class="tb-big-btn" :class="{ 'is-on': st.activeRightPanel === 'review' }" :disabled="!st.docActive" title="批注与修订面板" @click="emit('toggle-review')">
              <el-icon class="tb-big-btn__icon"><ReviewIcon /></el-icon>
              <span class="tb-big-btn__label">批注修订</span>
            </button>
            <button type="button" class="tb-big-btn" :disabled="!st.canRequestComment" title="选中文字后新增批注" @click="st.requestComment">
              <el-icon class="tb-big-btn__icon"><CommentIcon /></el-icon>
              <span class="tb-big-btn__label">新建批注</span>
            </button>
            <div class="tb-toolbar-section" role="group" aria-label="修订">
              <div class="tb-toolbar-section__rows">
                <div class="tb-row">
                  <button type="button" class="tb-pill-btn tb-pill-btn--wide" :class="{ 'is-on': st.trackChanges }" :disabled="st.readonly || st.diffMode" :title="st.trackChanges ? '关闭修订留痕（送审期间修订由流程锁定）' : '开启修订留痕：改动全部记录'" @click="emit('update:track-mode', !st.trackChanges)">
                    <el-icon><EditPen /></el-icon>{{ st.trackChanges ? '修订：开' : '修订：关' }}
                  </button>
                </div>
                <div class="tb-row">
                  <span class="tb-section-text">显示</span>
                  <el-radio-group :model-value="st.viewMode" size="small" class="tb-width-switch" :disabled="!st.trackChanges" title="修订显示方式" @update:model-value="(v: string | number | boolean | undefined) => emit('update:view-mode', v as 'markup' | 'final')">
                    <el-radio-button value="markup">标记</el-radio-button>
                    <el-radio-button value="final">最终版</el-radio-button>
                  </el-radio-group>
                </div>
              </div>
            </div>
            <div class="tb-toolbar-section" role="group" aria-label="更改">
              <div class="tb-toolbar-section__rows">
                <div class="tb-row">
                  <!-- 逐条处理 split-button（WPS 同构）：本体=落定当前/导航所指修订
                       并移到下一处，▾=整篇处理（单事务保 st.undo） -->
                  <el-dropdown split-button size="small" type="success" plain :disabled="!st.trackChangeCount" title="接受当前修订并移到下一处" @click="st.resolveToolbarCurrent('accept')" @command="() => emit('accept-all-changes')">
                    接受
                    <template #dropdown>
                      <el-dropdown-menu>
                        <el-dropdown-item command="all">接受全部修订</el-dropdown-item>
                      </el-dropdown-menu>
                    </template>
                  </el-dropdown>
                  <el-dropdown split-button size="small" type="danger" plain :disabled="!st.trackChangeCount" title="拒绝当前修订并移到下一处" @click="st.resolveToolbarCurrent('reject')" @command="() => emit('reject-all-changes')">
                    拒绝
                    <template #dropdown>
                      <el-dropdown-menu>
                        <el-dropdown-item command="all">拒绝全部修订</el-dropdown-item>
                      </el-dropdown-menu>
                    </template>
                  </el-dropdown>
                </div>
                <div class="tb-row">
                  <el-button class="tb-icon-btn" size="small" :disabled="st.trackChangeCount < 2" title="上一处修订" @click="st.toolbarNavigateTrack(-1)">
                    <el-icon><Back /></el-icon>
                  </el-button>
                  <el-button class="tb-icon-btn" size="small" :disabled="st.trackChangeCount < 2" title="下一处修订" @click="st.toolbarNavigateTrack(1)">
                    <el-icon><Right /></el-icon>
                  </el-button>
                  <span class="tb-section-text">共 {{ st.trackChangeCount }} 处</span>
                </div>
              </div>
            </div>
            <!-- 格式校验 / 字数统计（大图标）：格式校验以本文所选排版模板为基准，
                 未选择模板时提示并打开右侧格式排版面板；字数统计点击弹窗 -->
            <el-popover :visible="st.formatCheckOpen" placement="bottom-start" :width="700" :popper-options="popperZoomOptions" popper-class="format-check-popover" @update:visible="st.setFormatCheckOpen">
              <template #reference>
                <button v-if="!st.isCollab" type="button" class="tb-big-btn" :disabled="!st.docActive || st.diffMode" title="按当前排版模板检查结构、样式与页面设置">
                  <el-icon class="tb-big-btn__icon"><ListChecks /></el-icon>
                  <span class="tb-big-btn__label">格式校验</span>
                </button>
              </template>
              <div class="format-check-body">
                <div class="format-check-head">
                  <span>基准：{{ FORMAT_PROFILE_LABEL[st.formatCheckProfile] }}（{{ st.formatCheckIssues.length ? `${st.formatCheckIssues.length} 条` : '无问题' }}）</span>
                </div>
                <div v-if="!st.formatCheckIssues.length" class="format-check-empty">未发现问题，结构与样式符合当前模板。</div>
                <div v-else class="format-check-list">
                  <div v-for="issue in st.formatCheckIssues" :key="issue.key" class="format-check-item" :class="`is-${issue.severity}`">
                    <span class="format-check-item__tag">{{ FORMAT_CATEGORY_LABEL[issue.category] }}</span>
                    <span class="format-check-item__msg">{{ issue.message }}</span>
                    <button v-if="issue.el" type="button" class="format-check-item__locate" title="定位到首个违规块" @click="st.locateFormatIssue(issue)">定位</button>
                  </div>
                </div>
              </div>
            </el-popover>
            <button type="button" class="tb-big-btn" :disabled="!st.docActive" title="字数与页面统计" @click="emit('update:doc-stats-open', true)">
              <el-icon class="tb-big-btn__icon"><DocumentChecked /></el-icon>
              <span class="tb-big-btn__label">字数统计</span>
            </button>
            <!-- 字数统计弹窗 -->
            <el-dialog :model-value="st.docStatsOpen" title="文档统计" @update:model-value="emit('update:doc-stats-open', $event)" width="300px" :append-to-body="true" align-center>
              <div class="tb-stats-popover" style="border: none; padding: 0">
                <div class="tb-stats-row">
                  <span>页数</span><b>{{ st.layoutStats.pageCount }}</b>
                </div>
                <div class="tb-stats-row">
                  <span>字数</span><b>{{ st.docStats.chars }}</b>
                </div>
                <div class="tb-stats-row">
                  <span>段落</span><b>{{ st.docStats.paragraphs }}</b>
                </div>
                <div class="tb-stats-row">
                  <span>修订</span><b>{{ st.trackChangeCount }}</b>
                </div>
              </div>
              <template #footer>
                <el-button type="primary" @click="emit('update:doc-stats-open', false)">关闭</el-button>
              </template>
            </el-dialog>
          </template>

          <!-- ====== 表格（对标 WPS 表格工具：行列/合并/对齐/表头平铺直出，
               只把色板与框线细节收进弹层；光标不在表内时给插入入口 + 提示） ====== -->
          <template v-else-if="st.activeTab === 'table'">
            <template v-if="st.inTable">
              <div class="tb-toolbar-section" role="group" aria-label="行列">
                <div class="tb-toolbar-section__rows">
                  <div class="tb-row">
                    <el-button-group class="tb-tool-group" aria-label="插入行">
                      <el-button class="tb-icon-btn" size="small" title="在当前行上方插入一行" @click="st.addRowBefore"
                        ><el-icon><TableRowAddAboveIcon /></el-icon
                      ></el-button>
                      <el-button class="tb-icon-btn" size="small" title="在当前行下方插入一行" @click="st.addRowAfter"
                        ><el-icon><TableRowAddBelowIcon /></el-icon
                      ></el-button>
                    </el-button-group>
                    <el-button-group class="tb-tool-group" aria-label="插入列">
                      <el-button class="tb-icon-btn" size="small" title="在当前列左侧插入一列" @click="st.addColumnBefore"
                        ><el-icon><TableColumnAddLeftIcon /></el-icon
                      ></el-button>
                      <el-button class="tb-icon-btn" size="small" title="在当前列右侧插入一列" @click="st.addColumnAfter"
                        ><el-icon><TableColumnAddRightIcon /></el-icon
                      ></el-button>
                    </el-button-group>
                  </div>
                  <div class="tb-row">
                    <el-button-group class="tb-tool-group" aria-label="删除行列">
                      <el-button class="tb-icon-btn" size="small" title="删除当前行" @click="st.deleteRow"
                        ><el-icon><TableRowDeleteIcon /></el-icon
                      ></el-button>
                      <el-button class="tb-icon-btn" size="small" title="删除当前列" @click="st.deleteColumn"
                        ><el-icon><TableColumnDeleteIcon /></el-icon
                      ></el-button>
                    </el-button-group>
                    <el-button class="tb-icon-btn" size="small" title="删除表格（跨页分段一起删）" @click="st.deleteWholeTable"
                      ><el-icon><CloseIcon /></el-icon
                    ></el-button>
                  </div>
                </div>
              </div>
              <div class="tb-toolbar-section" role="group" aria-label="合并拆分">
                <div class="tb-toolbar-section__rows">
                  <div class="tb-row">
                    <button type="button" class="tb-pill-btn" :class="{ 'is-on': st.tableSelectionMulti }" :disabled="!st.tableSelectionMulti" :title="st.tableSelectionMulti ? '合并框选的单元格' : '框选多个单元格后可合并'" @mousedown.prevent @click="st.mergeCells">
                      <el-icon><Grid /></el-icon><span>合并</span>
                    </button>
                  </div>
                  <div class="tb-row">
                    <button type="button" class="tb-pill-btn" title="拆分当前合并单元格" @mousedown.prevent @click="st.splitCell">
                      <el-icon><Scissor /></el-icon><span>拆分</span>
                    </button>
                  </div>
                </div>
              </div>
              <div class="tb-toolbar-section" role="group" aria-label="对齐与分布">
                <div class="tb-toolbar-section__rows">
                  <!-- 单行承载：3×2 对齐块占满两行高度，分布键同行垂直居中，
                       整个分区与其他分区保持一致的两行高度（不出现第三行） -->
                  <div class="tb-row">
                    <!-- 上三下三连体对齐块：上排垂直（顶/中/底）、下排水平（左/中/右），
                         一眼就是一个九宫对齐的极简版；两端对齐仍走「开始」页签与右键菜单 -->
                    <div class="tb-align-grid" role="group" aria-label="对齐方式">
                      <el-button class="tb-icon-btn" size="small" :type="st.activeTableCellValign === 'top' ? 'primary' : 'default'" title="顶端对齐" @click="st.setCellVerticalAlign('top')"
                        ><el-icon><CellAlignTopIcon /></el-icon
                      ></el-button>
                      <el-button class="tb-icon-btn" size="small" :type="st.activeTableCellValign === 'middle' ? 'primary' : 'default'" title="垂直居中" @click="st.setCellVerticalAlign('middle')"
                        ><el-icon><CellAlignMiddleIcon /></el-icon
                      ></el-button>
                      <el-button class="tb-icon-btn" size="small" :type="st.activeTableCellValign === 'bottom' ? 'primary' : 'default'" title="底端对齐" @click="st.setCellVerticalAlign('bottom')"
                        ><el-icon><CellAlignBottomIcon /></el-icon
                      ></el-button>
                      <el-button class="tb-icon-btn" size="small" :type="st.alignLeft ? 'primary' : 'default'" title="左对齐" @click="st.setAlign('left')"
                        ><el-icon><AlignLeftIcon /></el-icon
                      ></el-button>
                      <el-button class="tb-icon-btn" size="small" :type="st.alignCenter ? 'primary' : 'default'" title="居中" @click="st.setAlign('center')"
                        ><el-icon><AlignCenterIcon /></el-icon
                      ></el-button>
                      <el-button class="tb-icon-btn" size="small" :type="st.alignRight ? 'primary' : 'default'" title="右对齐" @click="st.setAlign('right')"
                        ><el-icon><AlignRightIcon /></el-icon
                      ></el-button>
                    </div>
                    <!-- 平均分布收进「自动调整」下拉（与 WPS 自动调整菜单同处），不在工具栏重复占位 -->
                    <el-popover :visible="st.tableMenuOpen === 'autofit'" placement="bottom-start" trigger="click" :width="212" @update:visible="st.setTableMenuVisible('autofit', $event)" :popper-options="popperZoomOptions">
                      <template #reference>
                        <button type="button" class="tb-big-btn tb-big-btn--autofit" title="自动调整：按窗口/内容调整表格宽度，行列互换与平均分布" @mousedown.prevent>
                          <el-icon class="tb-big-btn__icon"><AutofitWindowIcon /></el-icon>
                          <span class="tb-big-btn__label"
                            >自动调整<el-icon class="tb-big-btn__caret"><ArrowDown /></el-icon
                          ></span>
                        </button>
                      </template>
                      <div class="tb-table-popover" role="menu" aria-label="自动调整">
                        <div class="tb-table-popover__title">自动调整</div>
                        <div class="tb-table-border-options tb-table-autofit-options" role="group" aria-label="自动调整方式">
                          <button type="button" class="tb-table-border-option" :disabled="!st.inTable" title="表格总宽缩放为版心宽，各列按当前比例伸缩" @mousedown.prevent @click="st.runTableMenuAction(() => st.autofitTableWindow())">
                            <el-icon><AutofitWindowIcon /></el-icon>
                            <span>根据窗口自动调整表格</span>
                          </button>
                          <button type="button" class="tb-table-border-option" :disabled="!st.inTable" title="各列宽度按单元格内容重新分配" @mousedown.prevent @click="st.runTableMenuAction(() => st.autofitTableContent())">
                            <el-icon><AutofitContentIcon /></el-icon>
                            <span>根据内容自动调整表格</span>
                          </button>
                          <button type="button" class="tb-table-border-option" :disabled="!st.inTable" title="整表的行与列互换（合并格一并转置）" @mousedown.prevent @click="st.runTableMenuAction(() => st.transposeTable())">
                            <el-icon><TransposeIcon /></el-icon>
                            <span>行列互换</span>
                          </button>
                        </div>
                        <div class="tb-table-popover__label">平均分布</div>
                        <div class="tb-table-border-options tb-table-autofit-options" role="group" aria-label="平均分布">
                          <button type="button" class="tb-table-border-option" :disabled="!st.inTable" title="平均分布当前表格的各行" @mousedown.prevent @click="st.runTableMenuAction(() => st.distributeRows())">
                            <el-icon><DistributeRowsIcon /></el-icon>
                            <span>平均分布各行</span>
                          </button>
                          <button type="button" class="tb-table-border-option" :disabled="!st.inTable" title="平均分布当前表格的各列" @mousedown.prevent @click="st.runTableMenuAction(() => st.distributeColumns())">
                            <el-icon><DistributeColsIcon /></el-icon>
                            <span>平均分布各列</span>
                          </button>
                        </div>
                      </div>
                    </el-popover>
                  </div>
                </div>
              </div>
              <div class="tb-toolbar-section" role="group" aria-label="表头">
                <div class="tb-toolbar-section__rows">
                  <div class="tb-row">
                    <button type="button" class="tb-pill-btn" :class="{ 'is-on': st.tableHeadRowIsHeader }" :aria-pressed="st.tableHeadRowIsHeader" title="把表格首行设为表头行（再点一次取消）" @mousedown.prevent @click="st.toggleHeaderRowCmd">
                      <el-icon><TableHeaderIcon /></el-icon><span>表头行</span>
                    </button>
                  </div>
                  <div class="tb-row">
                    <button type="button" class="tb-pill-btn" :class="{ 'is-on': st.activeTableRepeatHeader }" :aria-pressed="st.activeTableRepeatHeader" title="跨页时在每页顶部重复表头行" @mousedown.prevent @click="st.setTableRepeatHeader(!st.activeTableRepeatHeader)">
                      <el-icon><BottomBarIcon /></el-icon><span>重复表头</span>
                    </button>
                  </div>
                </div>
              </div>
              <div class="tb-toolbar-section" role="group" aria-label="边框与底纹">
                <div class="tb-toolbar-section__rows">
                  <div class="tb-row">
                    <el-popover :visible="st.tableMenuOpen === 'shading'" placement="bottom-start" trigger="click" :width="246" @update:visible="st.setTableMenuVisible('shading', $event)" :popper-options="popperZoomOptions">
                      <template #reference>
                        <button type="button" class="tb-pill-btn" :class="{ 'is-on': !!st.activeTableCellShading }" title="底纹：设置当前格或选区的背景色" @mousedown.prevent>
                          <span class="tb-table-menu-trigger__swatch" :class="{ 'is-empty': !st.activeTableCellShading }" :style="{ background: st.activeTableCellShading || undefined }" aria-hidden="true"></span><span>底纹</span><el-icon class="tb-table-menu-trigger__arrow"><ArrowDown /></el-icon>
                        </button>
                      </template>
                      <div class="tb-table-popover tb-table-color-popover" role="menu" aria-label="单元格底纹">
                        <ColorPanel :model-value="st.activeTableCellShading" :presets="TABLE_SHADE_COLORS" title="单元格底纹" clearable clear-label="无底纹" more-label="其他底纹颜色" :disabled="!st.inTable" @select="c => st.runTableMenuAction(() => st.setCellShading(c || null))" />
                      </div>
                    </el-popover>
                    <el-popover :visible="st.tableMenuOpen === 'border'" placement="bottom-start" trigger="click" :width="334" @update:visible="st.setTableMenuVisible('border', $event)" :popper-options="popperZoomOptions">
                      <template #reference>
                        <button type="button" class="tb-pill-btn" title="框线：设置位置、线宽与颜色" @mousedown.prevent>
                          <span class="tb-table-menu-trigger__border" aria-hidden="true"></span><span>框线</span><el-icon class="tb-table-menu-trigger__arrow"><ArrowDown /></el-icon>
                        </button>
                      </template>
                      <div class="tb-table-popover tb-table-border-popover" role="menu" aria-label="单元格框线">
                        <div class="tb-table-popover__title">单元格框线</div>
                        <div class="tb-table-popover__label">线宽</div>
                        <div class="tb-table-border-widths" role="group" aria-label="框线宽度">
                          <button v-for="w in TABLE_BORDER_WIDTHS" :key="w.value" type="button" class="tb-pill-btn tb-table-width-pill" :class="{ 'is-on': st.activeTableCellBorderWidth === w.value }" :aria-pressed="st.activeTableCellBorderWidth === w.value" :disabled="!st.inTable" :title="`框线宽度 ${w.label}`" @mousedown.prevent @click="st.runTableMenuAction(() => st.setCellBorderWidth(w.value), true)">{{ w.label }}</button>
                        </div>
                        <div class="tb-table-popover__label">线条颜色</div>
                        <ColorPanel :model-value="st.activeTableCellBorderColor" :presets="TABLE_BORDER_COLORS" clearable clear-label="默认" more-label="其他框线颜色" :disabled="!st.inTable" @select="c => st.runTableMenuAction(() => st.setCellBorderColor(c || null), true)" />
                        <div class="tb-table-popover__label">框线位置</div>
                        <div class="tb-table-border-options" role="group" aria-label="框线位置">
                          <button v-for="option in TABLE_BORDER_PRESETS" :key="option.value" type="button" class="tb-table-border-option" :disabled="!st.inTable" :title="option.title" @mousedown.prevent @click="st.runTableMenuAction(() => st.applyCellBorderPreset(option.value))">
                            <span class="tb-table-border-icon" :class="`tb-table-border-icon--${option.value}`" aria-hidden="true"></span>
                            <span>{{ option.label }}</span>
                          </button>
                        </div>
                        <div class="tb-table-popover__hint">先选线宽和颜色，再点位置应用到选区</div>
                      </div>
                    </el-popover>
                  </div>
                  <div class="tb-row">
                    <button type="button" class="tb-pill-btn" title="恢复默认全框线网格" @mousedown.prevent @click="st.applyTableStylePreset('default')">全框线</button>
                    <button type="button" class="tb-pill-btn" title="整表去掉框线，保留底纹" @mousedown.prevent @click="st.applyTableStylePreset('none')">无框线</button>
                    <button type="button" class="tb-pill-btn" title="整表应用公文三线表：顶线、表头下线、底线" @mousedown.prevent @click="st.applyTableStylePreset('threeline')">三线表</button>
                  </div>
                </div>
              </div>
              <button type="button" class="tb-big-btn" title="表格属性：选择表格后集中设置列宽/行高" @click="st.openTableProps">
                <el-icon class="tb-big-btn__icon"><Setting /></el-icon>
                <span class="tb-big-btn__label">表格属性</span>
              </button>
            </template>
            <template v-else>
              <TableGridPicker @pick="st.chooseTableSize">
                <button type="button" class="tb-big-btn" title="插入表格">
                  <el-icon class="tb-big-btn__icon"><TableGridIcon /></el-icon>
                  <span class="tb-big-btn__label">插入表格</span>
                </button>
              </TableGridPicker>
              <div class="tb-table-empty-tip">把光标点进表格单元格后，这里会出现行列、合并、对齐、表头、框线等表格工具</div>
            </template>
          </template>

          <!-- ====== 图片 ====== -->
          <template v-else-if="st.activeTab === 'image'">
            <button type="button" class="tb-big-btn" :disabled="!st.canEditDoc" title="插入图片" @mousedown.prevent @click="st.insertImage">
              <el-icon class="tb-big-btn__icon"><Picture /></el-icon>
              <span class="tb-big-btn__label">插入图片</span>
            </button>
            <button type="button" class="tb-big-btn" :disabled="!st.canEditDoc || !st.hasSelectedImage" title="替换当前图片，保留题注和版式" @mousedown.prevent @click="st.replaceImage">
              <el-icon class="tb-big-btn__icon"><Refresh /></el-icon>
              <span class="tb-big-btn__label">替换图片</span>
            </button>
            <div class="tb-toolbar-section" role="group" aria-label="图片版式">
              <div class="tb-toolbar-section__rows tb-image-layout-grid">
                <div class="tb-image-layout-grid__col">
                  <div class="tb-row">
                    <el-dropdown trigger="click" @command="st.onImageAlignCommand" :popper-options="popperZoomOptions">
                      <button type="button" class="tb-pill-btn tb-image-dropdown" :class="{ 'is-on': st.hasSelectedImage && st.activeImageAlignment !== 'center' }" :disabled="!st.canEditDoc || !st.hasSelectedImage" :aria-pressed="st.hasSelectedImage && st.activeImageAlignment !== 'center'" aria-haspopup="menu" title="设置图片在当前行的对齐方式" @mousedown.prevent>
                        <el-icon><AlignLeftIcon v-if="st.activeImageAlignment === 'left'" /><AlignRightIcon v-else-if="st.activeImageAlignment === 'right'" /><AlignCenterIcon v-else /></el-icon><span>{{ st.imageAlignLabel }}</span
                        ><el-icon class="el-icon--right"><ArrowDown /></el-icon>
                      </button>
                      <template #dropdown>
                        <el-dropdown-menu>
                          <el-dropdown-item command="left" :disabled="!st.canEditDoc || !st.hasSelectedImage"
                            ><el-icon><AlignLeftIcon /></el-icon>左对齐</el-dropdown-item
                          >
                          <el-dropdown-item command="center" :disabled="!st.canEditDoc || !st.hasSelectedImage"
                            ><el-icon><AlignCenterIcon /></el-icon>居中</el-dropdown-item
                          >
                          <el-dropdown-item command="right" :disabled="!st.canEditDoc || !st.hasSelectedImage"
                            ><el-icon><AlignRightIcon /></el-icon>右对齐</el-dropdown-item
                          >
                        </el-dropdown-menu>
                      </template>
                    </el-dropdown>
                    <el-dropdown trigger="click" @command="st.onImageWrapCommand" :popper-options="popperZoomOptions">
                      <button type="button" class="tb-pill-btn tb-image-dropdown" :class="{ 'is-on': st.hasSelectedImage && st.activeImageWrap !== 'none' }" :disabled="!st.canEditDoc || !st.hasSelectedImage" :aria-pressed="st.hasSelectedImage && st.activeImageWrap !== 'none'" aria-haspopup="menu" title="设置图片与正文的环绕关系" @mousedown.prevent>
                        <el-icon><Menu /></el-icon><span>{{ st.imageWrapLabel }}</span
                        ><el-icon class="el-icon--right"><ArrowDown /></el-icon>
                      </button>
                      <template #dropdown>
                        <el-dropdown-menu>
                          <el-dropdown-item command="none" :disabled="!st.canEditDoc || !st.hasSelectedImage">嵌入型（独占一行）</el-dropdown-item>
                          <el-dropdown-item command="left" :disabled="!st.canEditDoc || !st.hasSelectedImage">左侧环绕</el-dropdown-item>
                          <el-dropdown-item command="right" :disabled="!st.canEditDoc || !st.hasSelectedImage">右侧环绕</el-dropdown-item>
                        </el-dropdown-menu>
                      </template>
                    </el-dropdown>
                  </div>
                  <div class="tb-row">
                    <el-dropdown trigger="click" @command="st.onImageRotateCommand" :popper-options="popperZoomOptions">
                      <button type="button" class="tb-pill-btn tb-image-dropdown" :class="{ 'is-on': st.hasSelectedImage && st.activeImageRotation !== 0 }" :disabled="!st.canEditDoc || !st.hasSelectedImage" :aria-pressed="st.hasSelectedImage && st.activeImageRotation !== 0" aria-haspopup="menu" title="旋转图片" @mousedown.prevent>
                        <el-icon><RefreshRight /></el-icon><span>{{ st.imageRotationLabel }}</span
                        ><el-icon class="el-icon--right"><ArrowDown /></el-icon>
                      </button>
                      <template #dropdown>
                        <el-dropdown-menu>
                          <el-dropdown-item command="left" :disabled="!st.canEditDoc || !st.hasSelectedImage"
                            ><el-icon><RefreshLeft /></el-icon>向左旋转 90°</el-dropdown-item
                          >
                          <el-dropdown-item command="right" :disabled="!st.canEditDoc || !st.hasSelectedImage"
                            ><el-icon><RefreshRight /></el-icon>向右旋转 90°</el-dropdown-item
                          >
                          <el-dropdown-item command="180" :disabled="!st.canEditDoc || !st.hasSelectedImage">旋转 180°</el-dropdown-item>
                          <el-dropdown-item command="reset" :disabled="!st.canEditDoc || !st.hasSelectedImage" divided>重置旋转</el-dropdown-item>
                        </el-dropdown-menu>
                      </template>
                    </el-dropdown>
                    <el-popover :visible="st.imageBorderOpen" @update:visible="emit('update:image-border-open', $event)" placement="bottom-start" trigger="click" :width="326" :popper-options="popperZoomOptions">
                      <template #reference>
                        <button type="button" class="tb-pill-btn tb-image-dropdown tb-image-border-trigger" :class="{ 'is-on': st.hasSelectedImage && st.activeImageBorderStyle !== 'none' }" :disabled="!st.canEditDoc || !st.hasSelectedImage" :aria-pressed="st.hasSelectedImage && st.activeImageBorderStyle !== 'none'" aria-haspopup="dialog" :aria-expanded="st.imageBorderOpen" title="设置图片边框：线型、粗细与颜色" @mousedown.prevent>
                          <span class="tb-image-border-trigger__sample" :class="{ 'is-none': st.activeImageBorderStyle === 'none' }" :style="st.imageBorderLineStyle(st.activeImageBorderStyle)" aria-hidden="true"></span><span>边框</span><el-icon class="el-icon--right"><ArrowDown /></el-icon>
                        </button>
                      </template>
                      <div class="tb-image-border-popover" role="dialog" aria-label="图片边框设置">
                        <div class="tb-image-border-popover__title">图片边框</div>
                        <div class="tb-image-border-popover__label">线型</div>
                        <div class="tb-image-border-style-grid" role="group" aria-label="图片边框线型">
                          <button v-for="border in IMAGE_BORDER_STYLES" :key="border.value" type="button" class="tb-image-border-style" :class="{ 'is-on': st.activeImageBorderStyle === border.value }" :disabled="!st.canEditDoc || !st.hasSelectedImage" :aria-pressed="st.activeImageBorderStyle === border.value" :title="border.title" @mousedown.prevent @click="st.setImageBorderStyle(border.value)">
                            <span class="tb-image-border-style__sample" :class="{ 'is-none': border.value === 'none' }" :style="st.imageBorderLineStyle(border.value)" aria-hidden="true"></span><span>{{ border.label }}</span>
                          </button>
                        </div>
                        <div class="tb-image-border-popover__label">线宽</div>
                        <div class="tb-image-border-widths" role="group" aria-label="图片边框线宽">
                          <button v-for="width in IMAGE_BORDER_WIDTHS" :key="width.value" type="button" class="tb-pill-btn tb-image-border-width" :class="{ 'is-on': st.activeImageBorderWidth === width.value }" :disabled="!st.canEditDoc || !st.hasSelectedImage" :aria-pressed="st.activeImageBorderWidth === width.value" :title="`边框宽度 ${width.label}`" @mousedown.prevent @click="st.setImageBorderWidth(width.value)">
                            <span class="tb-image-border-width__sample" :style="{ borderTop: `${width.value} ${st.activeImageBorderStyle === 'none' ? 'solid' : st.activeImageBorderStyle} ${st.activeImageBorderColor}` }" aria-hidden="true"></span>{{ width.label }}
                          </button>
                        </div>
                        <div class="tb-image-border-popover__label">颜色</div>
                        <ColorPanel :model-value="st.activeImageBorderColor" :presets="IMAGE_BORDER_COLORS" more-label="其他边框颜色" :disabled="!st.canEditDoc || !st.hasSelectedImage" @select="c => !!c && st.setImageBorderColor(c)" />
                        <div class="tb-image-border-popover__footer">
                          <span>{{ st.imageBorderSummary }}</span>
                          <button type="button" class="tb-image-border-reset" :disabled="!st.canEditDoc || !st.hasSelectedImage" @mousedown.prevent @click="st.resetImageBorder">重置边框</button>
                        </div>
                      </div>
                    </el-popover>
                  </div>
                </div>
                <!-- 翻转在上、效果在下：独立竖排列（第三列），两键各对齐一行 -->
                <div class="tb-image-flip-effect-stack">
                  <el-dropdown trigger="click" @command="st.onImageFlipCommand" :popper-options="popperZoomOptions">
                    <button type="button" class="tb-pill-btn tb-image-dropdown" :class="{ 'is-on': st.hasSelectedImage && st.activeImageFlip !== 'none' }" :disabled="!st.canEditDoc || !st.hasSelectedImage" :aria-pressed="st.hasSelectedImage && st.activeImageFlip !== 'none'" aria-haspopup="menu" title="水平或垂直翻转图片" @mousedown.prevent>
                      <el-icon><Refresh /></el-icon><span>翻转</span><el-icon class="el-icon--right"><ArrowDown /></el-icon>
                    </button>
                    <template #dropdown>
                      <el-dropdown-menu>
                        <el-dropdown-item command="horizontal" :disabled="!st.canEditDoc || !st.hasSelectedImage">{{ st.activeImageFlip === 'horizontal' || st.activeImageFlip === 'both' ? '取消水平翻转' : '水平翻转' }}</el-dropdown-item>
                        <el-dropdown-item command="vertical" :disabled="!st.canEditDoc || !st.hasSelectedImage">{{ st.activeImageFlip === 'vertical' || st.activeImageFlip === 'both' ? '取消垂直翻转' : '垂直翻转' }}</el-dropdown-item>
                        <el-dropdown-item command="reset" :disabled="!st.canEditDoc || !st.hasSelectedImage" divided>重置翻转</el-dropdown-item>
                      </el-dropdown-menu>
                    </template>
                  </el-dropdown>
                  <el-dropdown trigger="click" @command="st.onImageStyleCommand" :popper-options="popperZoomOptions">
                    <button type="button" class="tb-pill-btn tb-image-dropdown" :class="{ 'is-on': st.hasSelectedImage && st.activeImagePictureStyle !== 'none' }" :disabled="!st.canEditDoc || !st.hasSelectedImage" :aria-pressed="st.hasSelectedImage && st.activeImagePictureStyle !== 'none'" aria-haspopup="menu" title="设置图片效果" @mousedown.prevent>
                      <el-icon><Brush /></el-icon><span>{{ st.imagePictureStyleLabel }}</span
                      ><el-icon class="el-icon--right"><ArrowDown /></el-icon>
                    </button>
                    <template #dropdown>
                      <el-dropdown-menu>
                        <el-dropdown-item command="none" :disabled="!st.canEditDoc || !st.hasSelectedImage">无阴影</el-dropdown-item>
                        <el-dropdown-item command="shadow" :disabled="!st.canEditDoc || !st.hasSelectedImage">柔和阴影</el-dropdown-item>
                      </el-dropdown-menu>
                    </template>
                  </el-dropdown>
                </div>
              </div>
            </div>
            <div class="tb-toolbar-section" role="group" aria-label="图片尺寸">
              <div class="tb-toolbar-section__rows">
                <div class="tb-row">
                  <button type="button" class="tb-pill-btn tb-pill-btn--wide" :disabled="!st.canEditDoc || !st.hasSelectedImage" title="让图片适应当前页面内容宽度" @mousedown.prevent @click="st.fitImageToPage">
                    <el-icon><FullScreen /></el-icon>适应页宽
                  </button>
                  <button type="button" class="tb-pill-btn tb-pill-btn--wide" :disabled="!st.canEditDoc || !st.hasSelectedImage" title="恢复图片原始尺寸（超出页面时按页面宽度限制）" @mousedown.prevent @click="st.restoreImageOriginalSize">
                    <el-icon><Picture /></el-icon>原始大小
                  </button>
                </div>
                <div class="tb-row">
                  <button type="button" class="tb-pill-btn" :disabled="!st.canEditDoc || !st.hasSelectedImage" title="打开图片属性，编辑尺寸、锁定比例和替代文字" @mousedown.prevent @click="st.openImageProperties">
                    <el-icon><Setting /></el-icon>图片属性
                  </button>
                  <button type="button" class="tb-pill-btn" :disabled="!st.canEditDoc || !st.hasSelectedImage" title="打开图片题注设置" @mousedown.prevent @click="st.openImageCaptionProperties">
                    <el-icon><EditPen /></el-icon>题注
                  </button>
                </div>
              </div>
            </div>
            <div class="tb-toolbar-section" role="group" aria-label="图片其他操作">
              <div class="tb-toolbar-section__rows">
                <div class="tb-row">
                  <button type="button" class="tb-pill-btn" :disabled="!st.canEditDoc || !st.hasSelectedImage" title="恢复原始尺寸、旋转、环绕和样式" @mousedown.prevent @click="st.resetImageLayout">
                    <el-icon><Refresh /></el-icon>重置图片
                  </button>
                </div>
                <div class="tb-row">
                  <button type="button" class="tb-pill-btn tb-pill-btn--danger" :disabled="!st.canEditDoc || !st.hasSelectedImage" title="删除当前图片" @mousedown.prevent @click="st.deleteImage">
                    <el-icon><Delete /></el-icon>删除图片
                  </button>
                </div>
              </div>
            </div>
          </template>

          <!-- ====== 视图 ====== -->
          <template v-else>
            <!-- AI/排版/版本历史依赖内部页面的面板与账号体系，嵌入模式隐藏；
                 大纲为纯前端组件（嵌入页就地承接 OutlinePanel），两态均可用 -->
            <button type="button" class="tb-big-btn" :class="{ 'is-on': st.outlineOn }" title="大纲 Ctrl+\" @click="emit('toggle-outline')">
              <el-icon class="tb-big-btn__icon"><OutlineIcon /></el-icon>
              <span class="tb-big-btn__label">大纲</span>
            </button>
            <button v-if="!st.embedMode && !st.isCollab" type="button" class="tb-big-btn" :class="{ 'is-on': st.activeRightPanel === 'rewrite' }" :disabled="st.assistantDisabled" :title="st.assistantDisabled ? '修订模式下 AI 改写不可用' : 'AI 改写 Ctrl+.'" @click="emit('open-right-panel', 'rewrite')">
              <el-icon class="tb-big-btn__icon"><Bot /></el-icon>
              <span class="tb-big-btn__label">AI 改写</span>
            </button>
            <button v-if="!st.embedMode && !st.isCollab" type="button" class="tb-big-btn" :class="{ 'is-on': st.activeRightPanel === 'props' }" :disabled="!st.docActive" title="格式排版：按公文模板一键排版" @click="emit('open-right-panel', 'props')">
              <el-icon class="tb-big-btn__icon"><WandSparkles /></el-icon>
              <span class="tb-big-btn__label">格式排版</span>
            </button>
            <button v-if="!st.embedMode && !st.isCollab" type="button" class="tb-big-btn" :class="{ 'is-on': st.activeRightPanel === 'versions' }" :disabled="!st.docActive" title="版本历史：查看/对比/恢复历史版本" @click="emit('open-right-panel', 'versions')">
              <el-icon class="tb-big-btn__icon"><VersionHistoryIcon /></el-icon>
              <span class="tb-big-btn__label">版本历史</span>
            </button>
            <div class="tb-toolbar-section" role="group" aria-label="显示">
              <div class="tb-toolbar-section__rows">
                <div class="tb-row">
                  <!-- showImmersive=false：宿主无可收面板（对比半屏栏/表单内嵌等），按钮不渲染防死按钮 -->
                  <button v-if="st.showImmersive !== false" type="button" class="tb-pill-btn tb-pill-btn--wide" :class="{ 'is-on': st.immersive }" :title="st.immersive ? '退出沉浸模式' : '沉浸模式：收起两侧面板与状态栏'" @click="emit('toggle-immersive')">
                    <el-icon><FullScreen /></el-icon>{{ st.immersive ? '退出沉浸' : '沉浸模式' }}
                  </button>
                </div>
                <div class="tb-row">
                  <button type="button" class="tb-pill-btn tb-pill-btn--wide" :class="{ 'is-on': st.statusBarOn }" :title="st.statusBarOn ? '隐藏底部字数栏' : '显示底部字数栏'" @click="emit('toggle-status-bar')">
                    <el-icon><BottomBarIcon /></el-icon>字数栏
                  </button>
                </div>
              </div>
            </div>
          </template>
        </div>
        <!-- 悬浮滚动箭头：功能区横向滚动时出现；到尽头即隐藏，不遮挡两端按钮 -->
        <Transition name="tb-arrow-fade">
          <button v-show="ribbonCanScrollLeft" type="button" class="tb-ribbon__arrow tb-ribbon__arrow--left" title="向左滚动" aria-label="向左滚动工具栏" @click="scrollRibbonToolbar(-1)">
            <el-icon><CaretLeft /></el-icon>
          </button>
        </Transition>
        <Transition name="tb-arrow-fade">
          <button v-show="ribbonCanScrollRight" type="button" class="tb-ribbon__arrow tb-ribbon__arrow--right" title="向右滚动" aria-label="向右滚动工具栏" @click="scrollRibbonToolbar(1)">
            <el-icon><CaretRight /></el-icon>
          </button>
        </Transition>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
// WPS 式选项卡工具栏（阶段1 分散化）：纯模板 + 滚动箭头交互。
// 激活态/回显与命令回调经单一 st 上下文（RibbonContext）下发，本组件不持有
// 编辑器状态；宿主级命令（保存/导出/右侧面板/沉浸模式等）以同名事件 re-emit，
// 由 GovTiptapEditor 转发给宿主。常量与手绘图标来自 ribbonKit，功能区样式在
// ribbon-shared.css（全局，teleport 弹层依赖）。
import { ref, watch, nextTick, onMounted, onBeforeUnmount } from 'vue'
import { ArrowDown, RefreshLeft, RefreshRight, Picture, Minus, Brush, Search, Back, Back as BackIcon, Right, Menu, Check as CheckIcon, Close as CloseIcon, Refresh, EditPen, Lock, FullScreen, Setting, Delete, Grid, Scissor, CopyDocument, DocumentCopy as ClipboardIcon, Calendar, DocumentChecked, CaretLeft, CaretRight } from '@element-plus/icons-vue'
import { ArrowUpDown, Bot, CloudUpload, Columns3, Droplets, Eraser, FileText, ListChecks, Paintbrush, RectangleHorizontal, RectangleVertical, Ruler, WandSparkles } from 'lucide-vue-next'
import {
  BoldIcon,
  ItalicIcon,
  UnderlineIcon,
  StrikethroughIcon,
  QuoteIcon,
  FormatPainterIcon,
  AlignLeftIcon,
  AlignCenterIcon,
  AlignRightIcon,
  AlignJustifyIcon,
  AlignDistributeIcon,
  TableGridIcon,
  TableHeaderIcon,
  TableRowAddAboveIcon,
  TableRowAddBelowIcon,
  TableColumnAddLeftIcon,
  TableColumnAddRightIcon,
  TableRowDeleteIcon,
  TableColumnDeleteIcon,
  CellAlignTopIcon,
  CellAlignMiddleIcon,
  CellAlignBottomIcon,
  DistributeRowsIcon,
  DistributeColsIcon,
  AutofitWindowIcon,
  AutofitContentIcon,
  TransposeIcon,
  LinkIcon,
  SelectAllIcon,
  SaveIcon,
  BottomBarIcon,
  HeaderFooterIcon,
  RedHeaderIcon,
  PageNumberIcon,
  ReviewIcon,
  CommentIcon,
  VersionHistoryIcon,
  OutlineIcon,
  ArrowRightDownIcon,
  BulletListIcon,
  NumberedListIcon,
  IndentDecreaseIcon,
  IndentIncreaseIcon,
  CodeBlockIcon,
} from './ribbonKit'
import { BULLET_LIST_STYLES, ORDERED_LIST_STYLES, MARGIN_PRESETS, PAPER_SIZE_PRESETS, PAGE_BACKGROUND_COLORS, PAGE_NUMBER_FORMAT_OPTIONS, TABLE_SHADE_COLORS, TABLE_BORDER_WIDTHS, TABLE_BORDER_COLORS, TABLE_BORDER_PRESETS, IMAGE_BORDER_STYLES, IMAGE_BORDER_WIDTHS, IMAGE_BORDER_COLORS, cmFromMm } from './ribbonKit'
import { FONT_FAMILIES, FONT_SIZES, HEADINGS, LINE_HEIGHTS, TEXT_COLOR_PRESETS, HIGHLIGHT_COLOR_PRESETS } from '../../../utils/fontEcho'
import { FORMAT_PROFILE_LABEL, FORMAT_CATEGORY_LABEL } from '../formatCheck'
import { createPopperZoomOptions } from '@zhishu/editor/utils/popperZoom'
import ColorPanel from './ColorPanel.vue'
import TableGridPicker from './TableGridPicker.vue'
import SymbolPalette from './SymbolPalette.vue'
import type { RibbonContext } from './ribbonContext'

const props = defineProps<{ st: RibbonContext }>()

const emit = defineEmits<{
  (e: 'back-list'): void
  (e: 'save-doc'): void
  (e: 'finalize-doc'): void
  (e: 'update:doc-title', value: string): void
  (e: 'request-page-layout'): void
  (e: 'open-red-header'): void
  (e: 'set-numbering-mode', mode: 'restart' | 'continue'): void
  (e: 'toggle-review'): void
  (e: 'update:track-mode', value: boolean): void
  (e: 'update:view-mode', value: 'markup' | 'final'): void
  (e: 'accept-all-changes'): void
  (e: 'reject-all-changes'): void
  (e: 'toggle-outline'): void
  (e: 'open-right-panel', panel: 'rewrite' | 'props' | 'versions'): void
  (e: 'toggle-immersive'): void
  (e: 'toggle-status-bar'): void
  (e: 'update:text-color-open', value: boolean): void
  (e: 'update:highlight-color-open', value: boolean): void
  (e: 'update:link-popover-open', value: boolean): void
  (e: 'update:link-url', value: string): void
  (e: 'update:doc-stats-open', value: boolean): void
  (e: 'update:image-border-open', value: boolean): void
}>()

// popper 相对缩放补偿（根级 zoom 适配体系），全工具栏弹层共用
const popperZoomOptions = createPopperZoomOptions()

// ── 功能区横向滚动（窄屏不换行）：悬浮箭头按滚动位置显隐，尽头隐藏 ──
const ribbonBodyEl = ref<HTMLElement | null>(null)
const ribbonCanScrollLeft = ref(false)
const ribbonCanScrollRight = ref(false)
let ribbonResizeObserver: ResizeObserver | null = null

function updateRibbonScrollState() {
  const el = ribbonBodyEl.value
  if (!el) return
  const max = el.scrollWidth - el.clientWidth
  // 阈值取 >0（原 >1）：根 zoom 缩放下亚像素舍入可能只差 1px，视觉上末位按钮已被
  // 裁掉半格而判定仍认为无溢出、箭头不出现——宁可多显示一次箭头也不漏报
  ribbonCanScrollLeft.value = max > 0 && el.scrollLeft > 0
  ribbonCanScrollRight.value = max > 0 && el.scrollLeft < max
}

function scrollRibbonToolbar(dir: 1 | -1) {
  const el = ribbonBodyEl.value
  if (!el) return
  el.scrollBy({ left: dir * Math.max(200, Math.round(el.clientWidth * 0.8)), behavior: 'smooth' })
}

function onRibbonWheel(event: WheelEvent) {
  // 功能区没有纵向滚动语义：竖直滚轮转横向滚动；触控板横向（deltaX）原样叠加
  const el = ribbonBodyEl.value
  if (!el) return
  if (el.scrollWidth - el.clientWidth <= 1) return
  const delta = Math.abs(event.deltaX) > Math.abs(event.deltaY) ? event.deltaX : event.deltaY
  if (delta) {
    el.scrollLeft += delta
    event.preventDefault()
  }
}

// 切页签回到行首并重算箭头（不同页签内容宽度不同）
watch(
  () => props.st.activeTab,
  () => {
    if (ribbonBodyEl.value) ribbonBodyEl.value.scrollLeft = 0
    nextTick(updateRibbonScrollState)
  },
)

onMounted(() => {
  if (typeof ResizeObserver !== 'undefined' && ribbonBodyEl.value) {
    ribbonResizeObserver = new ResizeObserver(updateRibbonScrollState)
    ribbonResizeObserver.observe(ribbonBodyEl.value)
  }
})

onBeforeUnmount(() => {
  ribbonResizeObserver?.disconnect()
  ribbonResizeObserver = null
})
</script>
