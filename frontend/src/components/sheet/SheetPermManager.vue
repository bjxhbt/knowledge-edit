<template>
  <!-- 协作权限管理（仅创建者/owner 可见入口）：按 sheet 页 / 行 / 列 配置
       「白名单协作者可编辑」。底层完全走 Univer 保护管线——
       FRangePermission/FWorksheetPermission.protect({ allowedUsers, allowViewByOthers: true })
       会调 IAuthzIoService.create 落 Y.Map univer-protections（跨端同步）并执行
       AddRangeProtection/AddWorksheetProtection 命令，各端权限点按当前用户各自刷新，
       单元格级编辑拦截由 Univer 原生生效（owner 恒可编辑，白名单外只读但仍可见）。 -->
  <el-dialog :model-value="modelValue" title="协作权限管理" width="680px" :close-on-click-modal="false" @update:model-value="emit('update:modelValue', $event)" @open="refresh">
    <div v-if="!api" class="pm-empty">编辑器尚未就绪</div>
    <template v-else>
      <div class="pm-row pm-sheet-row">
        <span class="pm-label">工作表</span>
        <el-select v-model="activeSheetId" size="small" class="pm-sheet-select" @change="refreshRules">
          <el-option v-for="s in sheets" :key="s.key" :label="s.name" :value="s.key" />
        </el-select>
        <span class="pm-hint">owner 恒可编辑；白名单外协作者对被保护对象只读（仍可见）</span>
      </div>

      <!-- 整表 -->
      <div class="pm-card">
        <div class="pm-card__head">
          <span class="pm-card__title">整表编辑限制</span>
          <el-button size="small" :type="sheetProtected ? 'danger' : 'primary'" :loading="busy" plain @click="toggleSheetProtect">{{ sheetProtected ? '解除整表保护' : '整表仅白名单可编辑' }}</el-button>
        </div>
        <div class="pm-card__body">
          <span class="pm-label">可编辑协作者</span>
          <el-select v-model="sheetUsers" multiple size="small" filterable class="pm-users" placeholder="选择协作者（空 = 仅 owner 可编辑）" :disabled="!sheetProtected" @change="saveSheetProtect">
            <el-option v-for="c in collaborators" :key="c.userID" :label="c.name" :value="c.userID" />
          </el-select>
        </div>
      </div>

      <!-- 行保护 -->
      <div class="pm-card">
        <div class="pm-card__head"><span class="pm-card__title">行保护</span></div>
        <div class="pm-card__body">
          <el-input-number v-model="newRow" size="small" :min="1" :max="maxRows" placeholder="行号" controls-position="right" class="pm-num" />
          <el-select v-model="newRowUsers" multiple size="small" filterable class="pm-users" placeholder="可编辑协作者白名单">
            <el-option v-for="c in collaborators" :key="c.userID" :label="c.name" :value="c.userID" />
          </el-select>
          <el-button size="small" type="primary" :disabled="!newRow || newRowUsers.length === 0" :loading="busy" @click="addRule('row')">保护该行</el-button>
        </div>
        <div v-for="r in ruleItems.rows" :key="r.key" class="pm-rule">
          <span class="pm-rule__scope">{{ r.label }}</span>
          <span class="pm-rule__users">{{ r.users }}</span>
          <el-button size="small" text type="danger" @click="removeRule(r)">删除</el-button>
        </div>
      </div>

      <!-- 列保护 -->
      <div class="pm-card">
        <div class="pm-card__head"><span class="pm-card__title">列保护</span></div>
        <div class="pm-card__body">
          <el-input-number v-model="newCol" size="small" :min="1" :max="maxCols" placeholder="列号" controls-position="right" class="pm-num" />
          <el-select v-model="newColUsers" multiple size="small" filterable class="pm-users" placeholder="可编辑协作者白名单">
            <el-option v-for="c in collaborators" :key="c.userID" :label="c.name" :value="c.userID" />
          </el-select>
          <el-button size="small" type="primary" :disabled="!newCol || newColUsers.length === 0" :loading="busy" @click="addRule('col')">保护该列</el-button>
        </div>
        <div v-for="r in ruleItems.cols" :key="r.key" class="pm-rule">
          <span class="pm-rule__scope">{{ r.label }}</span>
          <span class="pm-rule__users">{{ r.users }}</span>
          <el-button size="small" text type="danger" @click="removeRule(r)">删除</el-button>
        </div>
      </div>
    </template>
  </el-dialog>
</template>

<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { ElMessage } from 'element-plus'
import type { FUniver } from '@univerjs/core/facade'
import { getCollaborators } from '../../api/modules/document'

const props = defineProps<{
  modelValue: boolean
  api: FUniver | null
  docId: string
}>()

const emit = defineEmits<{ (e: 'update:modelValue', value: boolean): void }>()

