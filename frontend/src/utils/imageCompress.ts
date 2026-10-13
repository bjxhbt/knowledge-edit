// 图片上传前自动压缩：超限图片走 canvas 等比缩放 + JPEG 质量递减，
// 压缩结果不小于原文件时保留原文件；GIF 跳过（canvas 压缩会丢动画帧）。
// 口径与 docx 导入侧对齐：最长边 1600px、体积上限 1.5MB。

const SKIP_TYPES = ['image/gif']
const COMPRESS_THRESHOLD = 300 * 1024
const MAX_DIMENSION = 1600
const MAX_SIZE = 1.5 * 1024 * 1024
const QUALITY_LADDER = [0.85, 0.7, 0.5]

export interface CompressedImage {
  file: File
  compressed: boolean
  originalSize: number
}

export function formatFileSize(bytes: number): string {
  if (bytes >= 1024 * 1024) return `${(bytes / 1024 / 1024).toFixed(1)}MB`
  return `${Math.max(1, Math.round(bytes / 1024))}KB`
}

/** 读取图片原始宽高（供插入时自动适应页宽等场景复用）。 */
export function loadImageMeta(url: string): Promise<{ width: number; height: number }> {
  return new Promise((resolve, reject) => {
    const img = new Image()
    img.onload = () => resolve({ width: img.naturalWidth || 0, height: img.naturalHeight || 0 })
    img.onerror = () => reject(new Error('image load failed'))
    img.src = url
  })
}

function drawToBlob(url: string, width: number, height: number, quality: number): Promise<Blob | null> {
  return new Promise(resolve => {
    const img = new Image()
    img.onload = () => {
      try {
        const canvas = document.createElement('canvas')
        canvas.width = width
        canvas.height = height
        const ctx = canvas.getContext('2d')
        if (!ctx) return resolve(null)
        // 白底：PNG 透明区域转 JPEG 后会变黑，先铺白保证可读
        ctx.fillStyle = '#ffffff'
        ctx.fillRect(0, 0, width, height)
        ctx.drawImage(img, 0, 0, width, height)
        canvas.toBlob(blob => resolve(blob), 'image/jpeg', quality)
      } catch {
        resolve(null)
      }
    }
    img.onerror = () => resolve(null)
    img.src = url
  })
}

/** 压缩入参图片；任何异常都降级返回原文件，绝不阻断上传。 */
export async function compressImageFile(file: File): Promise<CompressedImage> {
  const originalSize = file.size
  if (SKIP_TYPES.includes(file.type) || originalSize <= COMPRESS_THRESHOLD) {
    return { file, compressed: false, originalSize }
  }
  try {
    const objectUrl = URL.createObjectURL(file)
    try {
      const meta = await loadImageMeta(objectUrl)
      const longest = Math.max(meta.width, meta.height)
      if (longest <= 0) return { file, compressed: false, originalSize }
      const needResize = longest > MAX_DIMENSION
      const needSize = originalSize > MAX_SIZE
      if (!needResize && !needSize) return { file, compressed: false, originalSize }
      const scale = needResize ? MAX_DIMENSION / longest : 1
      const width = Math.max(1, Math.round(meta.width * scale))
      const height = Math.max(1, Math.round(meta.height * scale))
      let best: Blob | null = null
      for (const quality of QUALITY_LADDER) {
        const blob = await drawToBlob(objectUrl, width, height, quality)
        if (blob && blob.size <= MAX_SIZE) {
          best = blob
          break
        }
        if (blob && (!best || blob.size < best.size)) best = blob
      }
      if (!best || best.size >= originalSize) return { file, compressed: false, originalSize }
      const name = `${file.name.replace(/\.[^.]+$/, '') || 'image'}.jpg`
      const compressed = new File([best], name, { type: 'image/jpeg', lastModified: Date.now() })
      return { file: compressed, compressed: true, originalSize }
    } finally {
      URL.revokeObjectURL(objectUrl)
    }
  } catch {
    return { file, compressed: false, originalSize }
  }
}
