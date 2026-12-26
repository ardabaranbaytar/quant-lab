import type { ReactNode } from 'react'

export type Art = 'research' | 'backtest' | 'pairs' | 'history'

/** A small drawing of what each page is about; the lines draw themselves once. */
function Drawing({ art }: { art: Art }) {
  const line = (d: string, color: string, delay = 0, dashed = false) => (
    <path
      d={d}
      fill="none"
      stroke={color}
      strokeWidth="3.5"
      strokeLinecap="round"
      strokeLinejoin="round"
      pathLength={dashed ? undefined : 1}
      strokeDasharray={dashed ? '6 8' : undefined}
      className={dashed ? undefined : 'draw-line'}
      style={{ animationDelay: `${delay}s` }}
    />
  )
  return (
    <svg viewBox="0 0 320 160" className="h-full w-full" aria-hidden>
      {art === 'research' && (
        <>
          <path d="M8 120 C70 108 130 96 200 62 S280 26 312 14 L312 92 C270 90 230 112 180 118 S70 140 8 120Z" fill="var(--series-1)" opacity="0.14" />
          {line('M8 80 H312', 'var(--axis)', 0, true)}
          {line('M8 120 C50 122 70 96 108 104 S170 70 204 82 S270 42 312 52', 'var(--series-1)')}
        </>
      )}
      {art === 'backtest' && (
        <>
          {line('M8 150 H312', 'var(--axis)', 0, true)}
          {line('M8 138 L40 128 L62 134 L94 104 L122 114 L150 88 L178 96 L204 62 L232 74 L262 44 L286 52 L312 18', 'var(--series-1)')}
          {line('M8 138 L40 134 L62 140 L94 122 L122 128 L150 114 L178 120 L204 100 L232 108 L262 90 L286 96 L312 76', 'var(--series-4)', 0.3)}
        </>
      )}
      {art === 'pairs' && (
        <>
          {line('M8 96 C40 70 62 112 98 86 S150 40 186 72 S250 90 312 40', 'var(--series-1)')}
          {line('M8 116 C40 92 62 130 98 106 S150 92 186 96 S250 110 312 62', 'var(--series-2)', 0.25)}
          {line('M150 56 V92', 'var(--ink)', 0, true)}
        </>
      )}
      {art === 'history' &&
        [38, 62, 46, 88, 70, 112, 96, 134].map((h, i) => (
          <rect
            key={i}
            x={12 + i * 38}
            y={150 - h}
            width="24"
            height={h}
            rx="4"
            fill={i % 3 === 2 ? 'var(--series-4)' : 'var(--series-1)'}
            opacity={0.45 + i * 0.07}
            className="grow-bar"
            style={{ animationDelay: `${i * 0.07}s` }}
          />
        ))}
    </svg>
  )
}

/** The band at the top of a page: the city as a faint print, the title, and the page's own drawing. */
export function Scene({ art, title, children }: { art: Art; title: string; children?: ReactNode }) {
  return (
    <header className="scene relative -mx-4 -mt-6 mb-6 overflow-hidden sm:-mx-6 lg:-mx-8">
      <div aria-hidden className="scene-print absolute inset-0" />
      <div aria-hidden className="scene-shade absolute inset-0" />
      <div className="relative grid items-center gap-6 px-4 py-9 sm:px-6 md:grid-cols-[minmax(0,1fr)_22rem] lg:px-8 lg:py-12">
        <div className="rise">
          <h1 className="max-w-3xl font-serif text-3xl leading-tight font-semibold tracking-tight text-ink sm:text-5xl">
            {title}
          </h1>
          {children && <p className="mt-3 max-w-2xl text-base text-ink-2">{children}</p>}
        </div>
        <div className="hidden h-40 md:block">
          <Drawing art={art} />
        </div>
      </div>
    </header>
  )
}
