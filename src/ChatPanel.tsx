import { useEffect, useRef, useState, type ReactNode, Children, Fragment } from 'react'
import Markdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import {
  ArrowUp,
  MessageCircle,
  SquarePen,
  Copy,
  RotateCw,
  Layers3,
  Sparkles,
  ChevronDown,
  CornerDownRight,
  Check,
  BookOpen,
} from 'lucide-react'
import {
  api,
  locationText,
  type Notebook,
  type Model,
  type Reference,
  type Position,
  type Turn,
  type Notice,
  type Chat,
} from './api'
import { Busy, DocIcon, IconButton } from './ui'

type Jump = (p: Position) => void
function Answer({ turn, locate }: { turn: Turn; locate: Jump }) {
  function withRefs(children: ReactNode) {
    return Children.map(children, (child, index) =>
      typeof child !== 'string' ? (
        child
      ) : (
        <Fragment key={index}>
          {child.split(/(\[\d{1,3}\])/g).map((s, i) => {
            const n = Number(s.slice(1, -1))
            const ref = turn.refs[n - 1]
            if (i % 2 === 0 || !ref) return s
            return (
              <button
                key={i}
                className="citation"
                title={ref.name + ' · ' + locationText(ref.kind, ref.number)}
                onClick={() => locate(ref)}
              >
                {n}
              </button>
            )
          })}
        </Fragment>
      ),
    )
  }
  return (
    <div className="answer">
      <Markdown
        remarkPlugins={[remarkGfm]}
        skipHtml
        components={{
          p: ({ children }) => <p>{withRefs(children)}</p>,
          li: ({ children }) => <li>{withRefs(children)}</li>,
          strong: ({ children }) => <strong>{withRefs(children)}</strong>,
          a: ({ children }) => <>{children}</>,
          img: () => null,
          h1: ({ children }) => <h3>{children}</h3>,
          h2: ({ children }) => <h3>{children}</h3>,
        }}
      >
        {turn.answer}
      </Markdown>
    </div>
  )
}

