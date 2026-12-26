import { useEffect, useRef, useState } from 'react'
import { useI18n } from '../i18n/context'

// The survivorship-bias study (reports/survivorship.md), total return 2010-2024 in percent.
const BIASED = 2616
const HONEST = 314
const INDEX = 557

const clamp = (v: number) => Math.min(1, Math.max(0, v))
const ease = (t: number) => t * t * (3 - 2 * t)

// The shape of the curves is illustrative; where each one ends is the study's figure, on a true linear scale.
const STEPS = 48
const wobble = (i: number, k: number) => Math.sin(i * 1.7 + k) * 0.035 + Math.sin(i * 0.63 + 2 * k) * 0.045
function curve(end: number, power: number, k: number) {
  return Array.from({ length: STEPS + 1 }, (_, i) => {
    const s = i / STEPS
    return Math.max(0, end * s ** power * (1 + (i === STEPS ? 0 : wobble(i, k))))
  })
}
const soaring = curve(BIASED, 2.6, 1)
const honest = curve(HONEST, 1.5, 1)
const index = curve(INDEX, 1.6, 4)

const path = (values: number[]) =>
  values.map((v, i) => `${i ? 'L' : 'M'}${(40 + (i / STEPS) * 880).toFixed(1)} ${(470 - (v / BIASED) * 440).toFixed(1)}`).join(' ')

