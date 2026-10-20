<template>
  <div class="homepage app-page app-page__stack">
    <!-- 欢迎区（品牌 hero：主色背景承载页面 H1，刻意保留，不走 BaseSection 以维持品牌识别） -->
    <div class="welcome-section">
      <div class="welcome-text">
        <h1 class="welcome-title">欢迎使用 {{ brand.productName || APP_NAME }}</h1>
        <p class="welcome-desc">AI 驱动的智能文档写作与协同平台，助力高效起草、审查与管理</p>
      </div>
    </div>

    <!-- 工作流引导（首页主体，收口到 BaseSection） -->
    <BaseSection title="工作流引导" description="从素材准备到成稿交付，平台覆盖文档写作全流程。以下是您的典型使用路径，点击或键盘聚焦任一功能卡片即可进入对应模块：">
      <div class="workflow-steps">
        <!-- Step 1 -->
        <div class="wf-step">
          <div class="wf-rail">
            <div class="wf-dot">1</div>
            <div class="wf-line"></div>
          </div>
          <div class="wf-content">
            <div class="wf-header">
              <span class="wf-title">准备素材</span>
              <span class="wf-subtitle">建立知识储备，为文档起草提供素材基础</span>
            </div>
            <div class="wf-cards">
              <div v-if="isModuleEnabled('knowledge')" class="wf-card" role="button" tabindex="0" aria-label="文件库检索：对文件库进行全文搜索，定位目标文档和素材" @click="goToFeature('/search')" @keydown.enter.prevent="goToFeature('/search')" @keydown.space.prevent="goToFeature('/search')">
                <div class="wf-card-icon is-warning">
                  <el-icon :size="18"><Search /></el-icon>
                </div>
                <div class="wf-card-text">
                  <span class="wf-card-name">文件库检索</span>
                  <span class="wf-card-desc">对文件库（知识库）进行全文搜索，快速定位目标文档和素材</span>
                </div>
              </div>
              <div v-if="isModuleEnabled('knowledge')" class="wf-card" role="button" tabindex="0" aria-label="问答助手：基于知识库回答问题，辅助决策与写作" @click="goToFeature('/knowledge')" @keydown.enter.prevent="goToFeature('/knowledge')" @keydown.space.prevent="goToFeature('/knowledge')">
                <div class="wf-card-icon is-success">
                  <el-icon :size="18"><ChatDotRound /></el-icon>
                </div>
                <div class="wf-card-text">
                  <span class="wf-card-name">问答助手</span>
                  <span class="wf-card-desc">输入问题即可获得基于知识库的精准回答，辅助决策与写作</span>
                </div>
              </div>
            </div>
          </div>
        </div>
        <!-- Step 2 -->
        <div class="wf-step">
          <div class="wf-rail">
            <div class="wf-dot">2</div>
            <div class="wf-line"></div>
          </div>
          <div class="wf-content">
            <div class="wf-header">
              <span class="wf-title">起草文档</span>
              <span class="wf-subtitle">两种方式任选其一，也可组合使用</span>
            </div>
            <div class="wf-cards">
              <div class="wf-card" role="button" tabindex="0" aria-label="AI 写作：选择模板并由 AI 一键生成初稿，支持续写扩展" @click="goToFeature('/generation')" @keydown.enter.prevent="goToFeature('/generation')" @keydown.space.prevent="goToFeature('/generation')">
                <div class="wf-card-icon is-primary">
                  <el-icon :size="18"><MagicStick /></el-icon>
                </div>
                <div class="wf-card-text">
                  <span class="wf-card-name">AI 写作</span>
                  <span class="wf-card-desc">选择写作模板，输入主题与要求，AI 一键生成初稿；支持续写扩展</span>
                </div>
              </div>
              <div class="wf-card" role="button" tabindex="0" aria-label="文档写作：导入或在线撰写文档，支持排版与版本管理" @click="goToFeature('/editor')" @keydown.enter.prevent="goToFeature('/editor')" @keydown.space.prevent="goToFeature('/editor')">
                <div class="wf-card-icon is-success">
                  <el-icon :size="18"><EditPen /></el-icon>
                </div>
                <div class="wf-card-text">
                  <span class="wf-card-name">文档写作</span>
                  <span class="wf-card-desc">导入本地 .docx 文档，或在线从零撰写，富文本编辑器支持专业排版与版本管理</span>
                </div>
              </div>
            </div>
          </div>
        </div>
        <!-- Step 3 -->
        <div class="wf-step">
          <div class="wf-rail">
            <div class="wf-dot">3</div>
            <div class="wf-line"></div>
          </div>
          <div class="wf-content">
            <div class="wf-header">
              <span class="wf-title">校对审查</span>
              <span class="wf-subtitle">多维度检查，确保文稿质量</span>
            </div>
            <div class="wf-cards">
              <div class="wf-card" role="button" tabindex="0" aria-label="文档校对：检查错别字、语法与格式规范" @click="goToFeature('/proofread')" @keydown.enter.prevent="goToFeature('/proofread')" @keydown.space.prevent="goToFeature('/proofread')">
                <div class="wf-card-icon is-warning">
                  <el-icon :size="18"><Finished /></el-icon>
                </div>
                <div class="wf-card-text">
                  <span class="wf-card-name">文档校对</span>
                  <span class="wf-card-desc">通用校对发现错别字与语法问题；专业校对检查公文格式规范</span>
                </div>
              </div>
              <div class="wf-card" role="button" tabindex="0" aria-label="文档比对：两版文档逐字对比，清晰标注增删差异" @click="goToFeature('/compare')" @keydown.enter.prevent="goToFeature('/compare')" @keydown.space.prevent="goToFeature('/compare')">
                <div class="wf-card-icon is-primary">
                  <el-icon :size="18"><CopyDocument /></el-icon>
                </div>
                <div class="wf-card-text">
                  <span class="wf-card-name">文档比对</span>
                  <span class="wf-card-desc">两版文档逐字对比，清晰标注增删差异</span>
                </div>
              </div>
              <div v-if="isModuleEnabled('knowledge')" class="wf-card" role="button" tabindex="0" aria-label="查重检测：与知识库已有文档比对，发现重复或雷同内容" @click="goToFeature('/plagiarism')" @keydown.enter.prevent="goToFeature('/plagiarism')" @keydown.space.prevent="goToFeature('/plagiarism')">
                <div class="wf-card-icon is-danger">
                  <el-icon :size="18"><Warning /></el-icon>
                </div>
                <div class="wf-card-text">
                  <span class="wf-card-name">查重检测</span>
                  <span class="wf-card-desc">与知识库已有文档比对，发现重复或雷同内容</span>
                </div>
              </div>
            </div>
          </div>
        </div>
        <!-- Step 4 -->
        <div class="wf-step">
          <div class="wf-rail">
            <div class="wf-dot">4</div>
          </div>
          <div class="wf-content">
            <div class="wf-header">
              <span class="wf-title">协同完善</span>
              <span class="wf-subtitle">团队协作打磨，产出高质量文档终稿</span>
            </div>
            <div class="wf-cards">
              <div v-if="isModuleEnabled('collab')" class="wf-card" role="button" tabindex="0" aria-label="协同编辑：多人实时在线协作编辑，光标同步" @click="goToFeature('/collab')" @keydown.enter.prevent="goToFeature('/collab')" @keydown.space.prevent="goToFeature('/collab')">
                <div class="wf-card-icon is-success">
                  <el-icon :size="18"><Connection /></el-icon>
                </div>
                <div class="wf-card-text">
                  <span class="wf-card-name">协同编辑</span>
                  <span class="wf-card-desc">多人实时在线协作编辑，光标同步，高效完成团队文稿</span>
                </div>
              </div>
            </div>
          </div>
        </div>
      </div>
      <!-- 名词解释 -->
      <div class="glossary">
        <div class="glossary-title">名词解释</div>
        <div class="glossary-list">
          <div class="glossary-item">
            <span class="glossary-term">Token</span>
            <span class="glossary-def">中文名：词元。AI 模型处理文本的基本单位，约 1 个汉字 ≈ 1-2 个 Token。每次使用 AI 功能（生成、校对、问答等）都会消耗 Token。</span>
          </div>
          <div v-if="isModuleEnabled('knowledge')" class="glossary-item">
            <span class="glossary-term">知识库</span>
            <span class="glossary-def">存储写作素材、范文、政策文件的集中管理空间，即「文件库检索」所检索的文件库。知识库内容越丰富，AI 生成、校对、问答等功能提供的结果越精准。</span>
          </div>
        </div>
      </div>
    </BaseSection>
  </div>
