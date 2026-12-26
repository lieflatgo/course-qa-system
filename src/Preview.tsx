import { useEffect, useRef, useState, type ReactNode } from 'react'
import {
  ChevronLeft,
  ChevronRight,
  FileText,
  Maximize2,
  Minimize2,
  Download,
  Minus,
  Plus,
  Scan,
  ChevronDown,
  AlertCircle,
} from 'lucide-react'
import { api, type Position, type Page, type Notice, type Source } from './api'
import { DocIcon, IconButton, Marked, Busy } from './ui'
import { EmptyFile } from './Workspace'

interface Props {
  file?: Source
  files: Source[]
  position: Position
  locate: (p: Position) => void
  notify: Notice
  upload: () => void
  restore: ReactNode
  rememberPage: (p: Position) => void
}
export function Preview({ file, files, position, locate, notify, upload, restore, rememberPage }: Props) {
  const [expanded, expand] = useState(false)
  useEffect(() => {
    function key(e: KeyboardEvent) {
      if (e.key === 'Escape') expand(false)
    }
    window.addEventListener('keydown', key)
    return () => window.removeEventListener('keydown', key)
  }, [])
  return (
    <section className={'panel preview-panel ' + (expanded ? 'expanded' : '')}>
      <div className="panel-title">
        <div className="row">
          {restore}
          <h2>
            <FileText />
            文件预览
          </h2>
        </div>
        {file && (
          <div className="row">
            <a className="icon" href={'/api/files/' + file.id} download={file.name} title="下载原文件">
              <Download />
            </a>
            <IconButton title={expanded ? '退出展开' : '展开预览'} onClick={() => expand(!expanded)}>
              {expanded ? <Minimize2 /> : <Maximize2 />}
            </IconButton>
          </div>
        )}
      </div>
      {file ? (
        <>
          <label className="file-name">
            <DocIcon name={file.name} />
            <span>{file.name}</span>
            <ChevronDown size={15} />
            <select
              aria-label="预览文件"
              title={file.name}
              value={file.id}
              onChange={(e) => locate({ source: e.target.value, number: 1, focus: '' })}
            >
              {files.map((f) => (
                <option key={f.id} value={f.id}>
                  {f.name}
                </option>
              ))}
            </select>
          </label>
          <Reader
            key={file.id}
            file={file}
            position={position}
            notify={notify}
            rememberPage={rememberPage}
          />
        </>
      ) : (
        <EmptyFile upload={upload} />
      )}
    </section>
  )
}

