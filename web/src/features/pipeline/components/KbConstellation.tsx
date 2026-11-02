/** 知识库卡片「星座缩略图」：以 kb.id 作种子确定性生成 6 星 6 边的小星座，
 *  同一知识库刷新不变、不同知识库互相区分 —— 「知识即星座」的可见锚点。 */
const STAR_COLORS = ['#39C7EA', '#9D7BFF', '#34D39C', '#F2B94E', '#F26D8D', '#5CA8FF']

export function KbConstellation({ seed }: { seed: number }) {
  // LCG 伪随机：同种子序列稳定（避免 SSR/重渲染抖动）
  let state = (seed + 1) * 9301 + 49297
  const rnd = () => {
    state = (state * 233280 + 9301) % 233280
    return state / 233280
  }
  const pts = Array.from({ length: 6 }, () => [16 + rnd() * 88, 12 + rnd() * 46] as const)
  const gradId = `kbg-${seed}`
  const lines = pts.map((p, i) => {
    const q = pts[(i + 1 + Math.floor(rnd() * 2)) % 6]
    return (
      <line key={`l${i}`} x1={p[0].toFixed(1)} y1={p[1].toFixed(1)} x2={q[0].toFixed(1)} y2={q[1].toFixed(1)} stroke={`url(#${gradId})`} strokeWidth="1" />
    )
  })
  const dots = pts.map((p, i) => (
    <circle key={`d${i}`} cx={p[0].toFixed(1)} cy={p[1].toFixed(1)} r={(2.2 + (i % 3)).toFixed(1)} fill={STAR_COLORS[(i + seed) % STAR_COLORS.length]} />
  ))
  return (
    <svg viewBox="0 0 120 70" style={{ width: 74, height: 44, flex: 'none', display: 'block' }} aria-hidden="true">
      <defs>
        <linearGradient id={gradId} x1="0" y1="0" x2="120" y2="70" gradientUnits="userSpaceOnUse">
          <stop stopColor="var(--primary)" stopOpacity=".65" />
          <stop offset="1" stopColor="#9E6BFF" stopOpacity=".3" />
        </linearGradient>
      </defs>
      <g>{lines}</g>
      {dots}
    </svg>
  )
}