</template>

<script setup lang="ts">
import { useRouter } from 'vue-router'
import { EditPen, MagicStick, Finished, CopyDocument, Warning, Connection, Search, ChatDotRound } from '@element-plus/icons-vue'
import { APP_NAME } from '../../config/app'
import { isModuleEnabled } from '../../config/modules'
import { useBranding } from '../../config/branding'
import BaseSection from '../../components/base/BaseSection.vue'

const router = useRouter()
const { brand } = useBranding()
// 点击功能卡片跳转对应模块
function goToFeature(path: string) {
  router.push(path)
}
</script>

<style scoped>
/*
  根容器：app-page 提供背景/字体令牌，app-page__stack 提供 padding + 纵向间距。
  禁止 .homepage 自身 overflow，由应用壳层 .layout-main 统一滚动，避免双滚动条。
*/

/* ---- 欢迎区（品牌 hero） ---- */
.welcome-section {
  position: relative;
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: var(--space-6);
  /* 渐变三站全走品牌令牌，切换主题（政务红等）不再残留蓝 */
  background: linear-gradient(120deg, var(--brand-primary-active) 0%, var(--color-primary) 70%, var(--brand-primary-light-3) 115%);
  border-radius: var(--radius-lg);
  overflow: hidden;
}
/* 右上角高光：原 rgba(111,161,215,.4) 是默认蓝主题的 light-3 硬编码；
   用 ::after 叠 opacity 实现四成透明（避免 color-mix，兼容旧内核） */
