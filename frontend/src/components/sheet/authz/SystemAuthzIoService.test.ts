import { test } from 'vitest'
import assert from 'node:assert/strict'
import * as Y from 'yjs'
import { createSystemAuthzIoService, PROTECTIONS_MAP_NAME } from './SystemAuthzIoService'

/** 建一对互相同步的 ydoc（模拟协同两端） */
function linkedDocs(): [Y.Doc, Y.Doc] {
  const a = new Y.Doc()
  const b = new Y.Doc()
  a.on('update', (u: Uint8Array) => Y.applyUpdate(b, u))
  b.on('update', (u: Uint8Array) => Y.applyUpdate(a, u))
  return [a, b]
}

/** UnitAction 数值（@univerjs/protocol 枚举）：View=0 Edit=1 ManageCollaborator=2 Delete=42 */
const ACT = { View: 0, Edit: 1, ManageCollaborator: 2, Delete: 42 }
const ALL_ACTIONS = [ACT.Edit, ACT.View, ACT.ManageCollaborator, ACT.Delete]

/** allowed() 返回条目形状（IActionInfo 的 action/allowed 均为可选，测试用数字形状避免运行时依赖 protocol 包） */
type ActionInfoLike = { action?: number; allowed?: boolean }

const OWNER = 'user-owner'
const USER_A = 'user-a'
const USER_B = 'user-b'

function makeService(ydoc: Y.Doc, currentUserId: string, overrides: Partial<Parameters<typeof createSystemAuthzIoService>[0]> = {}) {
  return createSystemAuthzIoService({
    ydoc,
    currentUserId,
    ownerUserId: OWNER,
    isSuperAdmin: false,
    getCollaborators: async () => [
      { userID: USER_A, name: '协作者A' },
      { userID: USER_B, name: '协作者B' },
    ],
    ...overrides,
  })
}

test('create(oneSelf) 写入 Y.Map 并返回 permissionId', async () => {
  const [doc] = linkedDocs()
  // create 仅 owner 可写（配置权收紧后超管也无配置权），本用例用 owner 身份（门禁行为见「配置门禁」用例）
  const svc = makeService(doc, OWNER)
  const pid = await svc.create({
    objectType: 3, // UnitObject.SelectRange（数值见下）——测试中用数字字面量避免运行时依赖 protocol 包
    selectRangeObject: {
      unitID: 'wb',
      name: '',
      collaborators: [],
      scope: { edit: 2 /* OneSelf */, read: 1 /* AllCollaborator */ },
    },
  } as never)
  assert.ok(typeof pid === 'string' && pid.length === 8, `permissionId 应为 8 位随机串，得到 ${pid}`)
  const map = doc.getMap(PROTECTIONS_MAP_NAME)
  const entry = map.get(pid) as { scopeEdit: number; collaborators: unknown[] }
  assert.equal(entry.scopeEdit, 2, 'scopeEdit 应存 ObjectScope.OneSelf 数值')
  assert.deepEqual(entry.collaborators, [], 'oneSelf 时名单为空')
})

test('create(someCollaborator) 存指定名单', async () => {
  const [doc] = linkedDocs()
  const svc = makeService(doc, OWNER)
  const pid = await svc.create({
    objectType: 3,
    selectRangeObject: {
      unitID: 'wb',
      name: '',
      collaborators: [
        { role: 1 /* UnitRole.Editor */, subject: { userID: USER_A, name: '协作者A', avatar: '' } },
        { role: 1, subject: { userID: USER_B, name: '协作者B', avatar: '' } },
      ],
      scope: { edit: 0 /* SomeCollaborator */, read: 1 },
    },
  } as never)
  const entry = doc.getMap(PROTECTIONS_MAP_NAME).get(pid as string) as { scopeEdit: number; collaborators: { userID: string }[] }
  assert.equal(entry.scopeEdit, 0)
  assert.deepEqual(entry.collaborators.map((c: { userID: string }) => c.userID).sort(), [USER_A, USER_B])
})

