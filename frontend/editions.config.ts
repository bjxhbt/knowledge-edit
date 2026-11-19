/**
 * 版本组合单一事实源（F3）：一张表收录全部 edition 的组合轴——
 * 模块裁剪 / base 前缀 / 产物目录 / 品牌与壳偏好 / 单点登录开关。
 *
 * 此前这些事实散落六处：13 个 .env.* 文件、vite 的 OUT_DIR_BY_MODE、
 * branding/themes/ui/sso/iam/cos 五处 MODE 白名单、brand-by-mode 的
 * favicon 分支——新增版本要改五个地方，漏一处就是隐性漂移。现在
 * 「新增版本只改本表」。
 *
 * 约定：
 * - edition 名 = vite --mode 名（package.json scripts 不变）；
 * - 产物目录/base 与旧矩阵逐项一致（部署三线零感知）；
 * - VITE_MODULES / VITE_BASE / VITE_APP_TITLE / VITE_APP_FAVICON /
 *   VITE_TENANT_ID 仍可显式覆盖表值（env 是逃生门，不是事实源）；
 * - 运行开关（VITE_COLLAB_AI_ENABLED、VITE_COS_LOGIN_URL）不属于组合轴，
 *   留在各 .env 文件。
 */

export interface EditionDef {
  /** 模块裁剪组合（缺省全 9 模块） */
  modules?: string
  /** 部署子路径前缀（缺省 '/'） */
  base?: string
  /** vite 产物目录（缺省 'kht'） */
  outDir?: string
  /** 品牌 id（branding.ts 内置品牌表键；缺省 'default'；VITE_TENANT_ID 可覆盖） */
  brand?: string
  /** index.html 标题（缺省「信恒知枢」） */
  title?: string
  /** index.html 图标文件名（缺省 favicon.svg） */
  favicon?: string
  /** 布局风格缺省（缺省 classic；portal 仅科慧通正式线） */
  layout?: 'portal' | 'classic'
  /** portal 变体（缺省 kjb 新1；xtjs=协同办公新2） */
  variant?: 'kjb' | 'xtjs'
  /** 未登录自动跳新1 SSO */
  sso?: boolean
  /** 登录页显示「单点登录」手动入口 */
  ssoEntry?: boolean
  /** 认证中心 OAuth（xhbt1） */
  iam?: boolean
  /** 协同办公新2集成（cos） */
  cos?: boolean
  /** 主题切换限超管（科慧通正式线） */
  adminOnlyTheme?: boolean
}

export const EDITIONS: Record<string, EditionDef> = {
  // ── 科慧通正式线（企业版三套部署）──
  production: {
    base: '/kht/',
    outDir: 'kht-prod',
    brand: 'kjb',
    favicon: 'favicon-portal.ico',
    layout: 'portal',
    sso: true,
    ssoEntry: true,
    adminOnlyTheme: true,
  },
  production2: {
    base: '/kht/',
    outDir: 'kht-prod2',
    brand: 'xtjs',
    favicon: 'favicon-xtjs.ico',
    layout: 'portal',
    variant: 'xtjs',
    cos: true,
    adminOnlyTheme: true,
  },
  xhbt1: {
    base: '/kht/',
    outDir: 'kht-xhbt1',
    iam: true,
  },
  development2: {
    base: '/kht/',
    brand: 'xtjs',
    favicon: 'favicon-xtjs.ico',
    layout: 'portal',
    variant: 'xtjs',
    cos: true,
  },

  // ── 对外发布线 ──
  community: {
    modules: 'editor,ai',
    base: '/',
    outDir: 'dist',
  },
  xhbt2: {
    // iam：认证中心 OAuth 登录（2026-11-19 切换：未登录自动跳授权中心，
    // 自助注册经 TRIAL_REGISTER_ENABLED=false 关闭，配额/验证码/置灰锁保留）
    // 2026-11-20 前缀随容器名再更名 demo-knowledge-edit（对齐 demo-knowledge-auth；
    // knowledge-edit 名字预留给企业版）
    modules: 'editor,ai,collab,knowledge,iam',
    base: '/demo-knowledge-edit/',
    outDir: 'dist-xhbt2',
    title: '信恒知枢·文档',
    favicon: 'zhiedit-logo-32.png',
    iam: true,
  },
  test: {},

  // ── 本机开发档位 ──
  development: { ssoEntry: true },
  collab: { modules: 'editor,collab' },
  editor: { modules: 'editor,ai' },
  kb: { modules: 'knowledge' },
  'no-collab': { modules: 'editor,ai,knowledge' },
  'no-kb': { modules: 'editor,ai,collab' },
}

const ALL_MODULES = 'editor,ai,collab,knowledge,openapi,iam,sso,cos,docassist'

/** 解析某 mode 的生效组合：表值 + env 覆盖（env 显式设置优先） */
export function resolveEdition(
  mode: string,
  env: Record<string, string | undefined> = {},
): {
  /** edition 名（= mode 名，运行时定制层按它取版本定制） */
  name: string
  modules: string
  base: string
  outDir: string
  brand: string
  title: string
  favicon: string
  layout: 'portal' | 'classic'
  variant: 'kjb' | 'xtjs'
  sso: boolean
  ssoEntry: boolean
  iam: boolean
  cos: boolean
  adminOnlyTheme: boolean
} {
  const def = EDITIONS[mode] ?? {}
  return {
    name: mode,
    modules: env.VITE_MODULES?.trim() || def.modules || ALL_MODULES,
    base: env.VITE_BASE?.trim() || def.base || '/',
    outDir: def.outDir || 'kht',
    brand: env.VITE_TENANT_ID?.trim() || def.brand || 'default',
    title: env.VITE_APP_TITLE?.trim() || def.title || '信恒知枢',
    favicon: env.VITE_APP_FAVICON?.trim() || def.favicon || 'favicon.svg',
    layout: def.layout || 'classic',
    variant: def.variant || 'kjb',
    sso: def.sso === true,
    ssoEntry: def.ssoEntry === true,
    iam: def.iam === true,
    cos: def.cos === true,
    adminOnlyTheme: def.adminOnlyTheme === true,
  }
}
