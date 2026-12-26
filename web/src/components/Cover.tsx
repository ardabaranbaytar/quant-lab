import { useState } from 'react'
import { Link } from 'react-router-dom'
import { useI18n } from '../i18n/context'

const SEEN = 'opening'

/** A title sequence of a few seconds, once per tab, skippable, and not for visitors who ask for less motion. */
function Titles() {
  const { t } = useI18n()
  const [on, setOn] = useState(() => {
    try {
      if (window.matchMedia('(prefers-reduced-motion: reduce)').matches || sessionStorage.getItem(SEEN)) return false
      sessionStorage.setItem(SEEN, '1')
      return true
    } catch {
      return false
    }
  })
  if (!on) return null
  return (
    <div className="titles fixed inset-0 z-50 flex flex-col items-center justify-center gap-4 bg-[#060b16] text-[#f4f7ff]" onAnimationEnd={(e) => e.target === e.currentTarget && setOn(false)}>
      <p className="titles-line text-xs font-semibold tracking-[0.4em] uppercase">{t.opening.line}</p>
      <p className="titles-name font-serif text-7xl italic sm:text-9xl">quant-lab</p>
      <button type="button" onClick={() => setOn(false)} className="absolute right-5 bottom-5 text-xs tracking-[0.3em] uppercase opacity-70 hover:opacity-100">
        {t.opening.skip}
      </button>
    </div>
  )
}

/** The cover: the city at night, the name, and two ways in. */
export function Cover({ onSkip }: { onSkip: () => void }) {
  const { t } = useI18n()
  const caps = 'text-xs font-semibold uppercase tracking-[0.4em]'
  const button = 'px-7 py-3 text-sm font-semibold uppercase tracking-[0.18em] transition-colors'
  return (
    <section className="relative -mx-4 -mt-6 flex flex-col items-center justify-center gap-5 overflow-hidden px-4 text-center text-[#f4f7ff] sm:-mx-6 lg:-mx-8" style={{ minHeight: 'calc(100svh - 4rem)' }}>
      <Titles />
      <div aria-hidden className="slow-zoom absolute inset-0 bg-[url(/city.jpg)] bg-cover bg-center" />
      <div aria-hidden className="absolute inset-0 bg-[#060b16]/55" />
      <div className="rise relative flex flex-col items-center gap-5">
        <p className={caps}>{t.opening.welcome}</p>
        <h1 className="font-serif text-7xl leading-none font-medium italic sm:text-9xl lg:text-[11rem]">quant-lab</h1>
        <p className={caps}>{t.opening.book}</p>
        <div className="mt-4 flex flex-wrap justify-center gap-3">
          <button type="button" onClick={onSkip} className={`${button} cursor-pointer bg-[#f4f7ff] text-[#0b1630] hover:bg-white`}>
            {t.opening.see}
          </button>
          <Link to="/research" className={`${button} border border-[#f4f7ff]/70 hover:bg-white/10`}>
            {t.simple.details}
          </Link>
        </div>
        <p className="font-serif text-2xl italic sm:text-3xl">{t.opening.cover}</p>
      </div>
      <button type="button" onClick={onSkip} className="scroll-hint absolute bottom-5 cursor-pointer text-[11px] font-semibold tracking-[0.35em] text-[#f4f7ff]/80 uppercase">
        {t.opening.scroll} ↓
      </button>
    </section>
  )
}