function RefList({ items, locate }: { items: Reference[]; locate: Jump }) {
  return (
    <div className="ref-list">
      {items.map((ref, index) => (
        <button key={index} onClick={() => locate(ref)}>
          <span>{index + 1}</span>
          <DocIcon name={ref.name} />
          <b>{ref.name}</b>
          <small>{locationText(ref.kind, ref.number)}</small>
        </button>
      ))}
    </div>
  )
}
interface Props {
  book: Notebook
  selected: string[]
  model: Model
  chat: string
  record: (c: Chat) => void
  writing: (v: boolean) => void
  notify: Notice
  locate: Jump
  settings: () => void
  newChat: () => void
  restore: ReactNode
}
export function ChatPanel({
  book,
  selected,
  model,
  chat,
  record,
  writing,
  notify,
  locate,
  settings,
  newChat,
  restore,
}: Props) {
  const [turns, setTurns] = useState<Turn[]>([])
  const [q, setQ] = useState('')
  const [pending, wait] = useState('')
  const [error, fail] = useState('')
  const [refs, expand] = useState('')
  const [copied, showCopy] = useState('')
  const [loading, load] = useState(false)
  const box = useRef<HTMLDivElement>(null)
  const input = useRef<HTMLTextAreaElement>(null)
  const justCreated = useRef('')
  const busy = useRef(false)
  function scrollToBottom() {
    requestAnimationFrame(() => {
      if (box.current) box.current.scrollTop = box.current.scrollHeight
    })
  }
  useEffect(() => {
    if (chat && justCreated.current === chat) {
      justCreated.current = ''
      return
    }
    let ignore = false
    setTurns([])
    fail('')
    expand('')
    load(!!chat)
    setQ('')
    if (chat)
      api<Turn[]>('chats/' + chat)
        .then((data) => {
          if (ignore) return
          setTurns(data)
          if (data.length > 1) scrollToBottom()
        })
        .catch((e) => fail(e.message))
        .finally(() => {
          if (!ignore) load(false)
        })
    return () => {
      ignore = true
    }
  }, [chat])
  async function ask(text: string) {
    const question = text.trim()
    if (!question || busy.current || loading) return
    if (!selected.length) return notify('请先添加并勾选课程资料。')
    busy.current = true
    writing(true)
    wait(question)
    setQ('')
    fail('')
    scrollToBottom()
    try {
      const turn = await api<Turn>('courses/' + book.id + '/ask', {
        chat: chat || null,
        sources: selected,
        query: question,
      })
      setTurns((t) => [...t, turn])
      if (!chat) justCreated.current = turn.chat
      record({
        id: turn.chat,
        title: book.chats.find((c) => c.id === chat)?.title || question.slice(0, 32),
      })
    } catch (e) {
      fail((e as Error).message)
      setQ(question)
    } finally {
      wait('')
      busy.current = false
      writing(false)
      scrollToBottom()
    }
  }
  async function copy(t: Turn) {
    try {
      await navigator.clipboard.writeText(
        t.answer +
          '\n\n' +
          t.refs
            .map((r, i) => '[' + (i + 1) + '] ' + r.name + ' · ' + locationText(r.kind, r.number))
            .join('\n'),
      )
      showCopy(t.id)
      setTimeout(() => showCopy(''), 1600)
    } catch {
      notify('浏览器未允许复制，请手动选择文本。')
    }
  }
  return (
    <section className="panel chat-panel">
      <div className="panel-title">
        <h2>
          <MessageCircle />
          课程问答
        </h2>
        <div className="row">
          <IconButton title="新建对话" onClick={newChat}>
            <SquarePen />
          </IconButton>
          {restore}
        </div>
      </div>
      <div className="messages" ref={box}>
        {loading ? (
          <Busy />
        ) : (
          !turns.length &&
          !pending &&
          !error && (
            <div className="welcome">
              <span className="assistant-logo">
                <Sparkles />
              </span>
              <h2>关于{book.name}，想了解什么？</h2>
              <p>
                {book.files.length
                  ? '勾选左侧资料，回答中的引用可以直接打开原文。'
                  : '先在课程资料中添加课件、讲义或作业。'}
              </p>
              {selected.length > 0 && (
                <button className="button" onClick={() => ask('请概括所选资料的主要内容')}>
                  <BookOpen size={15} />
                  概括所选资料的主要内容
                  <CornerDownRight size={15} />
                </button>
              )}
            </div>
          )
        )}
        {turns.map((turn, i) => (
          <article className="turn" key={turn.id}>
            <div className="question">{turn.question}</div>
            <div className="byline">
              <span className="assistant-logo">
                <Sparkles />
              </span>
              课知助手{turn.mode !== '示例' && <span className="mode-label">{turn.mode}</span>}
            </div>
            <Answer turn={turn} locate={locate} />
            <div className="answer-actions">
              {turn.refs.length > 0 && (
                <button className="refs" onClick={() => expand(refs === turn.id ? '' : turn.id)}>
                  <Layers3 size={14} />
                  {turn.refs.length} 条引用
                  <ChevronDown size={14} className={refs === turn.id ? 'up' : ''} />
                </button>
              )}
              <IconButton title="复制回答" onClick={() => copy(turn)}>
                {copied === turn.id ? <Check /> : <Copy />}
              </IconButton>
              {i === turns.length - 1 && (
                <IconButton disabled={!!pending} title="再次提问" onClick={() => ask(turn.question)}>
                  <RotateCw />
                </IconButton>
              )}
            </div>
            {refs === turn.id && <RefList items={turn.refs} locate={locate} />}
          </article>
        ))}
        {pending && (
          <>
            <div className="question">{pending}</div>
            <Busy text="正在查找资料…" />
          </>
        )}
        {error && <p className="error">{error}</p>}
      </div>
      <div className="compose-area">
        <form
          className="composer"
          onSubmit={(e) => {
            e.preventDefault()
            ask(q)
          }}
        >
          <textarea
            placeholder={selected.length ? '基于课程资料提问…' : '请先勾选课程资料'}
            aria-label="输入问题"
            maxLength={3000}
            ref={input}
            rows={2}
            value={q}
            disabled={!!pending}
            onChange={(e) => setQ(e.currentTarget.value)}
            onKeyDown={(e) => {
              if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) {
                e.preventDefault()
                ask(q)
              }
            }}
          />
          <div className="row between">
            <span
              className="scope"
              title={book.files
                .filter((f) => selected.includes(f.id))
                .map((f) => f.name)
                .join('\n')}
            >
              <Layers3 size={15} />
              已选 {selected.length} 份资料
            </span>
            <button
              title="发送问题"
              aria-label="发送问题"
              className="send"
              disabled={!!pending || !q.trim() || !selected.length}
            >
              <ArrowUp size={21} />
            </button>
          </div>
        </form>
        <button className="disclaimer" onClick={settings}>
          {model.enabled ? 'AI 回答可能有误，请核对原文' : '本地模式提供原文摘录，连接模型可生成回答'}
        </button>
      </div>
    </section>
  )
}
