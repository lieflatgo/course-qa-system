import { useEffect, useRef, type ReactNode, type ButtonHTMLAttributes } from 'react'
import { X, LoaderCircle, Check, Minus } from 'lucide-react'

export function IconButton({
  title,
  children,
  className = '',
  ...rest
}: ButtonHTMLAttributes<HTMLButtonElement> & { title: string }) {
  return (
    <button type="button" aria-label={title} className={'icon ' + className} title={title} {...rest}>
      {children}
    </button>
  )
}

export function CheckBox({
  checked,
  mixed,
  label,
  onChange,
}: {
  checked: boolean
  mixed?: boolean
  label: string
  onChange: () => void
}) {
  return (
    <label className={'check ' + (checked || mixed ? 'on' : '')} title={label}>
      <input
        type="checkbox"
        aria-label={label}
        ref={(e) => {
          if (e) e.indeterminate = !!mixed
        }}
        checked={checked}
        onChange={onChange}
      />
      {mixed ? <Minus /> : checked && <Check />}
    </label>
  )
}

export function DocIcon({ name }: { name: string }) {
  const ext = name.split('.').pop()?.toLowerCase() ?? ''
  const [caption, color] =
    ext === 'pdf'
      ? ['PDF', '#ee5054']
      : ext.startsWith('ppt')
        ? ['P', '#ee783b']
        : ext.startsWith('doc')
          ? ['W', '#3479e7']
          : ['T', '#1ca885']
  return (
    <svg className="doc-icon" viewBox="0 0 24 27" aria-hidden="true">
      <path
        fill={color}
        d="M4 1h10l7.5 7.4V23a2.5 2.5 0 0 1-2.5 2.5H4A2.5 2.5 0 0 1 1.5 23V3.5A2.5 2.5 0 0 1 4 1Z"
      />
      <path fill="white" opacity=".54" d="M14 1v5a2.4 2.4 0 0 0 2.5 2.4h5Z" />
      <text
        x="11.5"
        y={caption === 'PDF' ? 19 : 20}
        fontSize={caption === 'PDF' ? 8 : 13}
        fill="white"
        fontWeight="800"
        textAnchor="middle"
        fontFamily="Arial"
      >
        {caption}
      </text>
    </svg>
  )
}

export function Busy({ text = '正在加载' }: { text?: string }) {
  return (
    <span className="busy">
      <LoaderCircle className="spin" size={17} />
      {text}
    </span>
  )
}

export function Dialog({
  title,
  close,
  children,
}: {
  title: string
  close: () => void
  children: ReactNode
}) {
  const ref = useRef<HTMLDialogElement>(null)
  useEffect(() => {
    ref.current?.showModal()
  }, [])
  return (
    <dialog
      ref={ref}
      aria-label={title}
      onCancel={close}
      onClick={(e) => {
        if (e.target === ref.current) close()
      }}
    >
      <div className="dialog-inner">
        <div className="row between">
          <h2>{title}</h2>
          <IconButton title="关闭" onClick={close}>
            <X />
          </IconButton>
        </div>
        {children}
      </div>
    </dialog>
  )
}

export function Marked({ text, keyword }: { text: string; keyword: string }) {
  const query = keyword.trim()
  if (!query) return text
  const escaped = Array.from(query.replace(/\s/g, ''))
    .map((s) => s.replace(/[.*+?^${}()|[\]\\]/g, '\\$&'))
    .join('\\s*')
  return text
    .split(new RegExp('(' + escaped + ')', 'gi'))
    .map((s, i) => (i % 2 ? <mark key={i}>{s}</mark> : s))
}
