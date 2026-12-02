type SpinnerProps = {
  label?: string
}

export function Spinner({ label = 'Загрузка' }: SpinnerProps) {
  return (
    <div className="spinner" role="status">
      <span className="spinner__mark" aria-hidden="true" />
      <span className="sr-only">{label}</span>
    </div>
  )
}
