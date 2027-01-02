import { useEffect, useId, useRef } from 'react'
import type { ButtonHTMLAttributes, ReactNode } from 'react'
import { X } from 'lucide-react'

type ButtonProps = ButtonHTMLAttributes<HTMLButtonElement> & {
  look?: 'main' | 'plain' | 'danger' | 'quiet'
  busy?: boolean
}

export function Button({ look = 'plain', busy, className, children, disabled, ...rest }: ButtonProps) {
  return (
    <button
      type="button"
      {...rest}
      className={['button', `button-${look}`, className].filter(Boolean).join(' ')}
      disabled={disabled || busy}
      aria-busy={busy || undefined}
    >
      {children}
    </button>
  )
}

type FieldProps = {
  label: string
  /** For a field that explains itself on screen. The label is still read out. */
  labelHidden?: boolean
  hint?: ReactNode
  optional?: boolean
  children: (props: { id: string; 'aria-describedby': string | undefined }) => ReactNode
}

export function Field({ label, labelHidden, hint, optional, children }: FieldProps) {
  const id = useId()
  const hintId = `${id}-hint`
  return (
    <div className="field">
      <label htmlFor={id} className={labelHidden ? 'visually-hidden' : undefined}>
        {label}
        {optional && <span className="field-optional"> (optional)</span>}
      </label>
      {children({ id, 'aria-describedby': hint ? hintId : undefined })}
      {hint && (
        <p className="field-hint" id={hintId}>
          {hint}
        </p>
      )}
    </div>
  )
}

export function Problem({ children }: { children: ReactNode }) {
  return (
    <p className="problem" role="alert">
      {children}
    </p>
  )
}

export function ErrorBox({ error, retry }: { error: Error; retry?: () => void }) {
  return (
    <div className="notice notice-bad" role="alert">
      <p>{error.message}</p>
      {retry && <Button onClick={retry}>Try again</Button>}
    </div>
  )
}

type LoadingProps = {
  label?: string
  lines?: number
  /** What will take this place, so that the screen does not jump when it comes. */
  shape?: 'text' | 'rows' | 'chart'
}

export function Loading({ label = 'Loading', lines = 3, shape = 'text' }: LoadingProps) {
  return (
    <div className={shape === 'text' ? 'loading' : `loading loading-${shape}`} role="status">
      <span className="visually-hidden">{label}</span>
      {Array.from({ length: shape === 'chart' ? 1 : lines }, (_, index) => (
        <span key={index} className="loading-line" aria-hidden="true" />
      ))}
    </div>
  )
}

type EmptyProps = {
  title: string
  /** Nothing else is on the page, so this is its main heading. */
  whole?: boolean
  beside?: ReactNode
  children?: ReactNode
}

export function Empty({ title, whole, beside, children }: EmptyProps) {
  const Title = whole ? 'h1' : 'h2'
  const words = (
    <div className="empty">
      <Title>{title}</Title>
      {children}
    </div>
  )
  if (!beside) return words
  return (
    <div className="empty-pair">
      {words}
      <div className="empty-beside">{beside}</div>
    </div>
  )
}

type PanelProps = {
  title: string
  anchor?: string
  aside?: ReactNode
  /** Moves focus to the title once this is true. */
  arrive?: boolean
  children: ReactNode
}

const focus = (element: HTMLElement | null) => element?.focus()

export function Panel({ title, anchor, aside, arrive, children }: PanelProps) {
  const id = useId()
  return (
    <section className="panel" id={anchor} aria-labelledby={id}>
      <header className="panel-head">
        <h2 id={id} tabIndex={arrive ? -1 : undefined} ref={arrive ? focus : undefined}>
          {title}
        </h2>
        {aside}
      </header>
      {children}
    </section>
  )
}

type DialogProps = {
  title: string
  close: () => void
  children: ReactNode
  /** Where it opens: beside the page, as the menu, or as the search. */
  look?: 'side' | 'menu' | 'search'
}

/** The browser's own dialog: it traps focus, closes on Escape and returns focus. */
export function Dialog({ title, close, children, look }: DialogProps) {
  const ref = useRef<HTMLDialogElement>(null)
  const id = useId()
  useEffect(() => {
    const dialog = ref.current
    if (!dialog || dialog.open) return
    // The browser puts the focus on the first button, which here is "Close".
    dialog.showModal()
    dialog.querySelector<HTMLElement>('[data-first]')?.focus()
  }, [])
  return (
    // A click on the dialog element itself is a click on the area around it.
    // Escape does the same for the keyboard.
    // eslint-disable-next-line jsx-a11y/no-noninteractive-element-interactions, jsx-a11y/click-events-have-key-events
    <dialog
      ref={ref}
      className={look ? `dialog dialog-${look}` : 'dialog'}
      aria-labelledby={id}
      onClose={close}
      onClick={(event) => {
        if (event.target === ref.current) ref.current.close()
      }}
    >
      <div className="dialog-body">
        <header className="dialog-head">
          <h2 id={id}>{title}</h2>
          <Button look="quiet" aria-label="Close" onClick={() => ref.current?.close()}>
            <X size={20} aria-hidden="true" />
          </Button>
        </header>
        {children}
      </div>
    </dialog>
  )
}
