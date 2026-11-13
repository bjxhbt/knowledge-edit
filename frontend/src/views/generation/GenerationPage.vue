<template>
  <div class="generation-page app-page">
    <!-- Left sidebar: template selection -->
    <div class="gen-sidebar">
      <el-tabs v-model="activeCategory" class="sidebar-tabs">
        <el-tab-pane label="通用写作" name="general" />
        <el-tab-pane label="事务文书" name="transactional" />
        <el-tab-pane label="法定公文" name="legal" />
      </el-tabs>
      <div class="template-list">
        <div v-for="tpl in filteredTemplates" :key="tpl.code" class="template-item" :class="{ active: selectedCode === tpl.code, free: tpl.code === 'free_writing' }" @click="selectTemplate(tpl)">
          <div class="tpl-name">{{ tpl.code === 'free_writing' ? '✨ ' + tpl.name : tpl.name }}</div>
          <div class="tpl-desc">{{ tpl.description }}</div>
        </div>
      </div>
    </div>

    <!-- Main content -->
    <div class="gen-main">
      <!-- Empty state -->
      <div v-if="!selectedTemplate" class="gen-empty">
        <BaseEmptyState title="选择写作类型开始生成" description="从左侧选择一个写作模板，填写相关信息后即可 AI 生成" :icon="MagicStick" />
      </div>

      <!-- Template form -->
      <div v-if="selectedTemplate" class="gen-form-wrapper">
        <BaseSection :title="selectedTemplate.name" :description="selectedTemplate.description || undefined">
          <el-form label-position="top" class="gen-form">
            <el-form-item v-for="field in selectedTemplate.attribute_schema" :key="field.name" :label="field.label" :required="field.required">
              <el-input v-if="field.type === 'string'" v-model="formData[field.name]" />
              <el-input v-else-if="field.type === 'textarea'" v-model="formData[field.name]" type="textarea" :rows="4" />
              <el-date-picker v-else-if="field.type === 'date'" v-model="formData[field.name]" type="date" value-format="YYYY-MM-DD" />
            </el-form-item>
          </el-form>

          <!-- Generation options -->
          <div class="gen-options">
            <div class="gen-option-group">
              <span class="gen-option-label">篇幅长度</span>
              <el-radio-group v-model="genOptions.length">
                <el-tooltip content="约 500 字，只保留核心内容" placement="top">
                  <el-radio-button value="short">简洁 (~500字)</el-radio-button>
                </el-tooltip>
                <el-tooltip content="约 800-1200 字，重点突出" placement="top">
                  <el-radio-button value="medium">适中 (~1000字)</el-radio-button>
                </el-tooltip>
                <el-tooltip content="不少于 1500 字，展开论述各项要点" placement="top">
                  <el-radio-button value="long">详细 (~1500字+)</el-radio-button>
                </el-tooltip>
              </el-radio-group>
            </div>
            <div class="gen-option-group">
              <span class="gen-option-label">{{ isGeneralCat ? '语气风格' : '语言风格' }}</span>
              <el-radio-group v-model="genOptions.formality">
                <el-tooltip :content="isGeneralCat ? '正式书面语，措辞严谨得体，不堆砌官话' : '严格按照公文用语规范，使用公文惯用语'" placement="top">
                  <el-radio-button value="formal">正式</el-radio-button>
                </el-tooltip>
                <el-tooltip :content="isGeneralCat ? '自然流畅，贴近日常书面表达，可适度口语化' : '规范但不过于拘谨，语言通顺流畅'" placement="top">
                  <el-radio-button value="standard">{{ isGeneralCat ? '自然' : '规范' }}</el-radio-button>
                </el-tooltip>
              </el-radio-group>
            </div>
            <div class="gen-option-group">
              <span class="gen-option-label">内容详略</span>
              <el-radio-group v-model="genOptions.detail_level">
                <el-tooltip content="每个要点一句话概括，不展开阐述" placement="top">
                  <el-radio-button value="concise">概括</el-radio-button>
                </el-tooltip>
                <el-tooltip content="核心要点展开论述，次要事项简要带过" placement="top">
                  <el-radio-button value="balanced">均衡</el-radio-button>
                </el-tooltip>
                <el-tooltip content="每个要点详细展开，补充具体措施和细节" placement="top">
                  <el-radio-button value="detailed">展开</el-radio-button>
                </el-tooltip>
              </el-radio-group>
            </div>
          </div>

          <!-- Custom requirements -->
          <div class="gen-custom-section">
            <div class="gen-custom-header">
              <span class="gen-custom-label">其他要求</span>
              <span class="gen-custom-hint">可选，补充你对生成的特殊要求</span>
            </div>
            <el-input v-model="genOptions.custom_requirements" type="textarea" :rows="3" placeholder="例如：重点突出数字化转型内容、增加数据分析部分、使用第一人称撰写..." />
          </div>

          <!-- Action button -->
          <div class="gen-form-actions">
            <el-button type="primary" size="large" @click="handleGenerate" :loading="generating">
              <span>{{ generating ? '正在创建文档...' : 'AI 生成文稿' }}</span>
            </el-button>
            <span class="gen-action-hint">点击后将自动创建文档并进入编辑器</span>
          </div>
        </BaseSection>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, watch, onMounted } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { MagicStick } from '@element-plus/icons-vue'
