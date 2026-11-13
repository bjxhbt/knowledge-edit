/**
 * 文档类型体系（文体包）：同一 doc_type 字段，按文体分组管理与展示。
 *
 * - gov 公文：14 种法定文种（GB/T 9704 体系），专属能力：主送/发文机关、
 *   一键套红、公文格式校对（proofread format 模式）
 * - affairs 事务文书：机关企事业单位日常事务文稿
 * - general 通用写作：不限行业的通用文稿类型（后端 prompt_service
 *   BUILTIN_SEEDS 已登记对应模板，含自由写作 free_writing）
 *
 * Codes come from backend BUILTIN_TEMPLATES in generation_service.py；通用
 * 组顺序与后端 sort_order 一致（自由写作置顶）。
 */
export type DocTypeGroup = 'gov' | 'affairs' | 'general'

export interface DocTypeOption {
  code: string
  name: string
}

export const DOC_TYPE_MAP: Record<string, string> = {
  // ── 公文（法定文种）──
  tongzhi: '通知',
  qingshi: '请示',
  gonggao: '公告',
  han: '函',
  yijian: '意见',
  gongbao: '公报',
  jueding: '决定',
  jueyi: '决议',
  baogao: '报告',
  pifu: '批复',
  jiyao: '纪要',
  yian: '议案',
  tonggao: '通告',
  tongbao: '通报',
  // ── 事务文书 ──
  fayan_gao: '发言稿',
  xinwen_gao: '新闻稿',
  jianyi_shu: '建议书',
  gongzuo_zongjie: '工作总结',
  jianbao: '简报',
  gongkai_xin: '公开信',
  huiying_gao: '回应稿',
  diaocha_baogao: '调查报告',
  shuzhi_baogao: '述职报告',
  // ── 通用写作 ──
  free_writing: '自由写作',
  fangan: '方案',
  gongzuo_jihua: '工作计划',
  huibao_cailiao: '汇报材料',
  xinde_tihui: '心得体会',
  yanjiang_gao: '演讲稿',
  gzh_wenzhang: '公众号文章',
  yingxiao_wenan: '营销文案',
  chanpin_jieshao: '产品介绍',
  huodong_cehua: '活动策划',
  guizhang_zhidu: '规章制度',
  hetong_xieyi: '合同协议',
  shuoming: '说明',
  yaoqing_han: '邀请函',
  huiyi_jiyao: '会议纪要',
  zhaopin_qishi: '招聘启事',
  shangwu_youjian: '商务邮件',
  ganxie_xin: '感谢信',
  zhuchi_ci: '主持词',
  duanshipin_jiaoben: '短视频脚本',
  kexingxing_baogao: '可行性报告',
}

const GROUP_CODES: Record<DocTypeGroup, string[]> = {
  gov: ['tongzhi', 'qingshi', 'gonggao', 'han', 'yijian', 'gongbao', 'jueding', 'jueyi', 'baogao', 'pifu', 'jiyao', 'yian', 'tonggao', 'tongbao'],
  affairs: ['fayan_gao', 'xinwen_gao', 'jianyi_shu', 'gongzuo_zongjie', 'jianbao', 'gongkai_xin', 'huiying_gao', 'diaocha_baogao', 'shuzhi_baogao'],
  general: ['free_writing', 'fangan', 'gongzuo_jihua', 'huibao_cailiao', 'xinde_tihui', 'yanjiang_gao', 'gzh_wenzhang', 'yingxiao_wenan', 'chanpin_jieshao', 'huodong_cehua', 'guizhang_zhidu', 'hetong_xieyi', 'shuoming', 'yaoqing_han', 'huiyi_jiyao', 'zhaopin_qishi', 'shangwu_youjian', 'ganxie_xin', 'zhuchi_ci', 'duanshipin_jiaoben', 'kexingxing_baogao'],
}

export const DOC_TYPE_GROUP_LABELS: Record<DocTypeGroup, string> = {
  gov: '公文',
  affairs: '事务文书',
  general: '通用写作',
}

/** 分组选项：下拉按文体分组渲染（el-option-group）。 */
export const DOC_TYPE_GROUPS: Array<{ group: DocTypeGroup; label: string; types: DocTypeOption[] }> = (['gov', 'affairs', 'general'] as DocTypeGroup[]).map(group => ({
  group,
  label: DOC_TYPE_GROUP_LABELS[group],
  types: GROUP_CODES[group].map(code => ({ code, name: DOC_TYPE_MAP[code] })),
}))

export const DOC_TYPE_OPTIONS: DocTypeOption[] = DOC_TYPE_GROUPS.flatMap(g => g.types)

const CODE_TO_GROUP: Record<string, DocTypeGroup> = Object.fromEntries(DOC_TYPE_GROUPS.flatMap(g => g.types.map(t => [t.code, g.group])))

/** 文档类型所属文体组；未指定/未知类型按通用写作对待（不套公文专属能力）。 */
export function docTypeGroup(code: string | null | undefined): DocTypeGroup {
  if (!code) return 'general'
  return CODE_TO_GROUP[code] || 'general'
}

/** 是否公文文体（控制主送/发文机关、一键套红、公文格式校对等专属能力）。 */
export function isGovDocType(code: string | null | undefined): boolean {
  return docTypeGroup(code) === 'gov'
}

export function docTypeName(code: string | null | undefined): string {
  if (!code) return ''
  return DOC_TYPE_MAP[code] || code
}
