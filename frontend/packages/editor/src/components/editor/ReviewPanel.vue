<template>
  <aside class="review-panel">
    <p class="review-panel-hint">{{ headerHint }}</p>

    <section class="review-section">
      <div class="review-section__title">批阅流程</div>

      <!-- draft：无活跃送审单 -->
      <template v-if="!reviewStatus">
        <div class="review-track-toggle">
          <span>修订模式</span>
          <el-switch :model-value="trackMode" :disabled="disabled" @change="$emit('update:trackMode', $event as boolean)" />
        </div>
        <p class="review-hint">开启后改动自动留痕；此模式下 AI 改写与助手不可用。</p>
        <div v-if="trackMode" class="review-actions">
          <el-button size="small" type="success" plain :disabled="disabled" @click="$emit('accept-all')">接受全部</el-button>
          <el-button size="small" type="danger" plain :disabled="disabled" @click="$emit('reject-all')">拒绝全部</el-button>
        </div>
        <template v-if="canStartReview">
          <div class="review-actions">
            <el-button type="primary" :disabled="disabled" @click="openSendDialog">送审</el-button>
          </div>
          <p class="review-hint">送审后双方修改留痕、可批注；送审人可随时撤回。</p>
        </template>
        <p v-else class="review-hint">仅文档所有者或可编辑协作者可以发起送审。</p>
      </template>

      <!-- pending：批阅中 -->
      <template v-else-if="reviewStatus === 'pending'">
        <template v-if="reviewRole === 'reviewer'">
          <div class="review-view-toggle">
            <span class="review-view-toggle__label">视图</span>
            <el-radio-group :model-value="viewMode" size="small" :disabled="disabled" @change="$emit('update:viewMode', $event as 'markup' | 'final')">
              <el-radio-button value="markup">查看修订</el-radio-button>
              <el-radio-button value="final">查看最终稿</el-radio-button>
            </el-radio-group>
          </div>
          <div class="review-actions">
            <el-button type="primary" :disabled="disabled" @click="$emit('submit-review')">提交批阅</el-button>
          </div>
          <p class="review-hint">修改用 Ctrl+S 存为修订稿；提交后不可再改，无修订提交即为「已阅无意见」。</p>
        </template>
        <template v-else-if="reviewRole === 'requester'">
          <p class="review-status-text">
            已送 <strong>{{ activeReview?.reviewer_name || '批阅人' }}</strong> 批阅，你仍可继续留痕修改和批注。
          </p>
          <p v-if="activeReview?.message" class="review-hint">送审留言：{{ activeReview.message }}</p>
          <div class="review-view-toggle">
            <span class="review-view-toggle__label">视图</span>
            <el-radio-group :model-value="viewMode" size="small" :disabled="disabled" @change="$emit('update:viewMode', $event as 'markup' | 'final')">
              <el-radio-button value="markup">查看修订</el-radio-button>
              <el-radio-button value="final">查看最终稿</el-radio-button>
            </el-radio-group>
          </div>
          <div class="review-actions">
            <el-button :disabled="disabled" @click="$emit('cancel-review')">撤回送审</el-button>
          </div>
          <p class="review-hint">修改用 Ctrl+S 存为修订稿；撤回后本轮批阅作废，文档恢复自由编辑。</p>
        </template>
        <p v-else class="review-status-text">文档批阅中（{{ activeReview?.reviewer_name || '批阅人' }}）。</p>
      </template>

      <!-- submitted：待作者处理 -->
      <template v-else-if="reviewStatus === 'submitted'">
        <template v-if="canResolveReview">
          <template v-if="activeReview?.track_version_id">
            <el-alert type="info" :closable="false" show-icon title="批阅已提交" :description="`${activeReview?.reviewer_name || '批阅人'} 的修订已以留痕展示，请逐项查看后处理。`" />
            <div class="review-view-toggle">
              <span class="review-view-toggle__label">视图</span>
              <el-radio-group :model-value="viewMode" size="small" :disabled="disabled" @change="$emit('update:viewMode', $event as 'markup' | 'final')">
                <el-radio-button value="markup">查看修订</el-radio-button>
                <el-radio-button value="final">查看最终稿</el-radio-button>
              </el-radio-group>
            </div>
          </template>
          <p v-else class="review-status-text">{{ activeReview?.reviewer_name || '批阅人' }} 已阅无修订，接受即可完成本轮。</p>
          <div class="review-actions">
            <el-button size="small" type="success" :disabled="disabled" @click="$emit('accept-all')">接受全部</el-button>
            <el-button size="small" type="danger" plain :disabled="disabled" @click="$emit('reject-all')">拒绝全部</el-button>
          </div>
          <p class="review-hint">右键正文中的修订可逐条接受/拒绝；接受全部生成新的工作版本，拒绝全部保留工作版本不变。处理后本轮批阅完成，文档解锁。</p>
        </template>
        <p v-else class="review-status-text">批阅已提交，等待 {{ activeReview?.requester_name || '作者' }} 处理。</p>
      </template>
    </section>

    <section class="review-section review-comments">
      <div class="review-section__row">
        <div class="review-section__title">批注</div>
        <div class="review-section__tools">
          <el-checkbox v-if="resolvedCount > 0" v-model="showResolved" size="small">显示已解决</el-checkbox>
          <el-button v-if="canComment" size="small" type="primary" plain :disabled="disabled" @click="$emit('request-comment')">新增批注</el-button>
        </div>
      </div>
      <p v-if="!comments.length" class="review-empty">选中正文文本后可新增批注，批注会随文档带入送审流程。</p>
      <p v-else-if="!visibleComments.length" class="review-empty">{{ resolvedCount }} 条已解决的批注已隐藏。</p>
      <article v-for="comment in visibleComments" :key="comment.id" class="comment-thread" :class="{ resolved: comment.status === 'resolved' }">
        <div class="comment-meta">
          <span class="comment-author">{{ comment.author_name || '未知用户' }}</span>
          <span>{{ formatRelativeTime(comment.created_at) }}</span>
          <el-tag v-if="orphanIds?.includes(comment.id)" size="small" type="warning" effect="plain">原文已删除</el-tag>
        </div>
        <blockquote v-if="comment.quote">“{{ comment.quote }}”</blockquote>
        <p>{{ comment.content }}</p>
        <div v-for="reply in comment.replies" :key="reply.id" class="comment-reply">
          <div class="comment-meta">
            <span class="comment-author">{{ reply.author_name || '未知用户' }}</span>
            <span>{{ formatRelativeTime(reply.created_at) }}</span>
          </div>
          {{ reply.content }}
        </div>
        <div class="comment-actions">
          <el-button v-if="canComment" link size="small" @click="toggleReply(comment.id)">回复</el-button>
          <el-button v-if="canComment" link size="small" @click="$emit('resolve-comment', comment)">{{ comment.status === 'resolved' ? '取消解决' : '解决' }}</el-button>
          <el-button v-if="canComment && comment.author_id === currentUserId" link type="danger" size="small" @click="$emit('delete-comment', comment)">删除</el-button>
        </div>
        <div v-if="replyingTo === comment.id" class="reply-form">
          <el-input v-model="replyText" size="small" placeholder="输入回复" @keyup.enter="submitReply(comment.id)" />
          <el-button size="small" type="primary" :disabled="!replyText.trim()" @click="submitReply(comment.id)">发送</el-button>
        </div>
      </article>
    </section>

    <!-- 送审对话框：批阅人单选（复用协同编辑选协作人的选人器）+ 留言 -->
    <el-dialog v-model="sendDialogVisible" title="送审" width="420px" append-to-body>
      <el-form label-position="top">
        <el-form-item label="批阅人" required>
          <div class="reviewer-picker">
            <span v-if="pickedReviewer" class="reviewer-picker__name">{{ pickedReviewer.name }}</span>
            <span v-else class="reviewer-picker__placeholder">未选择</span>
            <el-button size="small" @click="pickerVisible = true">{{ pickedReviewer ? '重新选择' : '选择批阅人' }}</el-button>
          </div>
        </el-form-item>
        <el-form-item label="送审留言（可选）">
          <el-input v-model="sendMessage" type="textarea" :rows="3" maxlength="2000" placeholder="向批阅人说明重点关注的内容" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="sendDialogVisible = false">取消</el-button>
        <el-button type="primary" :disabled="!pickedReviewer" @click="confirmSend">确认送审</el-button>
      </template>
    </el-dialog>

    <!-- 批阅人选人器：与协同编辑选协作人同一交互（SSO 部门树 / 本地搜索），单选 -->
    <component :is="CollaboratorSelector" v-if="docId && CollaboratorSelector" v-model="pickerVisible" :doc-id="docId" pick-mode @pick="handlePicked" />
  </aside>