test('allowed 判定矩阵：owner / 超管 / 授权者 / 普通协作者 × oneSelf / someCollaborator', async () => {
  const [doc] = linkedDocs()
  // oneSelf 规则
  const ownerSvc = makeService(doc, OWNER)
  const onlyMePid = await ownerSvc.create({
    objectType: 3,
    selectRangeObject: { unitID: 'wb', name: '', collaborators: [], scope: { edit: 2, read: 1 } },
  } as never)
  // someCollaborator 规则（仅 A 可编辑）
  const pidA = await ownerSvc.create({
    objectType: 3,
    selectRangeObject: {
      unitID: 'wb',
      name: '',
      collaborators: [{ role: 1, subject: { userID: USER_A, name: '协作者A', avatar: '' } }],
      scope: { edit: 0, read: 1 },
    },
  } as never)

  // owner：两条规则全放行
  const ownerRes = await ownerSvc.allowed({ objectID: onlyMePid, unitID: 'wb', objectType: 3, actions: ALL_ACTIONS } as never)
  assert.equal(ownerRes.find((a: ActionInfoLike) => a.action === ACT.Edit)!.allowed, true, 'owner 对 oneSelf 放行')
  const ownerRes2 = await ownerSvc.allowed({ objectID: pidA, unitID: 'wb', objectType: 3, actions: ALL_ACTIONS } as never)
  assert.equal(ownerRes2.find((a: ActionInfoLike) => a.action === ACT.Edit)!.allowed, true, 'owner 对 someCollaborator 放行')

  // 超管：oneSelf 也放行
  const adminSvc = makeService(doc, USER_B, { isSuperAdmin: true })
  const adminRes = await adminSvc.allowed({ objectID: onlyMePid, unitID: 'wb', objectType: 3, actions: ALL_ACTIONS } as never)
  assert.equal(adminRes.find((a: ActionInfoLike) => a.action === ACT.Edit)!.allowed, true, '超管对 oneSelf 放行')

  // 授权者 A：someCollaborator 放行
  const svcA = makeService(doc, USER_A)
  const resA = await svcA.allowed({ objectID: pidA, unitID: 'wb', objectType: 3, actions: ALL_ACTIONS } as never)
  assert.equal(resA.find((a: ActionInfoLike) => a.action === ACT.Edit)!.allowed, true, '名单内用户放行')

  // 名单内用户仅编辑权：Delete/ManageCollaborator 是配置类动作，仅 owner 可删规则/改协作者（I-2 + 配置权收紧）
  assert.equal(resA.find((a: ActionInfoLike) => a.action === ACT.Delete)!.allowed, false, '名单内用户不可删保护规则')
  assert.equal(resA.find((a: ActionInfoLike) => a.action === ACT.ManageCollaborator)!.allowed, false, '名单内用户不可改协作者')

  // owner 对 Delete 放行（复用同一次 allowed 结果）
  assert.equal(ownerRes2.find((a: ActionInfoLike) => a.action === ACT.Delete)!.allowed, true, 'owner 可删保护规则')

  // 普通协作者 B：两条都拒绝
  const svcB = makeService(doc, USER_B)
  const resB1 = await svcB.allowed({ objectID: onlyMePid, unitID: 'wb', objectType: 3, actions: ALL_ACTIONS } as never)
  assert.equal(resB1.find((a: ActionInfoLike) => a.action === ACT.Edit)!.allowed, false, '普通协作者对 oneSelf 拒绝')
  const resB2 = await svcB.allowed({ objectID: pidA, unitID: 'wb', objectType: 3, actions: ALL_ACTIONS } as never)
  assert.equal(resB2.find((a: ActionInfoLike) => a.action === ACT.Edit)!.allowed, false, '名单外用户拒绝')

  // View 动作恒放行（保护隐藏内容是另一开关，规格不启用 noOneElseCanView）
  assert.equal(resB2.find((a: ActionInfoLike) => a.action === ACT.View)!.allowed, true, 'View 恒放行')
})

