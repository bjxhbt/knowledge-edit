<template>
  <!-- WPS 式选项卡工具栏（表格版）：结构与交互规则照抄 GovTiptapEditor 的 tb-ribbon——
       左列「返回列表」竖排大按钮（带文件菜单）、左对齐页签（开始/插入/数据/视图）、
       页签行内嵌文档标题区与右端 actions 注入口、分组两行排布、窄屏横向滚动。
       按钮动作全部驱动 Univer Facade API / 命令（自带 ribbon 已在 univerSetup 关闭）。 -->
  <div class="tb-ribbon" :class="{ 'tb-ribbon--sheet': true }" role="toolbar" aria-label="表格编辑工具栏">
    <div class="tb-ribbon__bigcol" :class="{ 'tb-ribbon__bigcol--embed': embedMode }">
      <button v-if="!embedMode" type="button" class="tb-big-btn tb-big-btn--file" title="返回列表" @click="emit('back-list')">
        <el-icon class="tb-big-btn__icon"><ArrowLeft /></el-icon>
        <span class="tb-big-btn__label">返回<br />列表</span>
      </button>
      <el-dropdown trigger="click" placement="right-start" @command="onFileMenuCommand" :popper-options="popperZoomOptions">
        <!-- 嵌入模式没有列表可返回：文件操作直接以大按钮呈现（与文档编辑器嵌入态同规则） -->
        <button v-if="!embedMode" type="button" class="tb-big-btn__menu" title="文件操作" aria-label="文件操作">
          <el-icon><ChevronDown /></el-icon>
        </button>
        <button v-else type="button" class="tb-big-btn tb-big-btn--file" title="文件操作（保存 / 导出）" aria-label="文件操作">
          <el-icon class="tb-big-btn__icon"><FileText /></el-icon>
          <span class="tb-big-btn__label">文件</span>
        </button>
        <template #dropdown>
          <el-dropdown-menu>
            <el-dropdown-item v-if="showSave !== false" command="save" :disabled="fileSaveDisabled">保存</el-dropdown-item>
            <el-dropdown-item command="export">导出 XLSX</el-dropdown-item>
            <el-dropdown-item v-if="canManage" command="manage-permissions" divided>协作权限…</el-dropdown-item>
            <!-- 嵌入模式：菜单尾部的静默提示，只交代编辑器的使用方式，不提内容来源 -->
            <el-dropdown-item v-if="embedMode" disabled class="tb-menu-note">修改后请记得保存或导出</el-dropdown-item>
          </el-dropdown-menu>
        </template>
      </el-dropdown>
    </div>

    <div class="tb-ribbon__main">
      <div class="tb-ribbon__tabs" role="tablist" aria-label="工具栏分类">
        <button v-for="tab in RIBBON_TABS" :key="tab.key" type="button" class="tb-ribbon__tab" :class="{ 'is-active': activeTab === tab.key }" role="tab" :aria-selected="activeTab === tab.key" @click="onRibbonTabClick(tab.key)">{{ tab.name }}</button>
        <!-- 文档名：常驻页签行，竖线与页签分区；铅笔图标 + 输入框底纹示意可编辑（锁定态换锁图标） -->
        <div v-if="title !== undefined" class="tb-ribbon__title-zone" :class="{ 'is-locked': titleDisabled }">
          <el-icon class="tb-ribbon__title-icon"><PenLine v-if="!titleDisabled" /><Lock v-else /></el-icon>
          <input :value="title" class="tb-ribbon__doc-title" placeholder="输入表格标题" :disabled="titleDisabled" :title="titleDisabled ? '表格标题（当前不可编辑）' : '点击修改表格名，回车确认'" @input="emit('update:title', ($event.target as HTMLInputElement).value)" @keydown.enter.prevent="($event.target as HTMLInputElement).blur()" />
        </div>
        <!-- 宿主动作区（页签行最右端）：协同在线人数等页面级动作注入点 -->
        <div v-if="$slots.actions" class="tb-ribbon__actions">
          <slot name="actions" />
        </div>
      </div>

      <div class="tb-ribbon__body-zone" :class="{ 'is-fade-l': ribbonCanScrollLeft, 'is-fade-r': ribbonCanScrollRight }">
        <div ref="ribbonBodyEl" class="tb-ribbon__body" role="tabpanel" @scroll="updateRibbonScrollState" @wheel="onRibbonWheel">
          <!-- ====== 开始 ====== -->
          <template v-if="activeTab === 'start'">
            <button v-if="showSave !== false" type="button" class="tb-big-btn" :disabled="gridDisabled || !canSave" :title="canSave ? '保存 Ctrl+S' : '当前不可保存'" @click="emit('save')">
              <el-icon class="tb-big-btn__icon" :class="{ 'is-loading': saving }"><Save /></el-icon>
              <span class="tb-big-btn__label">{{ saving ? '保存中…' : '保存' }}</span>
            </button>
            <div class="tb-toolbar-section" role="group" aria-label="编辑">
              <div class="tb-toolbar-section__rows">
                <div class="tb-row">
                  <el-button-group class="tb-tool-group" aria-label="撤销与重做">
                    <el-button class="tb-icon-btn" size="small" :disabled="gridDisabled" title="撤销" @click="runCmd('univer.command.undo')"
                      ><el-icon><Undo2 /></el-icon
                    ></el-button>
                    <el-button class="tb-icon-btn" size="small" :disabled="gridDisabled" title="重做" @click="runCmd('univer.command.redo')"
                      ><el-icon><Redo2 /></el-icon
                    ></el-button>
                  </el-button-group>
                </div>
                <div class="tb-row">
                  <el-button class="tb-pill-btn" size="small" :disabled="gridDisabled" title="清除选区的字体、填充、边框等格式（保留内容）" @click="runCmd('sheet.command.clear-selection-format')"
                    ><el-icon><Eraser /></el-icon>清除格式</el-button
                  >
                </div>
              </div>
            </div>
            <div class="tb-toolbar-section" role="group" aria-label="字体与样式">
              <div class="tb-toolbar-section__rows">
                <div class="tb-row">
                  <el-select :model-value="st.fontFamily" size="small" class="tb-select tb-font" placeholder="字体" :disabled="gridDisabled" @change="onFontFamily" :popper-options="popperZoomOptions">
                    <el-option v-for="f in TABLE_FONTS" :key="f.value" :label="f.name" :value="f.value" />
                  </el-select>
                  <el-select :model-value="st.fontSize" size="small" class="tb-select tb-size" placeholder="字号" :disabled="gridDisabled" @change="onFontSize" :popper-options="popperZoomOptions">
                    <el-option v-for="sz in TABLE_SIZES" :key="sz" :label="String(sz)" :value="sz" />
                  </el-select>
                </div>
                <div class="tb-row">
                  <el-button-group class="tb-tool-group" aria-label="文字样式">
                    <el-button class="tb-icon-btn" size="small" :disabled="gridDisabled" :type="st.bold ? 'primary' : 'default'" :aria-pressed="st.bold" aria-label="加粗" title="加粗 Ctrl+B" @click="toggleBold"
                      ><el-icon><Bold /></el-icon
                    ></el-button>
                    <el-button class="tb-icon-btn" size="small" :disabled="gridDisabled" :type="st.italic ? 'primary' : 'default'" :aria-pressed="st.italic" aria-label="斜体" title="斜体 Ctrl+I" @click="toggleItalic"
                      ><el-icon><Italic /></el-icon
                    ></el-button>
                    <el-button class="tb-icon-btn" size="small" :disabled="gridDisabled" :type="st.underline ? 'primary' : 'default'" :aria-pressed="st.underline" aria-label="下划线" title="下划线 Ctrl+U" @click="toggleUnderline"
                      ><el-icon><Underline /></el-icon
                    ></el-button>
                    <el-button class="tb-icon-btn" size="small" :disabled="gridDisabled" :type="st.strike ? 'primary' : 'default'" :aria-pressed="st.strike" aria-label="删除线" title="删除线" @click="toggleStrike"
                      ><el-icon><Strikethrough /></el-icon
                    ></el-button>
                  </el-button-group>
                  <el-popover v-model:visible="fontColorOpen" placement="bottom-start" trigger="click" :width="224" :popper-options="popperZoomOptions">
                    <template #reference>
                      <button ref="fontColorBtnRef" type="button" class="tb-color-btn" :class="{ 'is-active': !!st.fontColor }" :disabled="gridDisabled" aria-label="字体颜色" aria-haspopup="true">
                        <span class="tb-color-btn__core">
                          <span class="tb-color-btn__icon">A</span>
                          <span class="tb-color-btn__bar" :style="{ background: st.fontColor || 'var(--color-text-primary)' }"></span>
                        </span>
                        <el-icon class="tb-color-btn__arrow"><ChevronDown /></el-icon>
                      </button>
                    </template>
                    <div class="tb-color-popover" @keydown.esc.stop.prevent="fontColorOpen = false">
                      <div class="tb-color-popover__title">字体颜色</div>
                      <div ref="fontColorGridRef" class="tb-color-grid" role="radiogroup" aria-label="字体颜色选项">
                        <button v-for="color in TEXT_COLOR_PRESETS" :key="color" type="button" class="tb-color-swatch" role="radio" :aria-checked="st.fontColor === color" :class="{ 'is-selected': st.fontColor === color }" :style="{ background: color }" :aria-label="`字体颜色 ${colorName(color)}`" @click="selectFontColor(color)" />
                      </div>
                      <div class="tb-color-popover__footer">
                        <button type="button" class="tb-color-auto" @click="selectFontColor('')">自动</button>
                        <el-color-picker :model-value="st.fontColor || undefined" size="small" :show-alpha="false" :predefine="TEXT_COLOR_PRESETS" aria-label="更多字体颜色" @change="selectFontColor" />
                      </div>
                    </div>
                  </el-popover>
                  <el-popover v-model:visible="bgColorOpen" placement="bottom-start" trigger="click" :width="224" :popper-options="popperZoomOptions">
                    <template #reference>
                      <button ref="bgColorBtnRef" type="button" class="tb-color-btn" :class="{ 'is-active': !!st.bgColor }" :disabled="gridDisabled" aria-label="填充色" aria-haspopup="true">
                        <span class="tb-color-btn__core">
                          <span class="tb-color-btn__icon"
                            ><el-icon><PaintBucket /></el-icon
                          ></span>
                          <span class="tb-color-btn__bar" :style="{ background: st.bgColor || 'transparent' }"></span>
                        </span>
                        <el-icon class="tb-color-btn__arrow"><ChevronDown /></el-icon>
                      </button>
                    </template>
                    <div class="tb-color-popover" @keydown.esc.stop.prevent="bgColorOpen = false">
                      <div class="tb-color-popover__title">填充色</div>
                      <div ref="bgColorGridRef" class="tb-color-grid" role="radiogroup" aria-label="填充色选项">
                        <button v-for="color in HIGHLIGHT_COLOR_PRESETS" :key="color" type="button" class="tb-color-swatch" role="radio" :aria-checked="st.bgColor === color" :class="{ 'is-selected': st.bgColor === color }" :style="{ background: color }" :aria-label="`填充色 ${colorName(color)}`" @click="selectBgColor(color)" />
                      </div>
                      <div class="tb-color-popover__footer">
                        <button type="button" class="tb-color-auto" @click="selectBgColor('')">无填充</button>
                        <el-color-picker :model-value="st.bgColor || undefined" size="small" :show-alpha="false" :predefine="HIGHLIGHT_COLOR_PRESETS" aria-label="更多填充色" @change="selectBgColor" />
                      </div>
                    </div>
                  </el-popover>
                </div>
              </div>
            </div>
            <div class="tb-toolbar-section" role="group" aria-label="对齐、换行与合并">
              <div class="tb-toolbar-section__rows">
                <div class="tb-row">
                  <el-button-group class="tb-tool-group" aria-label="水平对齐">
                    <el-button class="tb-icon-btn" size="small" :disabled="gridDisabled" :type="st.hAlign === 'left' ? 'primary' : 'default'" title="水平左对齐" @click="setHAlign('left')"
                      ><el-icon><AlignLeft /></el-icon
                    ></el-button>
                    <el-button class="tb-icon-btn" size="small" :disabled="gridDisabled" :type="st.hAlign === 'center' ? 'primary' : 'default'" title="水平居中" @click="setHAlign('center')"
                      ><el-icon><AlignCenter /></el-icon
                    ></el-button>
                    <el-button class="tb-icon-btn" size="small" :disabled="gridDisabled" :type="st.hAlign === 'right' ? 'primary' : 'default'" title="水平右对齐" @click="setHAlign('right')"
                      ><el-icon><AlignRight /></el-icon
                    ></el-button>
                  </el-button-group>
                  <el-button class="tb-pill-btn" size="small" :disabled="gridDisabled" :type="st.wrap ? 'primary' : 'default'" :aria-pressed="st.wrap" title="自动换行" @click="toggleWrap"
                    ><el-icon><WrapText /></el-icon>换行</el-button
                  >
                </div>
                <div class="tb-row">
                  <el-button-group class="tb-tool-group" aria-label="垂直对齐">
                    <el-button class="tb-icon-btn" size="small" :disabled="gridDisabled" :type="st.vAlign === 'top' ? 'primary' : 'default'" title="顶端对齐" @click="setVAlign('top')"
                      ><el-icon><AlignVerticalJustifyStart /></el-icon
                    ></el-button>
                    <el-button class="tb-icon-btn" size="small" :disabled="gridDisabled" :type="st.vAlign === 'middle' ? 'primary' : 'default'" title="垂直居中" @click="setVAlign('middle')"
                      ><el-icon><AlignVerticalJustifyCenter /></el-icon
                    ></el-button>
                    <el-button class="tb-icon-btn" size="small" :disabled="gridDisabled" :type="st.vAlign === 'bottom' ? 'primary' : 'default'" title="底端对齐" @click="setVAlign('bottom')"
                      ><el-icon><AlignVerticalJustifyEnd /></el-icon
                    ></el-button>
                  </el-button-group>
                  <el-dropdown trigger="click" :popper-options="popperZoomOptions" @command="onMergeCommand">
                    <button type="button" class="tb-pill-btn" :disabled="gridDisabled" title="合并与取消合并单元格" aria-label="合并与取消合并单元格">
                      <el-icon><TableCellsMerge /></el-icon>合并<el-icon class="tb-color-btn__arrow"><ChevronDown /></el-icon>
                    </button>
                    <template #dropdown>
                      <el-dropdown-menu>
                        <el-dropdown-item command="merge">合并单元格</el-dropdown-item>
                        <el-dropdown-item command="unmerge">取消合并</el-dropdown-item>
                      </el-dropdown-menu>
                    </template>
                  </el-dropdown>
                </div>
              </div>
            </div>
            <div class="tb-toolbar-section" role="group" aria-label="边框与格式">
              <div class="tb-toolbar-section__cols">
                <el-dropdown trigger="click" :popper-options="popperZoomOptions" @command="setBorder">
                  <button type="button" class="tb-big-btn" :disabled="gridDisabled" title="设置选区边框" aria-label="设置选区边框">
                    <el-icon class="tb-big-btn__icon"><Grid2x2 /></el-icon>
                    <span class="tb-big-btn__label">边框</span>
                  </button>
                  <template #dropdown>
                    <el-dropdown-menu>
                      <el-dropdown-item command="all">全边框</el-dropdown-item>
                      <el-dropdown-item command="outside">外边框</el-dropdown-item>
                      <el-dropdown-item command="inside">内边框</el-dropdown-item>
                      <el-dropdown-item command="none">无边框</el-dropdown-item>
                    </el-dropdown-menu>
                  </template>
                </el-dropdown>
                <div class="tb-col">
                  <el-button class="tb-pill-btn" size="small" :disabled="gridDisabled" title="设置数字格式（数值 / 百分比 / 货币 / 日期）" @click="runCmd('sheet.operation.open.numfmt.panel')"
                    ><el-icon><Hash /></el-icon>数字格式</el-button
                  >
                  <el-button class="tb-pill-btn" size="small" :disabled="gridDisabled" title="为选中单元格插入超链接" @click="runCmd('sheet.operation.insert-hyper-link')"
                    ><el-icon><Link /></el-icon>超链接</el-button
                  >
                </div>
              </div>
            </div>
            <div class="tb-toolbar-section" role="group" aria-label="行列">
              <div class="tb-toolbar-section__rows">
                <div class="tb-row">
                  <el-dropdown trigger="click" :popper-options="popperZoomOptions" @command="onRowInsertCommand">
                    <button type="button" class="tb-pill-btn" :disabled="gridDisabled" title="插入行" aria-label="插入行">
                      <el-icon><Rows3 /></el-icon>插入行<el-icon class="tb-color-btn__arrow"><ChevronDown /></el-icon>
                    </button>
                    <template #dropdown>
                      <el-dropdown-menu>
                        <el-dropdown-item command="above">在上方插入行</el-dropdown-item>
                        <el-dropdown-item command="below">在下方插入行</el-dropdown-item>
                      </el-dropdown-menu>
                    </template>
                  </el-dropdown>
                  <el-dropdown trigger="click" :popper-options="popperZoomOptions" @command="onColumnInsertCommand">
                    <button type="button" class="tb-pill-btn" :disabled="gridDisabled" title="插入列" aria-label="插入列">
                      <el-icon><Columns3 /></el-icon>插入列<el-icon class="tb-color-btn__arrow"><ChevronDown /></el-icon>
                    </button>
                    <template #dropdown>
                      <el-dropdown-menu>
                        <el-dropdown-item command="left">在左侧插入列</el-dropdown-item>
                        <el-dropdown-item command="right">在右侧插入列</el-dropdown-item>
                      </el-dropdown-menu>
                    </template>
                  </el-dropdown>
                </div>
                <div class="tb-row">
                  <el-button class="tb-pill-btn" size="small" :disabled="gridDisabled" title="删除选区覆盖的行" @click="deleteSelectedRows"
                    ><el-icon><Rows3 /></el-icon>删除行</el-button
                  >
                  <el-button class="tb-pill-btn" size="small" :disabled="gridDisabled" title="删除选区覆盖的列" @click="deleteSelectedColumns"
                    ><el-icon><Columns3 /></el-icon>删除列</el-button
                  >
                </div>
              </div>
            </div>
            <div class="tb-toolbar-section" role="group" aria-label="数据">
              <div class="tb-toolbar-section__cols">
                <button type="button" class="tb-big-btn" :disabled="gridDisabled" title="对选区开启 / 关闭筛选" @click="runCmd('sheet.command.smart-toggle-filter')">
                  <el-icon class="tb-big-btn__icon"><Filter /></el-icon>
                  <span class="tb-big-btn__label">筛选</span>
                </button>
                <div class="tb-col">
                  <el-button class="tb-pill-btn" size="small" :disabled="gridDisabled" title="按当前列升序排序（整行联动）" @click="sortByActiveColumn('asc')"
                    ><el-icon><ArrowUpNarrowWide /></el-icon>升序</el-button
                  >
                  <el-button class="tb-pill-btn" size="small" :disabled="gridDisabled" title="按当前列降序排序（整行联动）" @click="sortByActiveColumn('desc')"
                    ><el-icon><ArrowDownWideNarrow /></el-icon>降序</el-button
                  >
                </div>
              </div>
            </div>
            <!-- 查找替换：锚定开始页签最右缘的大按钮（聚簇布局的右端锚点） -->
            <button type="button" class="tb-big-btn tb-big-btn--find" style="margin-left: auto" :disabled="gridDisabled" title="查找并替换单元格内容" @click="runCmd('ui.operation.open-find-dialog')">
              <el-icon class="tb-big-btn__icon"><Search /></el-icon>
              <span class="tb-big-btn__label">查找替换</span>
            </button>
          </template>
          <!-- ====== 数据 ====== -->
          <template v-else-if="activeTab === 'data'">
            <div class="tb-toolbar-section" role="group" aria-label="排序与筛选">
              <div class="tb-toolbar-section__rows">
                <div class="tb-row">
                  <el-dropdown trigger="click" @command="(o: SortOrder) => sortByActiveColumn(o)">
                    <button type="button" class="tb-big-btn" :disabled="gridDisabled" title="按当前列排序（整行联动）">
                      <el-icon class="tb-big-btn__icon"><ArrowUpDown /></el-icon>
                      <span class="tb-big-btn__label">排序</span>
                    </button>
                    <template #dropdown>
                      <el-dropdown-menu>
                        <el-dropdown-item command="asc"
                          ><el-icon><ArrowUpNarrowWide /></el-icon><span>升序</span></el-dropdown-item
                        >
                        <el-dropdown-item command="desc"
                          ><el-icon><ArrowDownWideNarrow /></el-icon><span>降序</span></el-dropdown-item
                        >
                      </el-dropdown-menu>
                    </template>
                  </el-dropdown>
                  <el-dropdown trigger="click" @command="onFilterCommand">
                    <button type="button" class="tb-big-btn" :disabled="gridDisabled" title="筛选：开启 / 关闭，或清除筛选条件">
                      <el-icon class="tb-big-btn__icon"><Filter /></el-icon>
                      <span class="tb-big-btn__label">筛选</span>
                    </button>
                    <template #dropdown>
                      <el-dropdown-menu>
                        <el-dropdown-item command="toggle"
                          ><el-icon><Filter /></el-icon><span>开启 / 关闭筛选</span></el-dropdown-item
                        >
                        <el-dropdown-item command="clear"
                          ><el-icon><Eraser /></el-icon><span>清除筛选</span></el-dropdown-item
                        >
                      </el-dropdown-menu>
                    </template>
                  </el-dropdown>
                </div>
              </div>
            </div>
            <div class="tb-toolbar-section" role="group" aria-label="数据工具">
              <div class="tb-toolbar-section__rows">
                <div class="tb-row">
                  <button type="button" class="tb-big-btn" :disabled="gridDisabled" title="打开条件格式规则面板" @click="runCmd('sheet.operation.open.conditional.formatting.panel')">
                    <el-icon class="tb-big-btn__icon"><Highlighter /></el-icon>
                    <span class="tb-big-btn__label">条件格式</span>
                  </button>
                  <button type="button" class="tb-big-btn" :disabled="gridDisabled" title="文本分列（按选区分列）" @click="runCmd('sheet.command.split-text-to-columns')">
                    <el-icon class="tb-big-btn__icon"><Split /></el-icon>
                    <span class="tb-big-btn__label">分列</span>
                  </button>
                </div>
              </div>
            </div>
          </template>

          <!-- ====== 视图 ====== -->
          <template v-else-if="activeTab === 'view'">
            <div class="tb-toolbar-section" role="group" aria-label="冻结">
              <div class="tb-toolbar-section__rows">
                <div class="tb-row">
                  <el-dropdown trigger="click" @command="onFreezeCommand">
                    <button type="button" class="tb-big-btn" :class="{ 'is-on': st.frozenRow || st.frozenCol }" :disabled="gridDisabled" title="冻结首行 / 首列，或取消冻结">
                      <el-icon class="tb-big-btn__icon"><Snowflake /></el-icon>
                      <span class="tb-big-btn__label">冻结</span>
                    </button>
                    <template #dropdown>
                      <el-dropdown-menu>
                        <el-dropdown-item command="row" :disabled="st.frozenRow"
                          ><el-icon><Snowflake /></el-icon><span>冻结首行</span></el-dropdown-item
                        >
                        <el-dropdown-item command="col" :disabled="st.frozenCol"
                          ><el-icon><Snowflake /></el-icon><span>冻结首列</span></el-dropdown-item
                        >
                        <el-dropdown-item command="clear" divided :disabled="!st.frozenRow && !st.frozenCol"
                          ><el-icon><Eraser /></el-icon><span>取消冻结</span></el-dropdown-item
                        >
                      </el-dropdown-menu>
                    </template>
                  </el-dropdown>
                </div>
              </div>
            </div>
          </template>
        </div>
        <!-- 窄屏横向滚动悬浮箭头：按滚动位置显隐，尽头隐藏（与文档工具栏同规则） -->
        <transition name="tb-arrow-fade">
          <button v-if="ribbonCanScrollLeft" type="button" class="tb-ribbon__arrow tb-ribbon__arrow--left" aria-label="向左滚动工具栏" @click="scrollRibbonToolbar(-1)">
            <el-icon><ChevronLeft /></el-icon>
          </button>
        </transition>
        <transition name="tb-arrow-fade">
          <button v-if="ribbonCanScrollRight" type="button" class="tb-ribbon__arrow tb-ribbon__arrow--right" aria-label="向右滚动工具栏" @click="scrollRibbonToolbar(1)">
            <el-icon><ChevronRight /></el-icon>
          </button>
        </transition>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
