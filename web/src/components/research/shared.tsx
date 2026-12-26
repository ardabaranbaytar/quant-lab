import type { ReactNode } from 'react'
import type { Tone } from '../../lib/bot'

const DOT: Record<Tone, string> = {
  critical: 'bg-critical',
  warning: 'bg-warning',
  good: 'bg-good',
  info: 'bg-accent',
  neutral: 'bg-muted',
}

export function Tile({ label, value, detail, tone }: { label: string; value: string; detail: string; tone?: Tone }) {
  return (
    <div className="rounded-xl border border-line bg-surface px-4 py-3.5">
      <div className="text-xs text-muted">{label}</div>
      <div className="mt-1 flex items-center gap-2 text-2xl font-semibold text-ink">
        {tone && <span aria-hidden className={`h-2.5 w-2.5 shrink-0 rounded-full ${DOT[tone]}`} />}
        {value}
      </div>
      <div className="mt-1 text-xs text-ink-2">{detail}</div>
    </div>
  )
}

export function Legend({ items }: { items: { key: string; label: string; stroke: string; dashed?: boolean }[] }) {
  return (
    <div className="flex flex-wrap gap-x-4 gap-y-1 text-xs text-ink-2">
      {items.map((i) => (
        <span key={i.key} className="flex items-center gap-1.5">
          <span
            className="w-4 border-t-2"
            style={{ borderColor: i.stroke, borderTopStyle: i.dashed ? 'dashed' : 'solid' }}
          />
          {i.label}
        </span>
      ))}
    </div>
  )
}

export function ChartTooltip({ active, label, payload, names, format, title }: {
  active?: boolean
  label?: string
  payload?: { dataKey: string; value: number }[]
  names: Record<string, string>
  format: (v: number) => string
  title: (label: string) => string
}) {
  if (!active || !payload?.length || !label) return null
  return (
    <div className="rounded-lg border border-line bg-surface px-3 py-2 text-xs shadow-lg">
      <div className="mb-1.5 font-medium text-ink">{title(label)}</div>
      {payload.map((p) => (
        <div key={p.dataKey} className="flex items-center justify-between gap-4">
          <span className="text-ink-2">{names[p.dataKey] ?? p.dataKey}</span>
          <span className="tabular font-medium text-ink">{format(p.value)}</span>
        </div>
      ))}
    </div>
  )
}

/** A table cell whose background fades in with the size of the number: green above zero, red below. */
export function Shaded({ value, scale, children, className = '' }: {
  value: number | null
  /** The size at which the shading is at full strength. */
  scale: number
  children: ReactNode
  className?: string
}) {
  const strength = value == null ? 0 : Math.min(1, Math.abs(value) / scale)
  const hue = value != null && value < 0 ? 'var(--critical)' : 'var(--good)'
  return (
    <td
      className={`py-2 pr-4 text-right ${className}`}
      style={{ background: `color-mix(in srgb, ${hue} ${Math.round(strength * 28)}%, transparent)` }}
    >
      {children}
    </td>
  )
}

export function SectionNote({ children }: { children: ReactNode }) {
  return <p className="mt-3 text-xs text-muted">{children}</p>
}

export function BulletList({ rows }: { rows: string[] }) {
  return (
    <ul className="space-y-2 text-sm text-ink-2">
      {rows.map((row) => (
        <li key={row} className="flex gap-2">
          <span aria-hidden className="mt-2 h-1 w-1 shrink-0 rounded-full bg-muted" />
          {row}
        </li>
      ))}
    </ul>
  )
}
