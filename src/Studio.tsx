import { useState, useEffect, useRef } from 'react'
import {
  Blocks,
  PanelRightClose,
  Search,
  ArrowUpRight,
  Waypoints,
  Download,
  Plus,
  Minus,
  RefreshCw,
  ScanSearch,
  Sparkles,
} from 'lucide-react'
import {
  api,
  locationText,
  remember,
  save,
  type Model,
  type Outline,
  type Course,
  type Position,
  type Reference,
} from './api'
import { Busy, Marked, DocIcon, IconButton } from './ui'

function safeLabel(text: string) {
  const label =
    text
      .replace(/[^\p{L}\p{N} .，、。-]/gu, ' ')
      .trim()
      .slice(0, 20) || '要点'
  return (label.match(/.{1,6}/gu) || []).join('<br/>')
}
function diagram(data: Outline) {
  // Left-to-right Mermaid tree keeps short Chinese labels readable in a narrow pane.
  const lines = [
    'flowchart LR',
    '  root("' + safeLabel(data.root) + '")',
    'classDef main fill:#161616,color:#fff,stroke:#161616,stroke-width:1px',
    'classDef branch fill:#f3e7e4,color:#7a1f1f,stroke:#d8b4ac',
    'classDef leaf fill:#ffffff,color:#333330,stroke:#b9b9b2',
    'class root main',
    'linkStyle default stroke:#b9b9b2,stroke-width:1.2px',
  ]
  data.branches.forEach((b, i) => {
    lines.push('  root --- b' + i + '("' + safeLabel(b.label) + '"):::branch')
    b.children.forEach((c, j) =>
      lines.push('  b' + i + ' --- l' + i + 'x' + j + '("' + safeLabel(c) + '"):::leaf'),
    )
  })
  return lines.join('\n')
}
let nextMap = 0
function Mindmap({ data }: { data: Outline }) {
  const [url, setUrl] = useState('')
  const [zoom, size] = useState(100)
  const [error, fail] = useState(false)
  const frame = useRef<HTMLDivElement>(null)
  useEffect(() => {
    let stale = false
    let asset = ''
    const id = 'courseGraph' + ++nextMap
    import('mermaid')
      .then(async ({ default: mermaid }) => {
        if (stale) return
        mermaid.initialize({
          startOnLoad: false,
          securityLevel: 'strict',
          suppressErrorRendering: true,
          theme: 'base',
          fontFamily: 'PingFang SC, Microsoft YaHei, Noto Sans SC, sans-serif',
          htmlLabels: false,
          flowchart: {
            htmlLabels: false,
            rankSpacing: 18,
            nodeSpacing: 12,
            padding: 6,
            diagramPadding: 6,
            curve: 'bumpX',
          },
          themeVariables: { fontSize: '15px' },
        })
        const { svg } = await mermaid.render(id, diagram(data))
        if (stale) return
        const doc = new DOMParser().parseFromString(svg, 'image/svg+xml')
        const root = doc.documentElement
        root.setAttribute('xmlns', 'http://www.w3.org/2000/svg')
        root.removeAttribute('style')
        const [, , w, h] = (root.getAttribute('viewBox') || '0 0 700 600').split(/\s+/).map(Number)
        root.setAttribute('width', String(w))
        root.setAttribute('height', String(h))
        asset = URL.createObjectURL(
          new Blob([new XMLSerializer().serializeToString(root)], { type: 'image/svg+xml' }),
        )
        setUrl(asset)
      })
      .catch(() => {
        if (!stale) fail(true)
      })
    return () => {
      stale = true
      if (asset) URL.revokeObjectURL(asset)
    }
  }, [data])
  function change(n: number) {
    const el = frame.current
    if (!el) return
    const x = (el.scrollLeft + el.clientWidth / 2) / zoom
    const y = (el.scrollTop + el.clientHeight / 2) / zoom
    size(n)
    requestAnimationFrame(() => {
      el.scrollLeft = x * n - el.clientWidth / 2
      el.scrollTop = y * n - el.clientHeight / 2
    })
  }
  if (error) return <div className="error">导图渲染失败，请缩短主题后重试。</div>
  if (!url) return <Busy text="正在绘制导图…" />
  return (
    <div className="map">
      <div className="row between">
        <b>{data.root}</b>
        <a className="icon" href={url} download="思维导图.svg" title="下载 SVG">
          <Download />
        </a>
      </div>
      <div className="map-frame" ref={frame}>
        <img
          alt={data.root + '思维导图'}
          src={url}
          style={{ width: zoom + '%' }}
          onError={() => fail(true)}
        />
      </div>
      <div className="row map-tools">
        <IconButton title="缩小导图" disabled={zoom <= 75} onClick={() => change(zoom - 25)}>
          <Minus />
        </IconButton>
        <button onClick={() => change(100)}>{zoom}%</button>
        <IconButton title="放大导图" disabled={zoom >= 450} onClick={() => change(zoom + 25)}>
          <Plus />
        </IconButton>
      </div>
    </div>
  )
}