// 表格版 WPS 工具栏：纯 UI 壳 + Univer Facade 驱动。所有动作在点击时实时取
// api.getActiveWorkbook()/getActiveRange()（不缓存 Univer 对象——协同快照压缩会整套重建），
// 状态回显靠 FWorkbook.onSelectionChange/onCommandExecuted 触发 refreshState。
import { nextTick, onBeforeUnmount, onMounted, reactive, ref, watch, computed } from 'vue'
import type { FUniver } from '@univerjs/core/facade'
import { BorderType, BorderStyleTypes } from '@univerjs/core'
import { AlignCenter, AlignLeft, AlignRight, AlignVerticalJustifyCenter, AlignVerticalJustifyEnd, AlignVerticalJustifyStart, ArrowDownWideNarrow, ArrowLeft, ArrowUpDown, ArrowUpNarrowWide, Bold, ChevronDown, ChevronLeft, ChevronRight, Columns3, Eraser, FileText, Filter, Grid2x2, Hash, Highlighter, Italic, Link, Lock, PaintBucket, PenLine, Redo2, Rows3, Save, Search, Split, Snowflake, Strikethrough, TableCellsMerge, Underline, Undo2, WrapText } from 'lucide-vue-next'
import { ElMessage, ElMessageBox } from 'element-plus'
import { popperZoomOptions } from '@zhishu/editor/utils/popperZoom'
import { HIGHLIGHT_COLOR_PRESETS, TEXT_COLOR_PRESETS } from '@zhishu/editor/utils/fontEcho'
import '@zhishu/editor/components/editor/ribbon-shared.css'