test('未知 permissionId：全部放行（无授权对象 = 默认可编辑，与 mock 语义一致）', async () => {
  const [doc] = linkedDocs()
  const svc = makeService(doc, USER_B)
  const res = await svc.allowed({ objectID: 'no-such-id', unitID: 'wb', objectType: 3, actions: ALL_ACTIONS } as never)
  assert.equal(res.find((a: ActionInfoLike) => a.action === ACT.Edit)!.allowed, true)
})

test('update 修改名单后 allowed 即时变化（owner 改名单场景）', async () => {
  const [doc] = linkedDocs()
  const svc = makeService(doc, OWNER)
  const pid = await svc.create({
    objectType: 3,
    selectRangeObject: {
      unitID: 'wb',
      name: '',
      collaborators: [{ role: 1, subject: { userID: USER_A, name: '协作者A', avatar: '' } }],
      scope: { edit: 0, read: 1 },
    },
  } as never)
  await svc.update({
    objectType: 3,
    objectID: pid,
    unitID: 'wb',
    name: '',
    strategies: [],
    scope: { edit: 0, read: 1 },
    collaborators: { collaborators: [{ role: 1, subject: { userID: USER_B, name: '协作者B', avatar: '' } }] },
  } as never)
  const svcA = makeService(doc, USER_A)
  const resA = await svcA.allowed({ objectID: pid, unitID: 'wb', objectType: 3, actions: ALL_ACTIONS } as never)
  assert.equal(resA.find((a: ActionInfoLike) => a.action === ACT.Edit)!.allowed, false, 'A 被移出名单后拒绝')
  const svcB = makeService(doc, USER_B)
  const resB = await svcB.allowed({ objectID: pid, unitID: 'wb', objectType: 3, actions: ALL_ACTIONS } as never)
  assert.equal(resB.find((a: ActionInfoLike) => a.action === ACT.Edit)!.allowed, true, 'B 被加入名单后放行')
})

test('ownerUserId 缺失（空串）时 OneSelf 无人可配置（规格容错）', async () => {
  const [doc] = linkedDocs()
  const svc = makeService(doc, USER_A, { ownerUserId: '', currentUserId: '' })
  // 补丁 B 后空身份 create 即被门禁拦下（抛错），直接预写 Y.Map 验证 judge 侧容错
  doc.getMap(PROTECTIONS_MAP_NAME).set('pid-unknown', { scopeEdit: 2, collaborators: [] })
  const res = await svc.allowed({ objectID: 'pid-unknown', unitID: 'wb', objectType: 3, actions: ALL_ACTIONS } as never)
  assert.equal(res.find((a: ActionInfoLike) => a.action === ACT.Edit)!.allowed, false, '身份未知时 OneSelf 拒绝（宁可全拒不可误放）')
  const wbList = await svc.listCollaborators({ objectID: 'wb', unitID: 'wb' } as never)
  assert.equal(wbList.length, 0, '身份未知时不给配置候选名单')
})

test('跨端同步：owner 端写名单，协作者端 Y.Map 可见且判定生效', async () => {
  const [docOwner, docB] = linkedDocs()
  const ownerSvc = makeService(docOwner, OWNER)
  const pid = await ownerSvc.create({
    objectType: 3,
    selectRangeObject: {
      unitID: 'wb',
      name: '',
      collaborators: [{ role: 1, subject: { userID: USER_A, name: '协作者A', avatar: '' } }],
      scope: { edit: 0, read: 1 },
    },
  } as never)
  const svcB = makeService(docB, USER_B)
  const resB = await svcB.allowed({ objectID: pid, unitID: 'wb', objectType: 3, actions: ALL_ACTIONS } as never)
  assert.equal(resB.find((a: ActionInfoLike) => a.action === ACT.Edit)!.allowed, false, 'B 端通过同步来的 Y.Map 判定拒绝')
})