interface Props {
  course: Course
  selected: string[]
  model: Model
  current: Position
  locate: (pos: Position) => void
  minimize: () => void
}
export function Studio({ course, selected, model, current, locate, minimize }: Props) {
  const [view, toggle] = useState('search')
  const key = 'course-' + course.id + '-search'
  const [query, search] = useState(
    () =>
      new URLSearchParams(location.hash.split('?')[1]).get('find')?.slice(0, 100) ??
      remember(key, course.id === 'demo' ? '瀑布模型' : ''),
  )
  const [q, input] = useState(query)
  const [topic, subject] = useState('')
  const [items, results] = useState<{ count: number; items: Reference[] }>()
  const [loading, load] = useState(false)
  const [error, fail] = useState('')
  const [map, setMap] = useState<Outline>()
  const [mapping, generate] = useState(false)
  const [mapError, mapFail] = useState('')
  const [local, useLocal] = useState(!model.enabled)
  const [literal, setLiteral] = useState(false)
  const semantic = model.embedding.enabled && !literal
  const [submitted, submitScope] = useState<{ scope: string; model: Model }>()
  const [run, retry] = useState(0)
  const request = useRef(0)
  const scope = selected.join(',')
  const endpoint = 'courses/' + course.id
  useEffect(() => {
    request.current++
    setMap(undefined)
    generate(false)
    mapFail('')
  }, [scope, model])
  useEffect(() => {
    useLocal(!model.enabled)
  }, [model])
  useEffect(() => {
    let cancelled = false
    results(undefined)
    fail('')
    load(false)
    if (query && scope && (!semantic || (submitted?.scope === scope && submitted.model === model))) {
      load(true)
      api<{ count: number; items: Reference[] }>(endpoint + '/search', {
        query,
        sources: scope.split(','),
        local: !semantic,
      })
        .then((r) => {
          if (!cancelled) results(r)
        })
        .catch((e) => {
          if (!cancelled) fail(e.message)
        })
        .finally(() => {
          if (!cancelled) load(false)
        })
    }
    return () => {
      cancelled = true
    }
  }, [query, scope, endpoint, run, semantic, submitted, model])
  useEffect(() => {
    submitScope(undefined)
  }, [model, scope])
  async function build() {
    if (!scope || mapping) return
    const id = ++request.current
    generate(true)
    mapFail('')
    setMap(undefined)
    try {
      const data = await api<Outline>(endpoint + '/map', { query: topic, sources: selected, local })
      if (id === request.current) setMap(data)
    } catch (e) {
      if (id === request.current) mapFail((e as Error).message)
    } finally {
      if (id === request.current) generate(false)
    }
  }
  return (
    <aside className="panel studio-panel">
      <div className="panel-title">
        <h2>
          <Blocks />
          学习工具
        </h2>
        <IconButton className="collapse" title="收起工具" onClick={minimize}>
          <PanelRightClose />
        </IconButton>
      </div>
      <div className="tiles">
        <button
          className={'tile search-tile ' + (view === 'search' ? 'chosen' : '')}
          onClick={() => toggle('search')}
        >
          <img src="/search.svg" alt="" />
          资料定位
        </button>
        <button
          className={'tile map-tile ' + (view === 'map' ? 'chosen' : '')}
          onClick={() => toggle('map')}
        >
          <img src="/map.svg" alt="" />
          思维导图
        </button>
      </div>
      <div className="studio-body" hidden={view !== 'search'}>
        {model.embedding.enabled && (
          <div className="search-mode">
            <button
              className={semantic ? 'active' : ''}
              onClick={() => {
                setLiteral(false)
                submitScope(undefined)
              }}
            >
              语义检索
            </button>
            <button className={literal ? 'active' : ''} onClick={() => setLiteral(true)}>
              原文精确查找
            </button>
          </div>
        )}
        <form
          className="search-field"
          onSubmit={(e) => {
            e.preventDefault()
            search(q.trim())
            save(key, q.trim())
            submitScope({ scope, model })
            retry(run + 1)
          }}
        >
          <Search />
          <input
            type="search"
            placeholder={semantic ? '描述你想找的内容' : '查找资料中的关键词'}
            aria-label="检索关键词"
            maxLength={100}
            value={q}
            onChange={(e) => {
              input(e.target.value)
              if (!e.target.value) {
                search('')
                save(key, '')
              }
            }}
          />
          <button type="submit" disabled={!q.trim() || !scope || loading}>
            检索
          </button>
        </form>
        {!scope ? (
          <p className="muted">请先勾选课程资料。</p>
        ) : loading ? (
          <Busy text={semantic ? '正在检索，首次需建立向量索引…' : '正在检索…'} />
        ) : error ? (
          <p className="error">{error}</p>
        ) : items ? (
          <>
            <div className="result-count">
              找到 <strong>{items.count}</strong> 处相关内容{items.count > 100 ? '（前 100 处）' : ''}
            </div>
            <div className="results">
              {items.items.map((r) => (
                <button
                  className={
                    'result ' + (current.source === r.source && current.number === r.number ? 'hit' : '')
                  }
                  key={r.source + r.number}
                  onClick={() => locate(r)}
                >
                  <div className="result-head">
                    <DocIcon name={r.name} />
                    <b title={r.name}>{r.name}</b>
                  </div>
                  <p>
                    <Marked text={r.snippet} keyword={query} />
                  </p>
                  <span className="loc">
                    {locationText(r.kind, r.number)}
                    {r.match && ' · ' + r.match}
                    <ArrowUpRight size={14} />
                  </span>
                </button>
              ))}
              {!items.count && (
                <div className="empty">
                  <ScanSearch />
                  <p>没有找到“{query}”</p>请尝试更短的关键词。
                </div>
              )}
            </div>
          </>
        ) : (
          <div className="empty">
            <Search />
            <p>{semantic ? '输入问题，查找语义相关的原页' : '输入关键词，定位到资料原页'}</p>
          </div>
        )}
      </div>
      <div className="studio-body map-body" hidden={view !== 'map'}>
        <form
          onSubmit={(e) => {
            e.preventDefault()
            build()
          }}
        >
          <label className="search-field">
            <Waypoints />
            <input
              maxLength={80}
              value={topic}
              onChange={(e) => subject(e.target.value)}
              placeholder="导图主题（可选）"
            />
          </label>
          {model.enabled && (
            <label className="local-toggle">
              <input type="checkbox" checked={local} onChange={(e) => useLocal(e.target.checked)} />
              仅使用本地提纲
            </label>
          )}
          <button className="button primary wide" disabled={!scope || mapping}>
            {mapping ? (
              <Busy text="正在生成…" />
            ) : map ? (
              <>
                <RefreshCw size={16} />
                重新生成
              </>
            ) : (
              <>
                <Sparkles size={16} />
                生成思维导图
              </>
            )}
          </button>
        </form>
        {mapError && <p className="error">{mapError}</p>}
        {map ? (
          <Mindmap data={map} />
        ) : (
          <p className="hint">
            {scope
              ? local
                ? '根据所选资料的标题与段落生成简要提纲。'
                : '根据所选资料的相关摘录生成导图。'
              : '请先勾选课程资料。'}
          </p>
        )}
      </div>
    </aside>
  )
}