const props = defineProps<{
  /** Univer Facade 实例：宿主在 createSheetUniver 后传入（shallowRef 传递，严禁深代理） */
  api: FUniver | null
  /** 嵌入模式：无「返回列表」，文件操作以大按钮呈现（与文档编辑器嵌入态同规则） */
  embedMode?: boolean
  /** 网格不可用（未 sync / 权限拦截）时禁用全部功能按钮 */
  disabled?: boolean
  /** 表格标题（v-model:title）；缺省不渲染标题区（嵌入页标题自理时用） */
  title?: string
  titleDisabled?: boolean
  /** 保存中（保存按钮 loading 文案） */
  saving?: boolean
  canSave?: boolean
  /** 协同快照压缩重建工作簿后由宿主递增：强制重挂选区状态钩子（unitId 不变须外部信号） */
  workbookVersion?: number
  /** 创建者入口：显示「协作权限管理」按钮（整表/行/列编辑白名单） */
  canManage?: boolean
  /** 保存入口开关（默认显示）：协同模式传 false——数据实时持久化，无保存概念 */
  showSave?: boolean
}>()

const emit = defineEmits<{
  (e: 'update:title', value: string): void
  (e: 'back-list'): void
  (e: 'save'): void
  (e: 'file-command', command: 'save' | 'export'): void
  (e: 'manage-permissions'): void
}>()

