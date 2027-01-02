import { useEffect, useId, useRef, useState } from 'react'
import type { ReactNode } from 'react'

type Props = {
  /** What the button and the card are called. */
  label: string
  /** What the button says when that is more than its name. */
  says?: string
  button: ReactNode
  className?: string
  /** Gets a way to close the card, for what leads away from it. */
  children: (close: () => void) => ReactNode
}

/** A button of the top bar and the card that it opens. Escape, a click elsewhere and
 * moving on with the keyboard close it again. */
export function Dropdown({ label, says, button, className, children }: Props) {
  const [open, setOpen] = useState(false)
  const around = useRef<HTMLDivElement>(null)
  const opener = useRef<HTMLButtonElement>(null)
  const id = useId()

  useEffect(() => {
    if (!open) return
    const elsewhere = (event: Event) => {
      if (!around.current?.contains(event.target as Node)) setOpen(false)
    }
    const escape = (event: KeyboardEvent) => {
      if (event.key !== 'Escape') return
      setOpen(false)
      opener.current?.focus()
    }
    document.addEventListener('pointerdown', elsewhere)
    document.addEventListener('focusin', elsewhere)
    document.addEventListener('keydown', escape)
    return () => {
      document.removeEventListener('pointerdown', elsewhere)
      document.removeEventListener('focusin', elsewhere)
      document.removeEventListener('keydown', escape)
    }
  }, [open])

  return (
    <div className="dropdown" ref={around}>
      <button
        ref={opener}
        type="button"
        className={className ?? 'icon-button'}
        aria-label={says ?? label}
        title={label}
        aria-expanded={open}
        aria-controls={open ? id : undefined}
        onClick={() => setOpen(!open)}
      >
        {button}
      </button>
      {open && (
        <section className="dropdown-card" id={id} aria-label={label}>
          {children(() => setOpen(false))}
        </section>
      )}
    </div>
  )
}
