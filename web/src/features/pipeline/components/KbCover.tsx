/**
 * 知识库自动封面：以 kb.id 为种子确定性生成——渐变底色、轨道环、
 * 星座连线与知识库名首字符。同一知识库刷新不变、不同知识库配色互异；
 * 纯 SVG 客户端生成，无需任何外部图像服务。
 */
const PALETTES: Array<{ from: string; to: string; ring: string }> = [
  { from: '#39C7EA', to: '#5B5CE2', ring: 'rgba(255,255,255,0.55)' },
  { from: '#9D7BFF', to: '#E26BB8', ring: 'rgba(255,255,255,0.5)' },
  { from: '#34D39C', to: '#1D9AB8', ring: 'rgba(255,255,255,0.5)' },
  { from: '#F2B94E', to: '#E06B6B', ring: 'rgba(255,255,255,0.55)' },
  { from: '#5CA8FF', to: '#7A5CE2', ring: 'rgba(255,255,255,0.5)' },
]

export function KbCover({
  seed,
  name,
  width = 96,
  height = 60,
  radius = 10,
}: {
  seed: number
  /** 知识库名称：取首字符作为封面主体（缺省显示星标） */
  name?: string
  width?: number
  height?: number
  radius?: number
}) {
  // LCG 伪随机：同种子序列稳定（刷新/重渲染不抖动）
  let state = (seed + 1) * 9301 + 49297
  const rnd = () => {
    state = (state * 233280 + 9301) % 233280
    return state / 233280
  }

  const palette = PALETTES[Math.abs(seed) % PALETTES.length]
  const gradId = `kbc-g-${seed}`
  const ringId = `kbc-r-${seed}`
  const initial = (name ?? '').trim().charAt(0).toUpperCase()

  // 星座：5 个节点 + 折线连接（位置由种子决定）
  const pts = Array.from({ length: 5 }, () => [14 + rnd() * 92, 12 + rnd() * 44] as const)
  const lines = pts.map((p, i) => {
    const q = pts[(i + 1) % 5]
    return (
      <line
        key={`l${i}`}
        x1={p[0].toFixed(1)}
        y1={p[1].toFixed(1)}
        x2={q[0].toFixed(1)}
        y2={q[1].toFixed(1)}
        stroke="rgba(255,255,255,0.35)"
        strokeWidth="0.8"
      />
    )
  })
  const dots = pts.map((p, i) => (
    <circle
      key={`d${i}`}
      cx={p[0].toFixed(1)}
      cy={p[1].toFixed(1)}
      r={(1.4 + (i % 3) * 0.7).toFixed(1)}
      fill="#fff"
      opacity={0.85}
    />
  ))

  return (
    <svg
      viewBox="0 0 120 72"
      style={{ width, height, flex: 'none', display: 'block', borderRadius: radius }}
      aria-hidden="true"
    >
      <defs>
        <linearGradient id={gradId} x1="0" y1="0" x2="120" y2="72" gradientUnits="userSpaceOnUse">
          <stop stopColor={palette.from} />
          <stop offset="1" stopColor={palette.to} />
        </linearGradient>
        <radialGradient id={ringId} cx="0.78" cy="0.2" r="0.9">
          <stop stopColor="rgba(255,255,255,0.28)" />
          <stop offset="1" stopColor="rgba(255,255,255,0)" />
        </radialGradient>
      </defs>
      {/* 底色 + 光晕 */}
      <rect width="120" height="72" rx={radius} fill={`url(#${gradId})`} />
      <rect width="120" height="72" rx={radius} fill={`url(#${ringId})`} />
      {/* 轨道环（右上角，部分出画） */}
      <circle cx="102" cy="12" r="26" fill="none" stroke={palette.ring} strokeWidth="1.1" opacity="0.7" />
      <circle cx="102" cy="12" r="17" fill="none" stroke="rgba(255,255,255,0.25)" strokeWidth="0.8" />
      {/* 星座 */}
      <g>{lines}</g>
      {dots}
      {/* 名称首字符 */}
      {initial ? (
        <text
          x="14"
          y="60"
          fontSize="22"
          fontWeight="700"
          fill="rgba(255,255,255,0.92)"
          fontFamily="var(--font-mono, monospace)"
        >
          {initial}
        </text>
      ) : (
        <circle cx="16" cy="54" r="3.2" fill="rgba(255,255,255,0.92)" />
      )}
    </svg>
  )
}