// 表格字体/字号选项：与文档编辑器的 pt 字符串语义不同，表格 fs 是纯数字；
// 字体含 Arial（Univer 渲染默认，未显式设置字体的格子按 Arial 回显）
const TABLE_FONTS = [
  { name: '宋体', value: '宋体' },
  { name: '黑体', value: '黑体' },
  { name: '楷体', value: '楷体' },
  { name: '仿宋', value: '仿宋' },
  { name: '微软雅黑', value: '微软雅黑' },
  { name: '等线', value: '等线' },
  { name: 'Arial', value: 'Arial' },
]
const TABLE_SIZES = [9, 10, 11, 12, 14, 16, 18, 20, 24, 28, 36]

const gridDisabled = computed(() => props.disabled === true || !props.api)
const fileSaveDisabled = computed(() => props.canSave === false || props.saving === true)

// ── 页签（文档工具栏同款交互：切换回到行首并重算箭头） ──
// 三页签收敛（评审 P1）：插入页签空巢——超链接/行列操作并入开始；冻结留在视图
const RIBBON_TABS = [
  { key: 'start', name: '开始' },
  { key: 'data', name: '数据' },
  { key: 'view', name: '视图' },
] as const
type RibbonTabKey = (typeof RIBBON_TABS)[number]['key']
const activeTab = ref<RibbonTabKey>('start')
function onRibbonTabClick(key: RibbonTabKey) {
  activeTab.value = key
}