test('listCollaborators：工作簿 ID → 全部协作者（IUser 形状）；permissionId → Editor 名单', async () => {
  const [doc] = linkedDocs()
  const svc = makeService(doc, OWNER)
  const pid = await svc.create({
    objectType: 3,
    selectRangeObject: {
      unitID: 'wb',
      name: '',
      collaborators: [{ role: 1, subject: { userID: USER_A, name: '协作者A', avatar: '' } }],
      scope: { edit: 0, read: 1 },
    },
  } as never)
  const wbList = await svc.listCollaborators({ objectID: 'wb', unitID: 'wb' } as never)
  assert.deepEqual(wbList.map((c: { subject?: { userID: string } }) => c.subject!.userID).sort(), [USER_A, USER_B], '工作簿对象返回全部协作者')
  const pidList = await svc.listCollaborators({ objectID: pid, unitID: 'wb' } as never)
  assert.equal(pidList.length, 1)
  assert.equal(pidList[0]!.role, 1 /* UnitRole.Editor */)
  assert.equal(pidList[0]!.subject!.userID, USER_A)
})

test('listCollaborators：非 owner（含超管）请求工作簿名单返回空（配置权限制）', async () => {
  const [doc] = linkedDocs()
  const svc = makeService(doc, USER_B)
  const wbList = await svc.listCollaborators({ objectID: 'wb', unitID: 'wb' } as never)
  assert.equal(wbList.length, 0)
})

test('getCollaborators 接口失败：listCollaborators 返回空数组不抛异常', async () => {
  const [doc] = linkedDocs()
  const svc = makeService(doc, OWNER, {
    getCollaborators: async () => {
      throw new Error('网络失败')
    },
  })
  const wbList = await svc.listCollaborators({ objectID: 'wb', unitID: 'wb' } as never)
  assert.equal(wbList.length, 0)
})

test('list：objectIDs 内已存在的 permissionId 才返回，actions 按身份判定（查看所有保护范围面板）', async () => {
  const [doc] = linkedDocs()
  const ownerSvc = makeService(doc, OWNER)
  const pid = await ownerSvc.create({
    objectType: 3,
    selectRangeObject: {
      unitID: 'wb',
      name: '',
      collaborators: [{ role: 1, subject: { userID: USER_A, name: '协作者A', avatar: '' } }],
      scope: { edit: 0, read: 1 },
    },
  } as never)

  // A 视角（名单内）：仅含 pid 一条，Edit 放行
  const svcA = makeService(doc, USER_A)
  const listA = await svcA.list({ objectIDs: [pid, 'no-such'], unitID: 'wb', actions: ALL_ACTIONS } as never)
  assert.equal(listA.length, 1, 'objectIDs 里 Y.Map 不存在的条目不返回')
  assert.equal(listA[0]!.objectID, pid)
  assert.equal((listA[0] as { actions: ActionInfoLike[] }).actions.find(a => a.action === ACT.Edit)!.allowed, true, '名单内用户 Edit 放行')

  // B 视角（名单外）：同一条规则 Edit 拒绝
  const svcB = makeService(doc, USER_B)
  const listB = await svcB.list({ objectIDs: [pid, 'no-such'], unitID: 'wb', actions: ALL_ACTIONS } as never)
  assert.equal(listB.length, 1)
  assert.equal((listB[0] as { actions: ActionInfoLike[] }).actions.find(a => a.action === ACT.Edit)!.allowed, false, '名单外用户 Edit 拒绝')

  // strategies 按 actions 回填非空（I-3：面板对已有 pid 直接 strategies.reduce 无初值，空数组即崩溃）；
  // 面板按 `role !== UnitRole.Owner(2)` 推导 allowed——owner 视角 Edit 放行，策略 role 应为 Editor(1)
  const listOwner = await ownerSvc.list({ objectIDs: [pid], unitID: 'wb', actions: ALL_ACTIONS } as never)
  const strategiesOwner = (listOwner[0] as { strategies: { action?: number; role: number }[] }).strategies
  assert.equal(strategiesOwner.length, ALL_ACTIONS.length, 'strategies 与 actions 等长回填')
  assert.equal(strategiesOwner.find(s => s.action === ACT.Edit)!.role, 1 /* UnitRole.Editor */, 'owner 放行的动作 strategies role 为 Editor')
  const strategiesB = (listB[0] as { strategies: { action?: number; role: number }[] }).strategies
  assert.equal(strategiesB.find(s => s.action === ACT.Edit)!.role, 2 /* UnitRole.Owner */, '拒绝的动作 strategies role 为 Owner')
})