</template>

<script setup lang="ts">
import { computed, ref } from 'vue'
import type { DocumentComment } from '../../api/modules/comment'
import type { PickedReviewer, ReviewRequestOut, ReviewStatus } from '../../api/modules/review'

import { editorCurrentUser, editorComponent } from '../../composables/editorRuntime'
import { formatRelativeTime } from '../../utils/date'

const props = defineProps<{
  comments: DocumentComment[]
  disabled?: boolean
  orphanIds?: string[]
  viewMode?: 'markup' | 'final'
  docId: string
  reviewStatus: ReviewStatus | null
  reviewRole: 'requester' | 'reviewer' | 'none'
  activeReview: ReviewRequestOut | null
  isOwner: boolean
  canStartReview: boolean
  canResolveReview: boolean
  canComment: boolean
  trackMode?: boolean
}>()
const emit = defineEmits<{
  (e: 'toggle'): void
  (e: 'update:viewMode', value: 'markup' | 'final'): void
  (e: 'update:trackMode', value: boolean): void
  (e: 'send-review', payload: { reviewer: PickedReviewer; message: string }): void
  (e: 'cancel-review'): void
  (e: 'submit-review'): void
  (e: 'accept-all'): void
  (e: 'reject-all'): void
  (e: 'request-comment'): void
  (e: 'resolve-comment', comment: DocumentComment): void
  (e: 'delete-comment', comment: DocumentComment): void
  (e: 'reply-comment', commentId: string, content: string): void
}>()

