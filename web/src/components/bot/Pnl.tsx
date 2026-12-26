import { useI18n } from '../../i18n/context'

export function Pnl({ value }: { value: number }) {
  const { f } = useI18n()
  return (
    <span className={`ml-auto font-semibold tabular-nums ${value >= 0 ? 'text-good' : 'text-critical'}`}>
      {value >= 0 ? '+' : ''}
      {f.money(value, 2)}
    </span>
  )
}