test('配置门禁：非 owner create 抛错且不写 Y.Map，update 静默不改原条目', async () => {
  const [doc] = linkedDocs()
  // owner 先建一条 someCollaborator 规则（A 在名单内，但 A 非 owner）
  const ownerSvc = makeService(doc, OWNER)
  const pid = await ownerSvc.create({
    objectType: 3,
    selectRangeObject: {
      unitID: 'wb',
      name: '',
      collaborators: [{ role: 1, subject: { userID: USER_A, name: '协作者A', avatar: '' } }],
      scope: { edit: 0, read: 1 },
    },
  } as never)
  const entryBefore = JSON.stringify(doc.getMap(PROTECTIONS_MAP_NAME).get(pid))

  const svcA = makeService(doc, USER_A)
  // create：抛错（阻断面板保存流程，空 pid 不进入下游命令），Y.Map 无新条目
  await assert.rejects(
    svcA.create({
      objectType: 3,
      selectRangeObject: { unitID: 'wb', name: '', collaborators: [], scope: { edit: 2, read: 1 } },
    } as never),
    /仅文档 owner/,
  )
  assert.equal(doc.getMap(PROTECTIONS_MAP_NAME).size, 1, '非配置者 create 不写 Y.Map')

  // update：静默返回，原条目不变（把 B 塞进名单的请求被忽略）
  await svcA.update({
    objectType: 3,
    objectID: pid,
    unitID: 'wb',
    name: '',
    strategies: [],
    scope: { edit: 0, read: 1 },
    collaborators: { collaborators: [{ role: 1, subject: { userID: USER_B, name: '协作者B', avatar: '' } }] },
  } as never)
  assert.equal(JSON.stringify(doc.getMap(PROTECTIONS_MAP_NAME).get(pid)), entryBefore, '非配置者 update 原条目不变')
})