.welcome-section::after {
  content: '';
  position: absolute;
  top: 0;
  right: 0;
  bottom: 0;
  left: 0;
  background: radial-gradient(600px 260px at 96% -40%, var(--brand-primary-light-3), transparent 60%);
  opacity: 0.4;
  pointer-events: none;
}

/* 商业化装饰：右侧同心圆环，不压内容 */
.welcome-section::before {
  content: '';
  position: absolute;
  width: 300px;
  height: 300px;
  right: -90px;
  top: 50%;
  transform: translateY(-50%);
  border-radius: 50%;
  border: 1px solid rgba(255, 255, 255, 0.16);
  box-shadow:
    0 0 0 55px rgba(255, 255, 255, 0.05),
    0 0 0 110px rgba(255, 255, 255, 0.03);
  pointer-events: none;
}

.welcome-text {
  position: relative;
  z-index: 1;
}

.welcome-title {
  margin: 0 0 6px;
  font-size: 22px;
  font-weight: 700;
  color: var(--color-text-on-primary);
}

.welcome-desc {
  margin: 0;
  font-size: 14px;
  color: var(--color-text-on-primary);
  opacity: 0.85;
}

/* ---- workflow step ---- */
.wf-step {
  display: flex;
}

.wf-rail {
  display: flex;
  flex-direction: column;
  align-items: center;
  width: 36px;
  flex-shrink: 0;
}

.wf-dot {
  width: 28px;
  height: 28px;
  border-radius: 50%;
  background: var(--color-primary);
  color: var(--color-text-on-primary);
  font-size: 13px;
  font-weight: 700;
  display: flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
}

.wf-line {
  width: 2px;
  flex: 1;
  background: var(--color-border);
  margin: var(--space-1) 0;
}

.wf-content {
  flex: 1;
  min-width: 0;
  padding-bottom: var(--space-6);
  padding-left: var(--space-3);
}

/* 最后一步去掉底部留白，与名词解释衔接 */
.workflow-steps > .wf-step:last-child .wf-content {
  padding-bottom: 0;
}