// ── 功能区横向滚动（窄屏不换行）：照抄文档工具栏规则 ──
const ribbonBodyEl = ref<HTMLElement | null>(null)
const ribbonCanScrollLeft = ref(false)
const ribbonCanScrollRight = ref(false)
let ribbonResizeObserver: ResizeObserver | null = null

function updateRibbonScrollState() {
  const el = ribbonBodyEl.value
  if (!el) return
  const max = el.scrollWidth - el.clientWidth
  // 阈值取 >0（原 >1）：根 zoom 缩放下亚像素舍入可能只差 1px，视觉上末位按钮已被
  // 裁掉半格而判定仍认为无溢出、箭头不出现（与文档编辑器 EditorRibbon 同步修）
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

watch(activeTab, () => {
  if (ribbonBodyEl.value) ribbonBodyEl.value.scrollLeft = 0
  nextTick(updateRibbonScrollState)
})

onMounted(() => {
  nextTick(updateRibbonScrollState)
  ribbonResizeObserver = new ResizeObserver(updateRibbonScrollState)
  if (ribbonBodyEl.value) ribbonResizeObserver.observe(ribbonBodyEl.value)
})

onBeforeUnmount(() => {
  ribbonResizeObserver?.disconnect()
  ribbonResizeObserver = null
  detachStateHooks()
})

// ── 文件菜单（返回列表 / 保存 / 导出经宿主处理） ──
function onFileMenuCommand(command: 'save' | 'export' | 'manage-permissions') {
  if (command === 'save') emit('save')
  else if (command === 'manage-permissions') emit('manage-permissions')
  else emit('file-command', 'export')
}

// ── 状态回显：选区/命令变化时重读活动单元格样式 ──
const st = reactive({
  bold: false,
  italic: false,
  underline: false,
  strike: false,
  fontFamily: null as string | null,
  fontSize: null as number | null,
  fontColor: null as string | null,
  bgColor: null as string | null,
  hAlign: null as 'left' | 'center' | 'right' | null,
  vAlign: null as 'top' | 'middle' | 'bottom' | null,
  wrap: false,
  frozenRow: false,
  frozenCol: false,
})

// 钩子重挂判重必须用稳定的 unitId：getActiveWorkbook() 每次调用都返回新的 FWorkbook
// 包装对象（_injector.createInstance），按对象身份比较会「每次刷新都重挂」；而
// onSelectionChange 底层 selectionMoveEnd$ 是 BehaviorSubject，订阅即回放当前值——
// 若回放触发的 refreshState 又去重挂，就是同步死循环（挂→回放→刷新→再挂→…），
// 直接把浏览器内存打爆。故重挂只能由外部事件触发：api 变更 / workbookVersion 递增。
let hookedUnitId: string | null = null
let stateDisposables: Array<{ dispose: () => void }> = []

function detachStateHooks() {
  stateDisposables.forEach(d => d.dispose())
  stateDisposables = []
  hookedUnitId = null
}

function syncHooks() {
  const fw = props.api?.getActiveWorkbook() ?? null
  if (!fw) {
    detachStateHooks()
    return
  }
  const unitId = fw.getId()
  if (hookedUnitId === unitId && stateDisposables.length > 0) return
  detachStateHooks()
  hookedUnitId = unitId
  try {
    stateDisposables.push(fw.onSelectionChange(() => refreshState()))
    stateDisposables.push(fw.onCommandExecuted(() => refreshState()))
  } catch {
    // 工作簿卸载竞态：下一次外部事件触发 syncHooks 重挂
  }
}

// 只读当前选区/工作簿状态；绝不在这里挂钩（见上方死循环说明）
function refreshState() {
  const fw = props.api?.getActiveWorkbook() ?? null
  const ws = fw?.getActiveSheet() ?? null
  const range = fw?.getActiveRange() ?? null
  if (!fw || !ws || !range) {
    st.bold = false
    st.italic = false
    st.underline = false
    st.strike = false
    st.fontFamily = null
    st.fontSize = null
    st.fontColor = null
    st.bgColor = null
    st.hAlign = null
    st.vAlign = null
    st.wrap = false
    return
  }

  // 1) 多格选区一致性检测（Excel 空白语义）：≤200 格时逐格比对差量样式指纹，
  //    混合则全部显示空白；大范围退回锚点样式（避免逐格读取的性能开销）
  let s = range.getCellStyleData?.() ?? null
  let mixed = false
  if (range.getHeight() * range.getWidth() <= 200) {
    const row = range.getRow()
    const col = range.getColumn()
    const rows = range.getHeight()
    const cols = range.getWidth()
    const fingerprint = (r: number, c: number) => {
      const d = ws.getRange(r, c).getCellStyleData?.() ?? null
      return JSON.stringify(d ? [d.bl, d.it, d.ff, d.fs, d.cl?.rgb, d.bg?.rgb, d.ht, d.vt, d.tb] : null)
    }
    const base = fingerprint(row, col)
    outer: for (let r = 0; r < rows; r++) {
      for (let c = 0; c < cols; c++) {
        if (fingerprint(row + r, col + c) !== base) {
          mixed = true
          break outer
        }
      }
    }
  }

  // 2) 锚点值类型（对齐默认推断用：数字右对齐 / 布尔居中 / 文本左对齐）
  const anchorValue = ws.getRange(range.getRow(), range.getColumn()).getValue() ?? null

  // 3) 回显赋值：混合 → 全部空白；未显式设置的属性按渲染默认值兜底
  //    （Univer 默认：字体 Arial、字号 14、文本左对齐/数字右对齐/垂直底对齐）
  st.bold = !mixed && s?.bl === 1
  st.italic = !mixed && s?.it === 1
  st.underline = !mixed && s?.ul?.s === 1
  st.strike = !mixed && s?.st?.s === 1
  st.fontFamily = !mixed ? (s?.ff ?? 'Arial') : null
  st.fontSize = !mixed && typeof s?.fs === 'number' ? s.fs : !mixed ? 14 : null
  st.fontColor = !mixed ? (s?.cl?.rgb ?? null) : null
  st.bgColor = !mixed ? (s?.bg?.rgb ?? null) : null
  st.hAlign = !mixed ? (s?.ht != null ? (s.ht === 1 ? 'left' : s.ht === 2 ? 'center' : 'right') : typeof anchorValue === 'number' ? 'right' : typeof anchorValue === 'boolean' ? 'center' : 'left') : null
  st.vAlign = !mixed ? (s?.vt != null ? (s.vt === 1 ? 'top' : s.vt === 2 ? 'middle' : 'bottom') : 'bottom') : null
  st.wrap = !mixed && s?.tb === 3
  const freeze = ws?.getFreeze?.()
  st.frozenRow = (freeze?.ySplit ?? 0) > 0
  st.frozenCol = (freeze?.xSplit ?? 0) > 0
}

watch(
  () => props.api,
  api => {
    if (api) {
      syncHooks()
      refreshState()
    } else detachStateHooks()
  },
  { immediate: true },
)

// 协同快照压缩重建：unitId 不变但工作簿实例已换，选区钩子（工作簿作用域）已随旧簿
// 失效——宿主递增 workbookVersion 强制重挂（命令钩子虽是实例级存活，一并重挂无害）
watch(
  () => props.workbookVersion,
  () => {
    if (!props.api) return
    detachStateHooks()
    syncHooks()
    refreshState()
  },
)

// ── 动作：全部实时解析工作簿/选区，不缓存 Univer 对象 ──
function runCmd(id: string, params?: object) {
  if (gridDisabled.value) return
  void props.api!.executeCommand(id, params)
}

function onFontFamily(value: string | null) {
  rng()?.setFontFamily(value || null)
}

function onFontSize(value: string | number | null) {
  const n = Number(value)
  if (Number.isFinite(n) && n > 0) rng()?.setFontSize(n)
}

function toggleBold() {
  rng()?.setFontWeight(st.bold ? null : 'bold')
}

function toggleItalic() {
  rng()?.setFontStyle(st.italic ? null : 'italic')
}

function toggleUnderline() {
  rng()?.setFontLine(st.underline ? null : 'underline')
}

function toggleStrike() {
  rng()?.setFontLine(st.strike ? null : 'line-through')
}

function selectFontColor(color: string) {
  fontColorOpen.value = false
  // '' = 自动（清除颜色）；el-color-picker change 为 null 同义
  rng()?.setFontColor(color || null)
}

function selectBgColor(color: string) {
  bgColorOpen.value = false
  rng()?.setBackground(color)
}

function setHAlign(v: 'left' | 'center' | 'right') {
  // 该 Univer 版本 facade 的右对齐是 'normal'（源码 switch：normal → RIGHT）
  rng()?.setHorizontalAlignment(v === 'right' ? 'normal' : v)
}

function setVAlign(v: 'top' | 'middle' | 'bottom') {
  rng()?.setVerticalAlignment(v)
}

function toggleWrap() {
  rng()?.setWrap(!st.wrap)
}

function mergeCells() {
  const range = rng()
  if (!range) return
  // 合并防丢数据（评审 P1）：多格选区且非左上格含非空内容时，先确认再合并
  const cellCount = (range.getHeight?.() ?? 1) * (range.getWidth?.() ?? 1)
  let lostCount = 0
  if (cellCount > 1) {
    ;(range.getValues() as unknown[][]).forEach((row, ri) =>
      (row ?? []).forEach((cell, ci) => {
        if (ri === 0 && ci === 0) return
        if (String(cell ?? '').trim() !== '') lostCount++
      }),
    )
  }
  const doMerge = () => rng()?.merge()
  if (lostCount > 0) {
    ElMessageBox.confirm(`合并将清除除左上格外的 ${lostCount} 个非空单元格内容（可用撤销恢复），是否继续？`, '合并单元格', {
      confirmButtonText: '合并',
      cancelButtonText: '取消',
      type: 'warning',
    })
      .then(doMerge)
      .catch(() => {})
    return
  }
  doMerge()
}

// ── 行列操作（评审 P1 任务覆盖）：以选区为锚点 ──
function insertRowAbove() {
  const r = rng()
  if (r) ws()?.insertRowBefore(r.getRow())
}
function insertRowBelow() {
  const r = rng()
  if (r) ws()?.insertRowAfter(r.getRow() + r.getHeight() - 1)
}
function deleteSelectedRows() {
  const r = rng()
  if (r) ws()?.deleteRows(r.getRow(), r.getHeight())
}
function insertColumnLeft() {
  const r = rng()
  if (r) ws()?.insertColumnBefore(r.getColumn())
}
function insertColumnRight() {
  const r = rng()
  if (r) ws()?.insertColumnAfter(r.getColumn() + r.getWidth() - 1)
}
function deleteSelectedColumns() {
  const r = rng()
  if (r) ws()?.deleteColumns(r.getColumn(), r.getWidth())
}
function onRowInsertCommand(cmd: string | number | object) {
  if (cmd === 'below') insertRowBelow()
  else insertRowAbove()
}
function onColumnInsertCommand(cmd: string | number | object) {
  if (cmd === 'right') insertColumnRight()
  else insertColumnLeft()
}

function unmergeCells() {
  const fw = wb()
  const ws = fw?.getActiveSheet()
  const r = rng()
  if (!fw || !ws || !r) return
  runCmd('sheet.command.remove-worksheet-merge', { unitId: fw.getId(), subUnitId: ws.getSheetId(), ranges: [r.getRange()] })
}

function onMergeCommand(cmd: string | number | object) {
  if (cmd === 'merge') mergeCells()
  else unmergeCells()
}

function setBorder(type: 'all' | 'outside' | 'inside' | 'none') {
  rng()?.setBorder(type as BorderType, BorderStyleTypes.THIN)
}

// 冻结真开关（评审 P2）：再点一次只解冻本轴，保留另一轴的冻结
function toggleFreezeRows() {
  ws()?.setFreeze({ startRow: st.frozenRow ? 0 : 1, startColumn: st.frozenCol ? 1 : 0, xSplit: st.frozenCol ? 1 : 0, ySplit: st.frozenRow ? 0 : 1 })
}

function toggleFreezeCols() {
  ws()?.setFreeze({ startRow: st.frozenRow ? 1 : 0, startColumn: st.frozenCol ? 0 : 1, xSplit: st.frozenCol ? 0 : 1, ySplit: st.frozenRow ? 1 : 0 })
}

function cancelFreeze() {
  ws()?.cancelFreeze()
}

// ── 排序（Excel/WPS 语义）：以活动单元格所在列为排序键，自动扩展到所在数据区域，
//    整行联动重排——避免「只排单列」打乱一行内各列的对应关系 ──
type SortOrder = 'asc' | 'desc'
const SORT_SKIP = new Set(['请先点击要排序的数据'])

function cellNonEmpty(matrix: unknown[][], r: number, c: number) {
  const v = matrix[r]?.[c]
  return v !== null && v !== undefined && v !== ''
}

/** 从活动单元格 BFS 扩展出所在连通数据区域的包围盒（Excel「当前区域」语义）。
 *  矩阵是 getValues 的原始值（字符串/数字/null，见 735a354），非 ICellData 对象 */
function detectRegion(matrix: unknown[][], row: number, col: number) {
  const maxR = matrix.length
  const maxC = maxR ? matrix[0].length : 0
  if (!cellNonEmpty(matrix, row, col)) return null
  let top = row,
    bottom = row,
    left = col,
    right = col
  const seen = new Set<number>()
  const queue: Array<[number, number]> = [[row, col]]
  seen.add(row * maxC + col)
  while (queue.length) {
    const [r, c] = queue.shift() as [number, number]
    if (r < top) top = r
    if (r > bottom) bottom = r
    if (c < left) left = c
    if (c > right) right = c
    for (const [dr, dc] of [
      [-1, 0],
      [1, 0],
      [0, -1],
      [0, 1],
    ] as const) {
      const nr = r + dr,
        nc = c + dc
      const key = nr * maxC + nc
      if (nr < 0 || nc < 0 || nr >= maxR || nc >= maxC || seen.has(key)) continue
      if (cellNonEmpty(matrix, nr, nc)) {
        seen.add(key)
        queue.push([nr, nc])
      }
    }
    if (seen.size > 200000) break // 防御超大区域
  }
  return { startRow: top, endRow: bottom, startColumn: left, endColumn: right }
}

function onFreezeCommand(command: 'row' | 'col' | 'clear') {
  if (command === 'row') toggleFreezeRows()
  else if (command === 'col') toggleFreezeCols()
  else cancelFreeze()
}

function onFilterCommand(command: 'toggle' | 'clear') {
  runCmd(command === 'toggle' ? 'sheet.command.smart-toggle-filter' : 'sheet.command.remove-sheet-filter')
}

function sortByActiveColumn(order: SortOrder) {
  const fw = wb()
  const sheet = ws()
  const active = rng()
  if (!fw || !sheet || !active) return
  const row = active.getRow()
  const col = active.getColumn()
  const matrix = sheet.getRange(0, 0, sheet.getMaxRows(), sheet.getMaxColumns()).getValues() as unknown[][]
  const region = detectRegion(matrix, row, col)
  if (!region) {
    ElMessage.info([...SORT_SKIP][0])
    return
  }
  props
    .api!.executeCommand('sheet.command.sort-range', {
      unitId: fw.getId(),
      subUnitId: sheet.getSheetId(),
      range: region,
      orderRules: [{ type: order, colIndex: col - region.startColumn }],
      hasTitle: false,
    })
    .then(ok => {
      ;(window as unknown as { __sortResult?: unknown }).__sortResult = { ok, region, order, colIdx: col - region.startColumn }
    })
}

// ── 实时取 Univer 对象的小工具（严禁缓存进响应式） ──
function wb() {
  return props.api?.getActiveWorkbook() ?? null
}

function ws() {
  return wb()?.getActiveSheet() ?? null
}

function rng() {
  if (gridDisabled.value) return null
  return wb()?.getActiveRange() ?? null
}

const fontColorOpen = ref(false)
const fontColorBtnRef = ref<HTMLButtonElement | null>(null)
const fontColorGridRef = ref<HTMLElement | null>(null)
// 色名朗读（评审 P2）：读屏读色名而非十六进制色号
const COLOR_NAMES: Record<string, string> = {
  '#182433': '墨黑',
  '#2c73c3': '蓝',
  '#b42828': '红',
  '#167044': '绿',
  '#6541b5': '紫',
  '#9a6200': '棕',
  '#fff4d8': '浅黄',
  '#fceaea': '浅红',
  '#e8f5ee': '浅绿',
  '#e7f0ff': '浅蓝',
  '#f2edff': '浅紫',
  '#ffffff': '白色',
}
function colorName(color: string) {
  return COLOR_NAMES[color] ?? color
}
function focusColorGrid(grid: HTMLElement | null) {
  ;(grid?.querySelector('button') as HTMLButtonElement | null)?.focus()
}
watch(fontColorOpen, open => {
  if (open) nextTick(() => focusColorGrid(fontColorGridRef.value))
  else fontColorBtnRef.value?.focus()
})
const bgColorOpen = ref(false)
const bgColorBtnRef = ref<HTMLButtonElement | null>(null)
const bgColorGridRef = ref<HTMLElement | null>(null)
watch(bgColorOpen, open => {
  if (open) nextTick(() => focusColorGrid(bgColorGridRef.value))
  else bgColorBtnRef.value?.focus()
})
</script>