import { listTemplates, type TemplateItem } from '@zhishu/editor/api/modules/generation'
import { createDocument, updateDocument } from '../../api/modules/document'
import BaseEmptyState from '@zhishu/editor/ui/BaseEmptyState.vue'
import BaseSection from '../../components/base/BaseSection.vue'

const PENDING_GENERATION_KEY = 'gov-pending-generation'

const router = useRouter()
const templates = ref<TemplateItem[]>([])
// 通用写作前置：默认落在通用 tab，公文/事务为后续页签
const activeCategory = ref('general')
const selectedCode = ref('')
const selectedTemplate = ref<TemplateItem | null>(null)
const formData = ref<Record<string, string>>({})
const generating = ref(false)
const genOptions = ref({
  length: 'medium',
  formality: 'standard',
  detail_level: 'balanced',
  custom_requirements: '',
})

const isGeneralCat = computed(() => activeCategory.value === 'general')
const filteredTemplates = computed(() => templates.value.filter(t => t.category === activeCategory.value))

// 语气默认随文体组切换：通用写作默认「自然」，公文/事务默认「正式」
watch(activeCategory, cat => {
  genOptions.value.formality = cat === 'general' ? 'standard' : 'formal'
})

onMounted(async () => {
  const res = await listTemplates()
  templates.value = res.data
})

function selectTemplate(tpl: TemplateItem) {
  selectedCode.value = tpl.code
  selectedTemplate.value = tpl
  formData.value = {}
  genOptions.value.custom_requirements = ''
}

async function handleGenerate() {
  if (!selectedCode.value) return

  // Check required fields
  const schema = selectedTemplate.value?.attribute_schema || []
  for (const field of schema) {
    if (field.required && !formData.value[field.name]?.trim()) {
      ElMessage.warning(`请填写「${field.label}」`)
      return
    }
  }

  generating.value = true

  try {
    // Create the document first
    const title = formData.value.title || selectedTemplate.value?.name || '文稿'
    const docRes = await createDocument({
      title,
      doc_type: selectedCode.value,
    })
    const docId = docRes.data.id

    // Save form attributes as document metadata
    const schema = selectedTemplate.value?.attribute_schema || []
    const metaFields = schema.filter(f => f.name !== 'title')
    const metadata: Record<string, string> = { _schema: JSON.stringify(metaFields.map(f => ({ name: f.name, label: f.label, type: f.type }))) }
    // Include title in metadata for AI rewrite context
    if (formData.value.title) {
      metadata._title = formData.value.title
    }
    for (const field of metaFields) {
      if (formData.value[field.name]) {
        metadata[field.name] = formData.value[field.name]
      }
    }
    await updateDocument(docId, { metadata })

    // Store generation params in sessionStorage for the editor to pick up
    const pendingGeneration = {
      docId,
      templateCode: selectedCode.value,
      attributes: { ...formData.value },
      options: { ...genOptions.value },
      createdAt: Date.now(),
    }
    sessionStorage.setItem(PENDING_GENERATION_KEY, JSON.stringify(pendingGeneration))

    // Navigate to editor
    router.push(`/editor/${docId}`)
  } catch {
    ElMessage.error('创建文档失败，请重试')
  } finally {
    generating.value = false
  }
}
</script>

