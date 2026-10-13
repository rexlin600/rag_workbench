/**
 * 厂商标识图标 · 三级回退（原型注释：内置 SVG > 自链 > 首字母）：
 * 1. 后端 icon 字段（CatalogProvider.icon_url）→ <img>，加载失败自动降级；
 * 2. 品牌首字母 avatar + brand_color（model-mgmt.css 的 --bd-* 厂商标识色）；
 * 3. 未知厂商 → 中性 avatar（--bd-custom）。
 */
import { useState } from 'react'
import { providerBrand } from '../lib/catalog'

export function ModelMgmtProviderIcon({
  provider,
  displayName,
  iconUrl,
  size = 'md',
}: {
  provider: string | null | undefined
  displayName?: string | null
  iconUrl?: string | null
  size?: 'md' | 'xs'
}) {
  const [imgFailed, setImgFailed] = useState(false)
  const brand = providerBrand(provider)
  const letter = (displayName || brand.label || '?').trim().charAt(0).toUpperCase()
  const cls = size === 'xs' ? 'avatar sq av-xs' : 'avatar sq'

  if (iconUrl && !imgFailed) {
    return (
      <img
        src={iconUrl}
        alt={brand.label}
        className={size === 'xs' ? 'avatar sq av-xs' : 'avatar sq'}
        style={{ objectFit: 'cover', padding: 2 }}
        onError={() => setImgFailed(true)}
      />
    )
  }
  return <span className={`${cls} ${brand.av}`}>{letter}</span>
}