interface CollabItem {
  userID: string
  name: string
}
interface RuleItem {
  key: string
  label: string
  users: string
  range: { startRow: number; startColumn: number; endRow: number; endColumn: number }
  sheetKey: string
}

const sheets = ref<Array<{ key: string; name: string }>>([])
const activeSheetId = ref('')
const collaborators = ref<CollabItem[]>([])
const busy = ref(false)
const sheetProtected = ref(false)
const sheetUsers = ref<string[]>([])
const newRow = ref<number | undefined>()
const newRowUsers = ref<string[]>([])
const newCol = ref<number | undefined>()
const newColUsers = ref<string[]>([])
const allRules = ref<RuleItem[]>([])

const maxRows = computed(() => activeWs()?.getMaxRows() ?? 10000)
const maxCols = computed(() => activeWs()?.getMaxColumns() ?? 100)

const ruleItems = computed(() => ({
  rows: allRules.value.filter(r => r.sheetKey === activeSheetId.value && r.label.startsWith('第') && r.label.includes('行')),
  cols: allRules.value.filter(r => r.sheetKey === activeSheetId.value && r.label.startsWith('第') && r.label.includes('列')),
}))

// 返回类型由 FUniver facade 推断（FWorksheet 经类型增强可得，无需子路径导入）
function activeWs() {
  if (!props.api) return null
  const fw = props.api.getActiveWorkbook()
  if (!fw) return null
  return fw.getSheetBySheetId(activeSheetId.value) ?? fw.getActiveSheet() ?? null
}

function colLabel(index: number): string {
  let n = index
  let label = ''
  do {
    label = String.fromCharCode(65 + (n % 26)) + label
    n = Math.floor(n / 26) - 1
  } while (n >= 0)
  return label
}

async function refresh() {
  if (!props.api) return
  const fw = props.api.getActiveWorkbook()
  if (fw) {
    sheets.value = fw.getSheets().map(s => ({ key: s.getSheetId(), name: s.getSheetName() }))
    if (!sheets.value.some(s => s.key === activeSheetId.value)) activeSheetId.value = fw.getActiveSheet()?.getSheetId() ?? ''
  }
  if (props.docId && collaborators.value.length === 0) {
    try {
      const res = await getCollaborators(props.docId)
      collaborators.value = (res.data || []).map(c => ({ userID: String(c.user_id), name: c.display_name || c.username }))
    } catch {
      collaborators.value = []
    }
  }
  await refreshRules()
}

async function refreshRules() {
  const uniq = new Map<string, RuleItem>()
  sheetProtected.value = false
  sheetUsers.value = []
  const ws = activeWs()
  if (!ws) {
    allRules.value = []
    return
  }
  const maxR = ws.getMaxRows()
  const maxC = ws.getMaxColumns()
  // 逐范围读规则：FRangePermission.listRules() 返回该范围上的保护规则
  const scan = async (r: number, c: number) => {
    try {
      const perm = ws.getRange(r, c, 1, 1).getRangePermission()
      const rules = (await perm.listRules?.()) ?? []
      for (const rule of rules) {
        const snap = rule.getSnapshot() as { ranges?: Array<{ startRow: number; startColumn: number; endRow: number; endColumn: number }>; description?: string; name?: string }
        const rg = snap.ranges?.[0]
        if (!rg) continue
        let label: string
        if (rg.startRow === rg.endRow && rg.endColumn >= maxC - 1) label = `第 ${rg.startRow + 1} 行`
        else if (rg.startColumn === rg.endColumn && rg.endRow >= maxR - 1) label = `第 ${colLabel(rg.startColumn)} 列`
        else label = snap.description || snap.name || `区域 R${rg.startRow + 1}C${rg.startColumn + 1}`
        const users = (snap as { userIds?: string[] }).userIds ?? []
        const names = users.map(uid => collaborators.value.find(x => x.userID === uid)?.name ?? uid).join('、')
        uniq.set(`${rg.startRow}:${rg.startColumn}`, { key: `${rg.startRow}:${rg.startColumn}`, label, users: names || '（未匹配到协作者）', range: rg, sheetKey: ws.getSheetId() })
      }
    } catch {
      // 单个范围读取失败不阻塞整体
    }
  }
  // 行/列规则扫描：抽样行首/列首单元格（保护规则以整行/整列范围创建，任一落在
  // 该行/列内的单元格 listRules 都能取到同一条规则）；整表状态防御式探测
  try {
    const wp = ws.getWorksheetPermission() as unknown as { isProtected?: () => boolean }
    sheetProtected.value = wp.isProtected?.() ?? false
  } catch {
    sheetProtected.value = false
  }
  for (const [r, c] of [
    [0, 0],
    [Math.min(50, maxR - 1), 0],
    [Math.min(200, maxR - 1), 0],
  ] as Array<[number, number]>)
    await scan(r, c)
  allRules.value = [...uniq.values()]
}