function Reader({
  file,
  position,
  notify,
  rememberPage,
}: {
  file: Source
  position: Position
  notify: Notice
  rememberPage: (p: Position) => void
}) {
  const [pages, setPages] = useState<Page[]>([])
  const [visible, setVisible] = useState(position.number)
  const [zoom, setZoom] = useState(100)
  const [retry, again] = useState(0)
  const [bad, broken] = useState(false)
  const scroller = useRef<HTMLDivElement>(null)
  const pageRef = useRef(position.number)
  const field = useRef<HTMLInputElement>(null)
  useEffect(() => {
    rememberPage({ source: file.id, number: visible, focus: '' })
  }, [visible, file.id])
  const fitEnd = (box: HTMLDivElement) => {
    const end = box.firstElementChild?.lastElementChild as HTMLElement | null
    if (end && box.clientHeight)
      box.style.paddingBottom = Math.max(14, box.clientHeight - end.offsetHeight - 14) + 'px'
  }
  const jumpTo = (n: number) => {
    const box = scroller.current
    if (!box) return
    const p = box.querySelector<HTMLElement>('[data-page="' + n + '"]')
    if (p) {
      fitEnd(box)
      box.scrollTop = p.offsetTop - 14
      box.scrollLeft = 0
      pageRef.current = n
      setVisible(n)
      if (field.current) field.current.value = String(n)
    }
  }
  useEffect(() => {
    let cancelled = false
    api<Page[]>('files/' + file.id + '/pages')
      .then((result) => {
        if (!cancelled) setPages(result)
      })
      .catch((e) => notify(e.message))
    return () => {
      cancelled = true
    }
  }, [file.id, notify])
  useEffect(() => {
    jumpTo(position.number)
  }, [position, pages])
  useEffect(() => {
    const node = scroller.current
    if (!node) return
    const observer = new ResizeObserver(() => {
      if (node.clientWidth) jumpTo(pageRef.current)
    })
    observer.observe(node)
    return () => observer.disconnect()
  }, [pages])
  useEffect(() => {
    jumpTo(pageRef.current)
  }, [zoom])
  function track() {
    const box = scroller.current
    if (!box?.clientHeight || !pages.length) return
    const children = box.firstElementChild!.children
    let left = 0,
      right = pages.length - 1
    while (left < right) {
      const mid = Math.ceil((left + right) / 2)
      if (
        (children[mid] as HTMLElement).offsetTop <=
        box.scrollTop + Math.min(90, box.clientHeight * 0.28)
      )
        left = mid
      else right = mid - 1
    }
    if (pageRef.current !== left + 1) {
      pageRef.current = left + 1
      setVisible(left + 1)
      if (field.current) field.current.value = String(left + 1)
    }
  }
  function submit() {
    const n = Number(field.current?.value)
    jumpTo(Number.isInteger(n) && n > 0 && n <= file.total ? n : visible)
  }
  return (
    <>
      {(!file.searchable || file.mode === 'text') && (
        <div className="preview-note">
          <AlertCircle size={14} />
          {!file.searchable
            ? '文件没有可检索文字，仅可预览'
            : file.kind === 'slide'
              ? '幻灯片文字预览'
              : '文字预览，按段定位'}
        </div>
      )}
      <div
        className="reader"
        tabIndex={0}
        aria-label="文档页面"
        ref={scroller}
        onScroll={track}
        onDoubleClick={() => setZoom(zoom === 100 ? 150 : 100)}
      >
        <div className="pages" style={{ width: zoom + '%' }}>
          {pages.map((p) => (
            <div
              key={p.number}
              data-page={p.number}
              className="sheet"
              style={p.width ? { aspectRatio: p.width + '/' + p.height } : undefined}
            >
              {file.mode === 'pdf' ? (
                Math.abs(visible - p.number) <= 2 && (
                  <img
                    draggable="false"
                    alt={'第 ' + p.number + ' 页'}
                    src={
                      '/api/files/' +
                      file.id +
                      '/pages/' +
                      p.number +
                      '?width=' +
                      (zoom > 150 ? 2000 : 1320) +
                      '&v=' +
                      retry +
                      (p.number === position.number && position.focus
                        ? '&q=' + encodeURIComponent(position.focus)
                        : '')
                    }
                    onError={() => broken(true)}
                  />
                )
              ) : (
                <div className="plain">
                  <small>
                    {file.kind === 'slide' ? '幻灯片' : '段落'} {p.number}
                  </small>
                  <p>
                    <Marked text={p.text || ''} keyword={position.focus} />
                  </p>
                </div>
              )}
            </div>
          ))}
        </div>
        {!pages.length && <Busy />}
      </div>
      {bad && (
        <button
          className="error"
          onClick={() => {
            broken(false)
            again(retry + 1)
          }}
        >
          页面加载失败，点击重试
        </button>
      )}
      <div className="toolbar">
        <div className="row">
          <IconButton title="上一页" disabled={visible <= 1} onClick={() => jumpTo(visible - 1)}>
            <ChevronLeft />
          </IconButton>
          <input
            aria-label="页码"
            inputMode="numeric"
            defaultValue={visible}
            ref={field}
            onFocus={(e) => e.target.select()}
            onBlur={submit}
            onKeyDown={(e) => {
              if (e.key === 'Enter') e.currentTarget.blur()
            }}
          />
          <span>/</span>
          <span>{file.total}</span>
          <IconButton title="下一页" disabled={visible >= file.total} onClick={() => jumpTo(visible + 1)}>
            <ChevronRight />
          </IconButton>
        </div>
        <span className="vline" />
        <div className="row">
          <IconButton title="缩小" disabled={zoom <= 50} onClick={() => setZoom(zoom - 25)}>
            <Minus />
          </IconButton>
          <button className="zoom" title="恢复 100%" onClick={() => setZoom(100)}>
            {zoom}%
          </button>
          <IconButton title="放大" disabled={zoom >= 300} onClick={() => setZoom(zoom + 25)}>
            <Plus />
          </IconButton>
          <IconButton title="适应宽度" onClick={() => setZoom(100)}>
            <Scan />
          </IconButton>
        </div>
      </div>
    </>
  )
}