test('配置门禁收紧：仅文档 owner（创建者）可配置，super_admin 不再有配置权但保留编辑权', async () => {
  const [doc] = linkedDocs()
  // owner 先建一条 someCollaborator 规则
  const ownerSvc = makeService(doc, OWNER)
  const pid = await ownerSvc.create({
    objectType: 3,
    selectRangeObject: {
      unitID: 'wb',
      name: '',
      collaborators: [{ role: 1, subject: { userID: USER_A, name: '协作者A', avatar: '' } }],
      scope: { edit: 0, read: 1 },
    },
  } as never)

  // 超管（非 owner）：create 抛错（配置权收紧）、update 静默不写
  const adminSvc = makeService(doc, USER_B, { isSuperAdmin: true })
  await assert.rejects(
    adminSvc.create({
      objectType: 3,
      selectRangeObject: { unitID: 'wb', name: '', collaborators: [], scope: { edit: 2, read: 1 } },
    } as never),
    /仅文档 owner/,
  )
  const entryBefore = JSON.stringify(doc.getMap(PROTECTIONS_MAP_NAME).get(pid))
  await adminSvc.update({
    objectType: 3,
    objectID: pid,
    unitID: 'wb',
    name: '',
    strategies: [],
    scope: { edit: 0, read: 1 },
    collaborators: { collaborators: [{ role: 1, subject: { userID: USER_B, name: '协作者B', avatar: '' } }] },
  } as never)
  assert.equal(JSON.stringify(doc.getMap(PROTECTIONS_MAP_NAME).get(pid)), entryBefore, '超管 update 原条目不变')
  // 超管也不能看工作簿候选名单（配置类入口）
  const wbList = await adminSvc.listCollaborators({ objectID: 'wb', unitID: 'wb' } as never)
  assert.equal(wbList.length, 0, '超管无配置权：候选名单为空')

  // 超管编辑权保留：对 someCollaborator 与 oneSelf 规则的 Edit 仍放行
  const resAdmin = await adminSvc.allowed({ objectID: pid, unitID: 'wb', objectType: 3, actions: ALL_ACTIONS } as never)
  assert.equal(resAdmin.find((a: ActionInfoLike) => a.action === ACT.Edit)!.allowed, true, '超管编辑权保留')
  // 但配置类动作（Delete/ManageCollaborator）随配置权收紧拒绝
  assert.equal(resAdmin.find((a: ActionInfoLike) => a.action === ACT.Delete)!.allowed, false, '超管无删规则权')
})

test('read scope：noOneElseCanView（read=SomeCollaborator）时名单外用户 View=false（触发 Univer 隐藏渲染）', async () => {
  const [doc] = linkedDocs()
  const ownerSvc = makeService(doc, OWNER)
  // viewState=NoOneElseCanView → 面板保存 scope.read=SomeCollaborator(0)；可见者=协作者名单
  const pid = await ownerSvc.create({
    objectType: 3,
    selectRangeObject: {
      unitID: 'wb',
      name: '',
      collaborators: [{ role: 1, subject: { userID: USER_A, name: '协作者A', avatar: '' } }],
      scope: { edit: 0, read: 0 },
    },
  } as never)
  const entry = doc.getMap(PROTECTIONS_MAP_NAME).get(pid as string) as { scopeRead: number }
  assert.equal(entry.scopeRead, 0, 'scopeRead 应存 SomeCollaborator 数值')

  // 名单内 A：可见
  const svcA = makeService(doc, USER_A)
  const resA = await svcA.allowed({ objectID: pid, unitID: 'wb', objectType: 3, actions: [ACT.View] } as never)
  assert.equal(resA.find((a: ActionInfoLike) => a.action === ACT.View)!.allowed, true, '名单内用户可见')
  // 名单外 B：不可见（View=false → Univer isSkipRender 隐藏单元格内容）
  const svcB = makeService(doc, USER_B)
  const resB = await svcB.allowed({ objectID: pid, unitID: 'wb', objectType: 3, actions: [ACT.View] } as never)
  assert.equal(resB.find((a: ActionInfoLike) => a.action === ACT.View)!.allowed, false, '名单外用户不可见')
  // owner 恒可见（judge 的 owner 放行在 View 分支之后不适用——View 走独立链路，需显式放行）
  const resOwner = await ownerSvc.allowed({ objectID: pid, unitID: 'wb', objectType: 3, actions: [ACT.View] } as never)
  assert.equal(resOwner.find((a: ActionInfoLike) => a.action === ACT.View)!.allowed, true, 'owner 可见')
  // 超管不在名单内也不可见（编辑权不等于查看隐藏内容的权利）
  const adminSvc = makeService(doc, USER_B, { isSuperAdmin: true })
  const resAdmin = await adminSvc.allowed({ objectID: pid, unitID: 'wb', objectType: 3, actions: [ACT.View] } as never)
  assert.equal(resAdmin.find((a: ActionInfoLike) => a.action === ACT.View)!.allowed, false, '超管不在名单内不可见')
})

