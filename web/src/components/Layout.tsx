import { useEffect, useState } from 'react'
import { NavLink, Outlet, useLocation } from 'react-router-dom'
import { useI18n } from '../i18n/context'
import { MAX_COMPARE } from '../lib/limits'
import { LanguageSwitcher } from './LanguageSwitcher'
import { Scene, type Art } from './Scene'

function ThemeToggle() {
  const { t } = useI18n()
  const [theme, setTheme] = useState<'dark' | 'light'>(() =>
    document.documentElement.dataset.theme === 'dark' ? 'dark' : 'light',
  )
  useEffect(() => {
    document.documentElement.dataset.theme = theme
  }, [theme])
  // Only a click is a choice; merely visiting stores nothing.
  const choose = (next: 'dark' | 'light') => {
    setTheme(next)
    try {
      localStorage.setItem('theme', next)
    } catch {
      /* storage unavailable */
    }
  }
  return (
    <button
      onClick={() => choose(theme === 'dark' ? 'light' : 'dark')}
      className="whitespace-nowrap rounded-lg border border-line px-2.5 py-1.5 text-xs text-ink-2 hover:text-ink"
      aria-label={theme === 'dark' ? t.theme.toLight : t.theme.toDark}
    >
      {theme === 'dark' ? t.theme.light : t.theme.dark}
    </button>
  )
}

export function Layout() {
  const { t } = useI18n()
  const { pathname } = useLocation()
  // The paper bot is the home page; a second bot lives under /bots/<name> and keeps this tab lit.
  const nav = [
    { to: '/', label: `← ${t.simple.summary}` },
    { to: '/bot', label: t.nav.bot, active: pathname === '/bot' || pathname.startsWith('/bots') },
    { to: '/research', label: t.nav.research },
    { to: '/backtest', label: t.nav.backtest },
    { to: '/pairs', label: t.nav.pairs },
    { to: '/history', label: t.nav.history },
  ]

  const scenes: Record<string, { art: Art; title: string; text?: string }> = {
    '/research': { art: 'research', title: t.research.title },
    '/backtest': { art: 'backtest', title: t.nav.backtest, text: t.backtest.emptyText },
    '/pairs': { art: 'pairs', title: t.nav.pairs, text: t.pairs.emptyText },
    '/history': { art: 'history', title: t.history.title, text: t.history.subtitle(MAX_COMPARE) },
  }
  const scene = scenes[pathname]

  return (
    <div className="min-h-screen">
      <header className={`${pathname === '/' ? 'cover-header' : ''} sticky top-0 z-10 border-b border-line bg-page/85 backdrop-blur`}>
        <div className="mx-auto flex max-w-[112rem] flex-wrap items-center gap-x-5 gap-y-2 px-4 py-3 sm:px-6 lg:px-8">
          <LanguageSwitcher />
          <span aria-hidden className="hidden h-5 w-px bg-line sm:block" />
          <NavLink to="/" className="flex shrink-0 items-center gap-2 font-semibold whitespace-nowrap text-ink">
            <img src="/favicon.svg" alt="" className="h-6 w-6" />
            quant-lab
          </NavLink>
          {/* Own row on phones so the three language buttons and the theme toggle never squeeze it. */}
          {/* The home page has no menu: the one button at its foot leads to the rest. */}
          {pathname !== '/' && (
            <nav className="order-last flex w-full gap-1 overflow-x-auto text-sm sm:order-none sm:w-auto">
              {nav.map((n) => (
                <NavLink
                  key={n.to}
                  to={n.to}
                  end={n.to === '/'}
                  className={({ isActive }) =>
                    `whitespace-nowrap rounded-md px-3 py-1.5 transition ${
                      (n.active ?? isActive) ? 'bg-surface-2 text-ink' : 'text-muted hover:text-ink'
                    }`
                  }
                >
                  {n.label}
                </NavLink>
              ))}
            </nav>
          )}
          <div className="ml-auto flex items-center gap-2">
            <a
              href="https://github.com/ardabaranbaytar/quant-lab"
              target="_blank"
              rel="noreferrer"
              className="hidden text-xs text-muted hover:text-ink sm:block"
            >
              GitHub
            </a>
            <ThemeToggle />
          </div>
        </div>
      </header>
      <main className="mx-auto max-w-[112rem] px-4 py-6 sm:px-6 lg:px-8">
        {scene && (
          <Scene key={pathname} art={scene.art} title={scene.title}>
            {scene.text}
          </Scene>
        )}
        <Outlet />
      </main>
      <footer className="mx-auto max-w-[112rem] px-4 pb-8 text-xs text-muted sm:px-6 lg:px-8">{t.footer}</footer>
    </div>
  )
}