async function toggleSheetProtect() {
  const ws = activeWs()
  if (!ws) return
  busy.value = true
  try {
    const wp = ws.getWorksheetPermission()
    if (sheetProtected.value) {
      await (wp as unknown as { unprotect?: () => Promise<void> }).unprotect?.()
      sheetProtected.value = false
      ElMessage.success('已解除整表保护')
    } else {
      await wp.protect({ allowedUsers: sheetUsers.value, allowViewByOthers: true, name: '整表保护' })
      sheetProtected.value = true
      ElMessage.success('整表已保护：仅白名单协作者可编辑')
    }
  } catch {
    ElMessage.error('操作失败，请重试')
  } finally {
    busy.value = false
  }
}

async function saveSheetProtect() {
  // 白名单变化 = 重建整表保护（protect 不接受空 allowedUsers 的更新语义）
  const ws = activeWs()
  if (!ws || !sheetProtected.value) return
  busy.value = true
  try {
    const wp = ws.getWorksheetPermission() as unknown as { unprotect?: () => Promise<void> }
    await wp.unprotect?.()
    await ws.getWorksheetPermission().protect({ allowedUsers: sheetUsers.value, allowViewByOthers: true, name: '整表保护' })
    ElMessage.success('整表白名单已更新')
  } catch {
    ElMessage.error('更新失败，请重试')
  } finally {
    busy.value = false
  }
}

async function addRule(kind: 'row' | 'col') {
  const ws = activeWs()
  if (!ws) return
  busy.value = true
  try {
    if (kind === 'row') {
      const r = (newRow.value ?? 1) - 1
      const range = ws.getRange(r, 0, 1, ws.getMaxColumns())
      await range.getRangePermission().protect({ allowedUsers: newRowUsers.value, allowViewByOthers: true, name: `行保护 ${r + 1}` })
      newRow.value = undefined
      newRowUsers.value = []
    } else {
      const c = (newCol.value ?? 1) - 1
      const range = ws.getRange(0, c, ws.getMaxRows(), 1)
      await range.getRangePermission().protect({ allowedUsers: newColUsers.value, allowViewByOthers: true, name: `列保护 ${colLabel(c)}` })
      newCol.value = undefined
      newColUsers.value = []
    }
    ElMessage.success('保护已生效')
    await refreshRules()
  } catch {
    ElMessage.error('操作失败：该对象可能已被保护')
  } finally {
    busy.value = false
  }
}

async function removeRule(rule: RuleItem) {
  const ws = activeWs()
  if (!ws) return
  busy.value = true
  try {
    const rg = rule.range
    const range = ws.getRange(rg.startRow, rg.startColumn, rg.endRow - rg.startRow + 1, rg.endColumn - rg.startColumn + 1)
    await range.getRangePermission().unprotect()
    ElMessage.success('已删除')
    await refreshRules()
  } catch {
    ElMessage.error('删除失败，请重试')
  } finally {
    busy.value = false
  }
}

watch(
  () => props.modelValue,
  open => {
    if (open) void refresh()
  },
)
</script>

<style scoped>
.pm-empty {
  color: var(--color-text-secondary, #646a73);
  text-align: center;
  padding: 24px 0;
}
.pm-row {
  display: flex;
  align-items: center;
}
.pm-row > * + * {
  margin-left: 8px;
}
.pm-sheet-row {
  margin-bottom: 12px;
}
.pm-label {
  font-size: 13px;
  color: var(--color-text-primary, #1f2329);
  flex-shrink: 0;
}
.pm-sheet-select {
  width: 180px;
}
.pm-hint {
  font-size: 12px;
  color: var(--color-text-secondary, #646a73);
}
.pm-card {
  border: 1px solid var(--color-border, #e5e7eb);
  border-radius: 8px;
  padding: 10px 12px;
  margin-bottom: 10px;
}
.pm-card__head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 8px;
}
.pm-card__title {
  font-size: 13px;
  font-weight: 600;
}
.pm-card__body {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
}
.pm-card__body > * + * {
  margin-left: 8px;
}
.pm-users {
  flex: 1;
  min-width: 220px;
}
.pm-num {
  width: 110px;
}
.pm-rule {
  display: flex;
  align-items: center;
  padding: 4px 0;
  border-top: 1px dashed var(--color-border-light, #eceef1);
  font-size: 12px;
}
.pm-rule > * + * {
  margin-left: 8px;
}
.pm-rule__scope {
  min-width: 90px;
  color: var(--color-text-primary, #1f2329);
}
.pm-rule__users {
  flex: 1;
  color: var(--color-text-secondary, #646a73);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
</style>