test('read scope：othersCanView（read=AllCollaborator）时所有人可见（默认路径不回归）', async () => {
  const [doc] = linkedDocs()
  const ownerSvc = makeService(doc, OWNER)
  const pid = await ownerSvc.create({
    objectType: 3,
    selectRangeObject: {
      unitID: 'wb',
      name: '',
      collaborators: [{ role: 1, subject: { userID: USER_A, name: '协作者A', avatar: '' } }],
      scope: { edit: 0, read: 1 },
    },
  } as never)
  const svcB = makeService(doc, USER_B)
  const resB = await svcB.allowed({ objectID: pid, unitID: 'wb', objectType: 3, actions: [ACT.View] } as never)
  assert.equal(resB.find((a: ActionInfoLike) => a.action === ACT.View)!.allowed, true, 'AllCollaborator 名单外也可见')
})

test('read scope：update 改 read scope 后即时生效（owner 把规则从可见改为不可见）', async () => {
  const [doc] = linkedDocs()
  const ownerSvc = makeService(doc, OWNER)
  const pid = await ownerSvc.create({
    objectType: 3,
    selectRangeObject: {
      unitID: 'wb',
      name: '',
      collaborators: [],
      scope: { edit: 2, read: 1 },
    },
  } as never)
  await ownerSvc.update({
    objectType: 3,
    objectID: pid,
    unitID: 'wb',
    name: '',
    strategies: [],
    scope: { edit: 2, read: 0 },
    collaborators: { collaborators: [] },
  } as never)
  const svcB = makeService(doc, USER_B)
  const resB = await svcB.allowed({ objectID: pid, unitID: 'wb', objectType: 3, actions: [ACT.View] } as never)
  assert.equal(resB.find((a: ActionInfoLike) => a.action === ACT.View)!.allowed, false, '改 noOneElseCanView 后 B 不可见')
})

test('远端授权变更通知：owner 端写入触发协作者端 onProtectionsChanged，本端写入不触发自己的（I-1）', async () => {
  const [docOwner, docA] = linkedDocs()

  // 两端各建服务：owner 端也带 spy（验证本端写入不通知自己），A 端 spy 记录远端变更
  const ownerCalls: string[][] = []
  const ownerSvc = makeService(docOwner, OWNER, {
    onProtectionsChanged: pids => ownerCalls.push([...pids]),
  })
  const aCalls: string[][] = []
  makeService(docA, USER_A, {
    onProtectionsChanged: pids => aCalls.push([...pids]),
  })

  // owner 端 create 一条规则：Y.Map update 同步到 A 端 → A 的 spy 收到该 pid
  const pid = await ownerSvc.create({
    objectType: 3,
    selectRangeObject: {
      unitID: 'wb',
      name: '',
      collaborators: [{ role: 1, subject: { userID: USER_A, name: '协作者A', avatar: '' } }],
      scope: { edit: 0, read: 1 },
    },
  } as never)
  assert.equal(aCalls.length, 1, '远端写入触发一次通知')
  assert.deepEqual(aCalls[0], [pid], '通知携带正确 pid')
  assert.equal(ownerCalls.length, 0, '本端写入不触发自己的通知')

  // owner 端 update 改名单（本端写路径 = localWritePids 生效路径）：A 端 spy 再次收到，owner 依旧不通知自己
  await ownerSvc.update({
    objectType: 3,
    objectID: pid,
    unitID: 'wb',
    name: '',
    strategies: [],
    scope: { edit: 0, read: 1 },
    collaborators: { collaborators: [{ role: 1, subject: { userID: USER_B, name: '协作者B', avatar: '' } }] },
  } as never)
  assert.equal(aCalls.length, 2, '远端 update 再度触发 A 端通知')
  assert.deepEqual(aCalls[1], [pid])
  assert.equal(ownerCalls.length, 0, '本端 update 不触发自己的通知')
})
