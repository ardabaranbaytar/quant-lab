import { useI18n } from '../i18n/context'

// The survivorship-bias study (reports/survivorship.md), total return 2010-2024 in percent.
const BIASED = 2616
const HONEST = 314

/** The cover: the flattering number is shown, struck through, and the real one takes its place. */
export function Cover({ onSkip }: { onSkip: () => void }) {
  const { t, f } = useI18n()
  return (
    <div className="relative -mx-4 -mt-6 flex flex-col items-center justify-center overflow-hidden px-4 text-center sm:-mx-6 lg:-mx-8" style={{ height: 'calc(100svh - 4rem)' }}>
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
  )
}