// ── 批注展示 ──
const userStore = { get user() { return editorCurrentUser() } }
const currentUserId = computed(() => userStore.user?.id)
const CollaboratorSelector = editorComponent('CollaboratorSelector')
// 默认隐藏已解决的批注，可勾选显示
const showResolved = ref(false)
const resolvedCount = computed(() => props.comments.filter(c => c.status === 'resolved').length)
const visibleComments = computed(() => (showResolved.value ? props.comments : props.comments.filter(c => c.status !== 'resolved')))

const headerHint = computed(() => {
  if (!props.reviewStatus) return '可直接开启修订模式留痕，或送审后双方留痕修改、逐轮闭环。'
  if (props.reviewStatus === 'pending') {
    return props.reviewRole === 'none' ? '批阅中。' : '批阅中：所有修改自动留痕。'
  }
  return props.reviewRole === 'requester' ? '批阅已提交：请处理修订。' : '批阅已提交：等待作者处理。'
})

// ── 送审对话框 ──
const sendDialogVisible = ref(false)
const pickerVisible = ref(false)
const pickedReviewer = ref<PickedReviewer | null>(null)
const sendMessage = ref('')

function openSendDialog() {
  pickedReviewer.value = null
  sendMessage.value = ''
  sendDialogVisible.value = true
}

function handlePicked(payload: PickedReviewer) {
  pickedReviewer.value = payload
}

function confirmSend() {
  if (!pickedReviewer.value) return
  emit('send-review', { reviewer: pickedReviewer.value, message: sendMessage.value.trim() })
  sendDialogVisible.value = false
}

// ── 批注回复 ──
const replyingTo = ref('')
const replyText = ref('')
function toggleReply(commentId: string) {
  replyingTo.value = replyingTo.value === commentId ? '' : commentId
  replyText.value = ''
}
function submitReply(commentId: string) {
  const content = replyText.value.trim()
  if (!content) return
  emit('reply-comment', commentId, content)
  replyingTo.value = ''
  replyText.value = ''
}
</script>

<style scoped>
.review-panel {
  width: 320px;
  min-width: 280px;
  overflow-y: auto;
  background: var(--color-surface);
  border-left: 1px solid var(--color-border);
}

