import { getInitialBrand } from './branding'

// 应用全局配置。Layout 的三套头尾保持现有实现，仅从租户初始配置读取名称。
export const APP_NAME = getInitialBrand().productName

// 底部版权信息
// 主门户（一体化政务平台）
export const FOOTER_KJB = {
  copyright: '科学技术部一体化政务平台由 科学技术部信息中心 建设运行并提供相关技术服务',
  phone: '010-88654081 / 010-88654082',
  email: 'fuwu@kjb.cn',
}

// 协同办公系统
export const FOOTER_XTJS = {
  copyright: '科技部信息中心协同办公系统由  科学技术部信息中心  建设运行并提供相关技术服务',
  phone: '010-88654064 / 010-58884922',
  email: 'xtjszc@kjb.cn',
}
