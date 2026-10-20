import { readonly, shallowRef } from 'vue'

export interface BrandPalette {
  primary: string
  primaryHover?: string
  primaryActive?: string
  primarySoft?: string
  primarySubtle?: string
  focusRing?: string
}

export interface BrandShape {
  radiusSm?: string
  radiusMd?: string
  radiusLg?: string
}

export interface BrandTypography {
  fontSans?: string
  baseSize?: string
}

export interface BrandDefinition {
  id: string
  productName: string
  shortName?: string
  logo?: string
  logoAlt?: string
  palette: BrandPalette
  shape?: BrandShape
  typography?: BrandTypography
}

export type BrandInput = Partial<Omit<BrandDefinition, 'palette'>> & {
  palette?: Partial<BrandPalette>
}

declare global {
  interface Window {
    __AI_GOV_BRAND__?: BrandInput
  }
}

const DEFAULT_BRAND: BrandDefinition = {
  id: 'default',
  productName: '信恒知枢',
  shortName: '知枢',
  logo: 'logo-mark.svg',
  palette: {
    primary: '#2c73c3',
    primaryHover: '#1e5a9e',
    primaryActive: '#174673',
    primarySoft: '#e8f0fb',
    primarySubtle: '#f0f6fd',
    focusRing: 'rgba(44, 115, 195, 0.28)',
  },
}

const BUILTIN_BRANDS: Record<string, BrandDefinition> = {
  default: DEFAULT_BRAND,
  kjb: {
    ...DEFAULT_BRAND,
    id: 'kjb',
  },
  xtjs: {
    ...DEFAULT_BRAND,
    id: 'xtjs',
  },
}

function modeBrandId(): string {
  const configured = import.meta.env.VITE_TENANT_ID?.trim()
  if (configured) return configured
  if (import.meta.env.MODE === 'production2' || import.meta.env.MODE === 'development2') return 'xtjs'
  if (import.meta.env.MODE === 'production') return 'kjb'
  return 'default'
}

function isHexColor(value: string): boolean {
  return /^#[0-9a-f]{6}$/i.test(value)
}

function mixHex(source: string, target: string, weight: number): string {
  if (!isHexColor(source) || !isHexColor(target)) return source
  const from = [1, 3, 5].map(index => Number.parseInt(source.slice(index, index + 2), 16))
  const to = [1, 3, 5].map(index => Number.parseInt(target.slice(index, index + 2), 16))
  const mixed = from.map((channel, index) => Math.round(channel + (to[index] - channel) * weight))
  return `#${mixed.map(channel => channel.toString(16).padStart(2, '0')).join('')}`
}

function withDerivedPalette(palette: Partial<BrandPalette> | undefined, fallback: BrandPalette): BrandPalette {
  const primary = palette?.primary || fallback.primary
  return {
    primary,
    primaryHover: palette?.primaryHover || (isHexColor(primary) ? mixHex(primary, '#000000', 0.18) : fallback.primaryHover),
    primaryActive: palette?.primaryActive || (isHexColor(primary) ? mixHex(primary, '#000000', 0.28) : fallback.primaryActive),
    primarySoft: palette?.primarySoft || (isHexColor(primary) ? mixHex(primary, '#ffffff', 0.86) : fallback.primarySoft),
    primarySubtle: palette?.primarySubtle || (isHexColor(primary) ? mixHex(primary, '#ffffff', 0.94) : fallback.primarySubtle),
    focusRing: palette?.focusRing || fallback.focusRing,
  }
}

function mergeBrand(input: BrandInput | undefined, base: BrandDefinition): BrandDefinition {
  if (!input) return base
  return {
    ...base,
    ...input,
    id: input.id || base.id,
    productName: input.productName || base.productName,
    palette: withDerivedPalette(input.palette, base.palette),
    shape: { ...base.shape, ...input.shape },
    typography: { ...base.typography, ...input.typography },
  }
}

function initialBrand(): BrandDefinition {
  const builtin = BUILTIN_BRANDS[modeBrandId()] || DEFAULT_BRAND
  return mergeBrand(typeof window === 'undefined' ? undefined : window.__AI_GOV_BRAND__, builtin)
}

const activeBrand = shallowRef<BrandDefinition>(initialBrand())

function setCssVariable(name: string, value: string | undefined) {
  if (!value) return
  document.documentElement.style.setProperty(name, value)
}

export function applyBrand(brand: BrandDefinition = activeBrand.value) {
  if (typeof document === 'undefined') return
  document.documentElement.dataset.tenant = brand.id
  document.title = brand.productName

  setCssVariable('--brand-primary', brand.palette.primary)
  setCssVariable('--brand-primary-hover', brand.palette.primaryHover)
  setCssVariable('--brand-primary-active', brand.palette.primaryActive)
  setCssVariable('--brand-primary-soft', brand.palette.primarySoft)
  setCssVariable('--brand-primary-subtle', brand.palette.primarySubtle)
  setCssVariable('--brand-focus-ring', brand.palette.focusRing)
  setCssVariable('--brand-primary-light-3', isHexColor(brand.palette.primary) ? mixHex(brand.palette.primary, '#ffffff', 0.3) : brand.palette.primarySoft)
  setCssVariable('--brand-font-sans', brand.typography?.fontSans)
  setCssVariable('--brand-font-size-base', brand.typography?.baseSize)
  setCssVariable('--brand-radius-sm', brand.shape?.radiusSm)
  setCssVariable('--brand-radius-md', brand.shape?.radiusMd)
  setCssVariable('--brand-radius-lg', brand.shape?.radiusLg)
}

async function loadPublicBrand(): Promise<BrandInput | undefined> {
  if (typeof window === 'undefined') return undefined
  try {
    const base = import.meta.env.BASE_URL || '/'
    const response = await fetch(`${base.replace(/\/$/, '')}/brand.json`, { cache: 'no-store' })
    if (!response.ok) return undefined
    return (await response.json()) as BrandInput
  } catch {
    return undefined
  }
}

export async function initializeBranding() {
  const builtin = BUILTIN_BRANDS[modeBrandId()] || DEFAULT_BRAND
  const publicBrand = await loadPublicBrand()
  const windowBrand = typeof window === 'undefined' ? undefined : window.__AI_GOV_BRAND__
  activeBrand.value = mergeBrand(windowBrand, mergeBrand(publicBrand, builtin))
  applyBrand(activeBrand.value)
}

export function setActiveBrand(brand: string | BrandInput) {
  const next = typeof brand === 'string' ? BUILTIN_BRANDS[brand] || DEFAULT_BRAND : mergeBrand(brand, activeBrand.value)
  activeBrand.value = next
  applyBrand(next)
}

export function getInitialBrand(): BrandDefinition {
  return activeBrand.value
}

export function useBranding() {
  return {
    brand: readonly(activeBrand),
    setActiveBrand,
  }
}

/** 品牌图标可达地址：相对值按部署前缀（BASE_URL）展开，绝对/根地址原样返回 */
export function brandLogoSrc(brand?: BrandDefinition | null): string {
  const logo = (brand?.logo || 'logo-mark.svg').trim()
  if (/^(https?:)?\/\//.test(logo) || logo.startsWith('/')) return logo
  const base = import.meta.env.BASE_URL || '/'
  return `${base.replace(/\/$/, '')}/${logo}`
}