/** The first screens of the home page: the same strategy, before and after hindsight is taken out of it. */
export function Opening({ onSkip }: { onSkip: () => void }) {
  const { t, f } = useI18n()
  const scenes = t.opening.scenes
  const [pos, setPos] = useState(0)
  const refs = useRef<(HTMLElement | null)[]>([])

  useEffect(() => {
    let frame = 0
    const update = () => {
      frame = 0
      const boxes = refs.current.filter((el): el is HTMLElement => !!el).map((el) => el.getBoundingClientRect())
      if (!boxes.length || !boxes[0].height) return
      const edge = boxes[0].height > 0 ? (parseFloat(getComputedStyle(document.documentElement).getPropertyValue('--top')) || 0) : 0
      let from = 0
      while (from < boxes.length - 1 && boxes[from + 1].top - edge <= 1) from++
      const to = Math.min(from + 1, boxes.length - 1)
      const span = boxes[to].top - boxes[from].top
      const raw = span > 0 ? clamp((edge - boxes[from].top) / span) : 0
      setPos(from + ease(clamp((raw - 0.1) / 0.8)))
    }
    const schedule = () => {
      if (!frame) frame = requestAnimationFrame(update)
    }
    // the header's height, so a scene fills what is left below it
    const measure = () => {
      const header = document.querySelector('header')
      document.documentElement.style.setProperty('--top', `${header?.offsetHeight ?? 0}px`)
      schedule()
    }
    measure()
    window.addEventListener('scroll', schedule, { passive: true })
    window.addEventListener('resize', measure)
    return () => {
      window.removeEventListener('scroll', schedule)
      window.removeEventListener('resize', measure)
      cancelAnimationFrame(frame)
    }
  }, [])

  // 0 = with hindsight, 1 = without
  const fix = clamp(pos)
  const main = soaring.map((v, i) => v + (honest[i] - v) * fix)
  const shown = Math.round(BIASED + (HONEST - BIASED) * fix)
  const indexIn = clamp(pos - 1)

  return (
    <section className="snap-story -mx-4 -mt-6 sm:-mx-6 lg:-mx-8">
      {/* The cover: the number is shown, struck through, and the real one takes its place. */}
      <div data-snap className="relative flex flex-col items-center justify-center overflow-hidden px-4 text-center" style={{ height: 'calc(100svh - var(--top))' }}>
        <div aria-hidden className="scene-print absolute inset-0" />
        <p className="relative font-serif text-6xl leading-none font-semibold text-muted tabular-nums sm:text-8xl">
          <span className="relative inline-block px-2">
            {f.pct(BIASED / 100, 0)}
            <span aria-hidden className="strike absolute top-1/2 -right-1 -left-1 h-[0.1em] rounded-full bg-critical" />
          </span>
        </p>
        <p className="rise relative mt-1 font-serif text-[7rem] leading-none font-semibold text-ink tabular-nums sm:text-[13rem]" style={{ animationDelay: '1.5s' }}>
          {f.pct(HONEST / 100, 0)}
        </p>
        <h1 className="rise relative mt-4 font-serif text-2xl text-ink-2 italic sm:text-4xl" style={{ animationDelay: '2s' }}>
          {t.opening.cover}
        </h1>
        <p className="relative mt-8 text-xs font-semibold tracking-[0.35em] text-muted uppercase">quant-lab</p>
        <button type="button" onClick={onSkip} className="absolute bottom-4 left-4 text-xs font-medium text-ink-2 underline-offset-4 hover:underline sm:left-8">
          {t.opening.skip} ↓
        </button>
      </div>

      <div>
      <div className="opening-stage sticky flex flex-col overflow-hidden" style={{ top: 'var(--top)', height: 'calc(100svh - var(--top))' }}>
        <div aria-hidden className="scene-print absolute inset-0" />
        <div aria-hidden className="scene-shade absolute inset-0" />
        <div className="relative mx-auto flex w-full max-w-[90rem] flex-1 flex-col justify-end gap-2 px-4 pt-4 pb-3 sm:px-8">
          <p aria-hidden className="font-serif text-6xl leading-none font-semibold text-accent tabular-nums sm:text-8xl lg:absolute lg:top-10 lg:right-8 lg:text-9xl">
            {f.pct(shown / 100, 0)}
          </p>
          {/* the chart takes the upper part; the texts scroll over the lower part */}
          <svg viewBox="0 0 960 500" preserveAspectRatio="none" className="h-[52%] w-full lg:absolute lg:top-[14%] lg:right-0 lg:h-[74%] lg:w-[62%]" role="img" aria-label={t.opening.chart}>
            <path d="M40 470 H920" stroke="var(--axis)" strokeWidth="2" vectorEffect="non-scaling-stroke" />
            <path d={path(soaring)} fill="none" stroke="var(--muted)" strokeWidth="2.5" strokeDasharray="7 7" opacity={fix * 0.8} vectorEffect="non-scaling-stroke" />
            <path d={path(index)} fill="none" stroke="var(--series-4)" strokeWidth="4" opacity={indexIn} vectorEffect="non-scaling-stroke" />
            <path d={`${path(main)} L920 470 L40 470Z`} fill="var(--series-1)" opacity="0.1" />
            <path d={path(main)} fill="none" stroke="var(--series-1)" strokeWidth="5" strokeLinejoin="round" vectorEffect="non-scaling-stroke" />
          </svg>
          <p className="text-[11px] text-muted lg:absolute lg:right-8 lg:bottom-4">
            <span className="mr-3" style={{ opacity: indexIn }}>
              <span className="mr-1 inline-block h-1 w-4 align-middle" style={{ background: 'var(--series-4)' }} />
              {t.opening.index} {f.pct(INDEX / 100, 0)}
            </span>
            {t.opening.note}
          </p>
          <div className="h-[34%] lg:hidden" />
        </div>
        <button type="button" onClick={onSkip} className="absolute top-3 right-4 z-10 text-xs font-medium text-ink-2 underline-offset-4 hover:underline lg:top-auto lg:right-auto lg:bottom-4 lg:left-8">
          {t.opening.skip} ↓
        </button>
      </div>

      <div className="relative" style={{ marginTop: 'calc(var(--top) - 100svh)' }}>
        {scenes.map((s, i) => (
          <article
            key={s.title}
            ref={(el) => {
              refs.current[i] = el
            }}
            data-snap
            className="pointer-events-none mx-auto flex max-w-[90rem] flex-col justify-end px-4 pb-12 sm:px-8 lg:justify-center lg:pb-0"
            style={{ height: 'calc(100svh - var(--top))', opacity: Math.max(0, 1 - Math.abs(pos - i) * 1.6) }}
          >
            <div className="lg:w-[36%]">
              <p className="text-xs font-semibold tracking-[0.3em] text-muted uppercase">{s.kicker}</p>
              <h2 className="mt-2 font-serif text-3xl leading-tight font-semibold text-ink sm:text-5xl">{s.title}</h2>
              <p className="mt-3 max-w-md text-base text-ink-2">{s.text}</p>
            </div>
          </article>
        ))}
      </div>
      </div>
    </section>
  )
}