<style scoped>
.generation-page {
  display: flex;
  height: 100%;
  background: var(--color-bg);
}

/* ========== Sidebar ========== */
.gen-sidebar {
  width: 280px;
  background: var(--color-surface);
  border-right: 1px solid var(--color-border);
  display: flex;
  flex-direction: column;
  flex-shrink: 0;
  overflow-y: auto;
}

.sidebar-tabs {
  min-height: 50px;
  padding: var(--space-4) var(--space-4) 0;
}

.template-list {
  padding: var(--space-2) var(--space-3);
  flex: 1;
}

.template-item {
  padding: var(--space-2) var(--space-3);
  border-radius: var(--radius-md);
  cursor: pointer;
  margin-bottom: var(--space-1);
  border: 1px solid transparent;
  transition: all var(--transition-fast);
}

.template-item:hover {
  background: var(--color-bg);
}

.template-item.active {
  background: var(--color-primary-light);
  border-color: var(--color-primary);
}

/* 自由写作入口卡：置顶并轻微高亮，提示免模板直写 */
.template-item.free .tpl-name {
  color: var(--color-primary);
}

.tpl-name {
  font-weight: 500;
  font-size: var(--font-size-base);
  color: var(--color-text-primary);
}

.tpl-desc {
  font-size: var(--font-size-xs);
  color: var(--color-text-placeholder);
  margin-top: var(--space-1);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

/* ========== Main ========== */
.gen-main {
  flex: 1;
  display: flex;
  flex-direction: column;
  align-items: center;
  min-height: 0;
  overflow-y: auto;
  padding: var(--space-6);
}

/* ---- Empty state ---- */
.gen-empty {
  flex: 1;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  padding: var(--space-8);
  color: var(--color-text-placeholder);
}

/* ---- Form section ---- */
.gen-form-wrapper {
  width: 100%;
  max-width: 800px;
}

.gen-form {
  max-width: 640px;
}

/* ---- Generation options ---- */
.gen-options {
  display: flex;
  padding: var(--space-4) 0;
  border-top: 1px solid var(--color-border-light);
  margin-top: var(--space-3);
  flex-wrap: wrap;
}

.gen-options > * + * {
  margin-left: var(--space-5);
}

.gen-option-group {
  display: flex;
  align-items: center;
}

.gen-option-group > * + * {
  margin-left: var(--space-2);
}

.gen-option-label {
  font-size: var(--font-size-sm);
  font-weight: 500;
  color: var(--color-text-secondary);
  white-space: nowrap;
}

/* ---- Custom requirements ---- */
.gen-custom-section {
  padding: var(--space-3) 0;
  border-top: 1px solid var(--color-border-light);
  max-width: 640px;
}

.gen-custom-header {
  display: flex;
  align-items: baseline;
  margin-bottom: var(--space-2);
}

.gen-custom-header > * + * {
  margin-left: var(--space-2);
}

.gen-custom-label {
  font-size: var(--font-size-sm);
  font-weight: 500;
  color: var(--color-text-secondary);
}

.gen-custom-hint {
  font-size: var(--font-size-xs);
  color: var(--color-text-placeholder);
}

/* ---- Actions ---- */
.gen-form-actions {
  padding: var(--space-4) 0;
  display: flex;
  align-items: center;
}

.gen-form-actions > * + * {
  margin-left: var(--space-3);
}

.gen-action-hint {
  font-size: var(--font-size-xs);
  color: var(--color-text-placeholder);
}
</style>