.wf-header {
  display: flex;
  flex-direction: column;
  margin-bottom: var(--space-2);
}

.wf-title {
  font-size: 16px;
  font-weight: 700;
  color: var(--color-text-primary);
}

.wf-subtitle {
  font-size: 13px;
  color: var(--color-text-secondary);
  margin-top: 2px;
}

/* -- feature cards inside step -- */
.wf-cards {
  display: flex;
  flex-wrap: wrap;
}

.wf-cards > * + * {
  margin-left: var(--space-3);
}

.wf-card {
  display: flex;
  align-items: flex-start;
  padding: var(--space-2) var(--space-3);
  background: var(--color-bg);
  border-radius: var(--radius-md);
  flex: 1;
  min-width: 180px;
  transition:
    box-shadow var(--transition-fast),
    border-color var(--transition-fast),
    transform var(--transition-fast);
  cursor: pointer;
}

.wf-card:hover {
  box-shadow: var(--shadow-md);
  transform: translateY(-2px);
  background: var(--color-surface);
}

/* 键盘聚焦：可见 outline，颜色走主色令牌，红/深色主题可级联 */
.wf-card:focus-visible {
  outline: 2px solid var(--color-primary);
  outline-offset: 2px;
  box-shadow: var(--shadow-md);
}

.wf-card > * + * {
  margin-left: var(--space-2);
}

.wf-card-icon {
  width: 32px;
  height: 32px;
  border-radius: var(--radius-lg);
  display: flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
}

.wf-card-icon.is-primary {
  background: var(--color-primary-light);
  color: var(--color-primary);
}

.wf-card-icon.is-success {
  background: var(--color-success-light);
  color: var(--color-success);
}

.wf-card-icon.is-warning {
  background: var(--color-warning-light);
  color: var(--color-warning);
}

.wf-card-icon.is-danger {
  background: var(--color-error-light);
  color: var(--color-error);
}

.wf-card-text {
  display: flex;
  flex-direction: column;
  min-width: 0;
}

.wf-card-name {
  font-size: 13px;
  font-weight: 600;
  color: var(--color-text-primary);
}

.wf-card-desc {
  font-size: 12px;
  color: var(--color-text-secondary);
  margin-top: 2px;
  line-height: 1.5;
}

/* -- 名词解释 -- */
.glossary {
  margin-top: var(--space-5);
  padding: var(--space-4) var(--space-5);
  background: var(--color-surface-subtle);
  border-radius: var(--radius-lg);
}

.glossary-title {
  font-size: 14px;
  font-weight: 700;
  color: var(--color-text-primary);
  margin-bottom: var(--space-3);
}

.glossary-item {
  display: flex;
  align-items: baseline;
}

.glossary-item > * + * {
  margin-left: var(--space-3);
}

.glossary-item + .glossary-item {
  margin-top: var(--space-2);
}

.glossary-term {
  font-size: 13px;
  font-weight: 600;
  color: var(--color-primary);
  white-space: nowrap;
  flex-shrink: 0;
  padding: 2px var(--space-2);
  background: var(--color-primary-light);
  border-radius: var(--radius-sm);
}

.glossary-def {
  font-size: 13px;
  color: var(--color-text-secondary);
  line-height: 1.6;
}

/* ---- 响应式 ---- */
@media (max-width: 1024px) {
  .welcome-title {
    font-size: 20px;
  }

  .wf-card {
    min-width: 160px;
  }

  .wf-content {
    padding-left: var(--space-2);
  }
}

@media (max-width: 768px) {
  .welcome-section {
    padding: var(--space-5);
  }

  .wf-rail {
    width: 28px;
  }

  .wf-dot {
    width: 24px;
    height: 24px;
    font-size: 12px;
  }

  /* 小屏：工作流卡片纵向堆叠 */
  .wf-cards {
    flex-direction: column;
  }

  .wf-cards > * + * {
    margin-left: 0;
    margin-top: var(--space-3);
  }

  .wf-card {
    min-width: 0;
  }
}
</style>