/* 面板顶部状态提示（标题由右侧栏统一提供） */
.review-panel-hint {
  margin: 10px 14px 0;
  padding: 6px 10px;
  border-left: 3px solid var(--color-primary);
  border-radius: 3px;
  background: var(--color-primary-bg, rgba(44, 115, 195, 0.06));
  color: var(--color-text-secondary);
  font-size: 12px;
  line-height: 1.6;
}
.review-status-text {
  margin: 0 0 var(--space-2);
  color: var(--color-text-primary);
  font-size: var(--font-size-sm);
  line-height: 1.6;
}
.review-section {
  padding: var(--space-4);
  border-bottom: 1px solid var(--color-border-light);
}
.review-section__title {
  margin-bottom: var(--space-3);
  color: var(--color-text-primary);
  font-weight: 600;
}
.review-section__row {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: var(--space-2);
}

@supports not (gap: 1px) {
  .review-section__row > * + * {
    margin-left: var(--space-2);
  }
}
.review-section__row .review-section__title {
  margin: 0;
}
.review-section__tools {
  display: flex;
  align-items: center;
  gap: var(--space-2);
}

@supports not (gap: 1px) {
  .review-section__tools > * + * {
    margin-left: var(--space-2);
  }
}
.review-actions {
  display: flex;
  flex-wrap: wrap;
  gap: var(--space-2);
  margin-top: var(--space-3);
}

@supports not (gap: 1px) {
  .review-actions {
    margin-right: calc(-1 * var(--space-2));
    margin-bottom: calc(-1 * var(--space-2));
  }
  .review-actions > * {
    margin-right: var(--space-2);
    margin-bottom: var(--space-2);
  }
}
/* 操作按钮等宽铺满一行，主操作（送审/提交批阅）单独成行更醒目 */
.review-actions .el-button {
  flex: 1;
}
.review-actions .el-button + .el-button {
  margin-left: 0;
}
.review-track-toggle {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--space-2);
  color: var(--color-text-primary);
  font-size: var(--font-size-sm);
}

@supports not (gap: 1px) {
  .review-track-toggle > * + * {
    margin-left: var(--space-2);
  }
}
.review-view-toggle {
  display: flex;
  align-items: center;
  gap: var(--space-2);
  margin-top: var(--space-3);
}

@supports not (gap: 1px) {
  .review-view-toggle > * + * {
    margin-left: var(--space-2);
  }
}
.review-view-toggle__label {
  font-size: 12px;
  color: var(--color-text-secondary);
}
.reviewer-picker {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--space-2);
  width: 100%;
}

@supports not (gap: 1px) {
  .reviewer-picker > * + * {
    margin-left: var(--space-2);
  }
}
.reviewer-picker__name {
  color: var(--color-text-primary);
  font-weight: 600;
}
.reviewer-picker__placeholder {
  color: var(--color-text-secondary);
}
.comment-thread {
  padding: var(--space-3) 0;
  border-bottom: 1px solid var(--color-border-light);
}
.comment-thread.resolved {
  opacity: 0.7;
}
.comment-thread blockquote {
  margin: 0 0 var(--space-2);
  padding: 0;
  color: var(--color-text-secondary);
  font-size: var(--font-size-sm);
}
.comment-meta {
  display: flex;
  align-items: center;
  gap: var(--space-2);
  margin-bottom: var(--space-1);
  color: var(--color-text-secondary);
  font-size: var(--font-size-sm);
}

@supports not (gap: 1px) {
  .comment-meta > * + * {
    margin-left: var(--space-2);
  }
}
.comment-author {
  color: var(--color-text-primary);
  font-weight: 600;
}
.comment-thread p,
.comment-reply {
  margin: 0 0 var(--space-2);
  color: var(--color-text-primary);
  line-height: 1.55;
}
.comment-reply {
  padding: var(--space-2);
  background: var(--color-surface-subtle);
  font-size: var(--font-size-sm);
}
.comment-actions,
.reply-form {
  display: flex;
  align-items: center;
  gap: var(--space-2);
}

@supports not (gap: 1px) {
  .comment-actions > * + * {
    margin-left: var(--space-2);
  }
  .reply-form > * + * {
    margin-left: var(--space-2);
  }
}
.reply-form {
  margin-top: var(--space-2);
}
</style>
