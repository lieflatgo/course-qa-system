import { useEffect, useState, useRef, useCallback } from 'react'
import {
  BookOpen,
  MessagesSquare,
  MessageSquare,
  Plus,
  Trash2,
  PanelLeftClose,
  PanelLeftOpen,
  SquarePen,
  FolderOpen,
  AlertCircle,
  UploadCloud,
  FileText,
  MessageCircle,
  PanelsTopLeft,
  PanelRightOpen,
} from 'lucide-react'
import {
  api,
  remember,
  save,
  type Course,
  type Notebook,
  type Model,
  type Source,
  type Notice,
  type Position,
  type Chat,
} from './api'
import { Busy, CheckBox, Dialog, DocIcon, IconButton } from './ui'
import { Preview } from './Preview'
import { ChatPanel } from './ChatPanel'
import { Studio } from './Studio'

interface WorkspaceProps {
  course: Course
  model: Model
  notify: Notice
  refresh: () => Promise<Course[]>
  settings: () => void
}
type Removal = { type: 'files' | 'chats'; id: string; name: string }
export function Workspace({ course, model, notify, refresh, settings }: WorkspaceProps) {
  const prefix = 'course-' + course.id
  const endpoint = 'courses/' + course.id
  const demo = course.id === 'demo'
  const [book, setBook] = useState<Notebook>()
  const [sources, setSources] = useState<string[]>([])
  const [pos, jump] = useState<Position>({ source: '', number: 1, focus: '' })
  const [chat, showChat] = useState('')
  const [tab, setTab] = useState('chat')
  const [left, collapseLeft] = useState(false)
  const [right, collapseRight] = useState(false)
  const [deleting, confirm] = useState<Removal>()
  const [uploading, uploadStatus] = useState('')
  const [failures, setFailures] = useState<string[]>([])
  const [dragging, drag] = useState(false)
  const [error, fail] = useState('')
  const input = useRef<HTMLInputElement>(null)
  const uploadLock = useRef(false)
  const file = book?.files.find((f) => f.id === pos.source)
  const [writing, writingStatus] = useState(false)
  const locate = useCallback(
    (p: Position) => {
      if (!book?.files.some((f) => f.id === p.source)) return notify('引用的资料已移除。')
      jump({ source: p.source, number: p.number, focus: p.focus })
      setTab('preview')
    },
    [book, notify],
  )
  useEffect(() => {
    api<Notebook>(endpoint)
      .then((b) => {
        setBook(b)
        const checked = remember<string[]>(
          prefix + '-sources',
          b.files.map((f) => f.id),
        )
        setSources(b.files.map((f) => f.id).filter((id) => checked.includes(id)))
        const saved = remember<Position | null>(prefix + '-page', null)
        const link = new URLSearchParams(location.hash.split('?')[1])
        const first = b.files.find((f) => f.id === link.get('file')) || b.files[0]
        const n = Number(link.get('page'))
        if (first && Number.isInteger(n) && n >= 1 && n <= first.total) {
          jump({ source: first.id, number: n, focus: (link.get('find') || '').slice(0, 100) })
          setTab('preview')
        } else if (saved && b.files.some((f) => f.id === saved.source)) jump(saved)
        else if (first)
          jump({ source: first.id, number: demo && first.id === 'sample0' ? 12 : 1, focus: '' })
        const savedChat = remember(prefix + '-chat', b.chats[0]?.id || '')
        showChat(b.chats.some((c) => c.id === savedChat) ? savedChat : '')
      })
      .catch((e) => fail(e.message))
  }, [demo, endpoint, prefix])
  useEffect(() => {
    if (book) {
      save(prefix + '-sources', sources)
      save(prefix + '-chat', chat)
    }
  }, [sources, chat, prefix, book])
  useEffect(() => {
    if (pos.source) save(prefix + '-page', { ...pos, focus: '' })
  }, [pos, prefix])

  async function upload(files: FileList | null) {
    if (!files?.length || uploadLock.current) return
    uploadLock.current = true
    const queue = Array.from(files)
    if (input.current) input.current.value = ''
    const errors: string[] = []
    let first = true
    for (const [i, f] of queue.entries()) {
      uploadStatus('正在导入 ' + (i + 1) + ' / ' + queue.length)
      const form = new FormData()
      form.set('file', f)
      try {
        if (f.size > 80 * 1024 ** 2) throw new Error('文件超过 80 MB')
        const doc = await api<Source>(endpoint + '/files', form)
        setBook((prev) => prev && { ...prev, files: [...prev.files, doc] })
        setSources((s) => [...s, doc.id])
        if (!doc.searchable) errors.push(f.name + ' 已导入，仅可预览。未检测到文字，请先进行 OCR。')
        if (first) {
          jump({ source: doc.id, number: 1, focus: '' })
          first = false
          setTab('preview')
        }
      } catch (e) {
        errors.push(f.name + ' · ' + (e as Error).message)
      }
    }
    uploadLock.current = false
    uploadStatus('')
    if (errors.length) setFailures(errors)
    else notify('已添加 ' + queue.length + ' 份资料')
    refresh().catch((e) => notify(e.message))
  }
  async function remove() {
    if (!deleting || !book) return
    const { id, type } = deleting
    try {
      await api(type + '/' + id, undefined, 'DELETE')
      if (type === 'chats') {
        const chats = book.chats.filter((c) => c.id !== id)
        if (id === chat) showChat(chats[0]?.id || '')
        setBook({ ...book, chats })
      } else {
        const files = book.files.filter((f) => f.id !== id)
        setSources((s) => s.filter((sid) => sid !== id))
        if (id === pos.source) jump({ source: files[0]?.id || '', number: 1, focus: '' })
        setBook({ ...book, files })
        await refresh()
      }
      confirm(undefined)
    } catch (e) {
      notify((e as Error).message)
    }
  }
  if (error) return <div className="empty">{error}</div>
  if (!book)
    return (
      <div className="empty">
        <Busy />
      </div>
    )
  const { files, chats } = book
  const all = !!files.length && files.length === sources.length
  function switchChat(id = '') {
    if (writing) return notify('当前回答尚未完成。')
    showChat(id)
    setTab('chat')
  }
  function record(c: Chat) {
    setBook((prev) => prev && { ...prev, chats: [c, ...prev.chats.filter((a) => a.id !== c.id)] })
    showChat(c.id)
  }
  const tabs = [
    ['files', '资料', BookOpen],
    ['preview', '预览', FileText],
    ['chat', '问答', MessageCircle],
    ['studio', '工具', PanelsTopLeft],
  ] as const
  return (
    <div className="workspace-wrap">
      <nav className="tabs">
        {tabs.map(([k, title, Icon]) => (
          <button
            key={k}
            className={tab === k ? 'current' : ''}
            onClick={() => {
              setTab(k)
              collapseLeft(false)
              collapseRight(false)
            }}
          >
            <Icon size={17} />
            {title}
          </button>
        ))}
      </nav>
      <main
        className={'workspace tab-' + tab + (left ? ' narrow-left' : '') + (right ? ' narrow-right' : '')}
      >
        <aside
          className={'panel files-panel' + (dragging ? ' dragging' : '')}
          onDragOver={(e) => {
            e.preventDefault()
            drag(true)
          }}
          onDragLeave={(e) => {
            if (!e.currentTarget.contains(e.relatedTarget as Node)) drag(false)
          }}
          onDrop={(e) => {
            e.preventDefault()
            drag(false)
            upload(e.dataTransfer.files)
          }}
        >
          <div className="panel-title">
            <h2>
              <BookOpen />
              课程资料
            </h2>
            <IconButton className="collapse" title="收起资料" onClick={() => collapseLeft(true)}>
              <PanelLeftClose />
            </IconButton>
          </div>
          <div className="file-area">
            <input
              type="file"
              ref={input}
              hidden
              multiple
              accept=".pdf,.ppt,.pptx,.doc,.docx,.txt,.md"
              onChange={(e) => upload(e.target.files)}
            />
            <button
              className="button primary wide add"
              onClick={() => input.current?.click()}
              disabled={!!uploading}
            >
              {uploading ? (
                <Busy text={uploading} />
              ) : (
                <>
                  <Plus size={19} />
                  添加资料
                </>
              )}
            </button>
            {files.length > 0 ? (
              <div className="select-all">
                <span>
                  全部资料 <span className="count">{files.length}</span>
                </span>
                <div className="row">
                  全选
                  <CheckBox
                    label="全选资料"
                    checked={all}
                    mixed={!!sources.length && !all}
                    onChange={() => setSources(all ? [] : files.map((f) => f.id))}
                  />
                </div>
              </div>
            ) : (
              <div className="drop-help">
                <UploadCloud />
                <p>拖放课件或作业到此处</p>
                <small>
                  PDF、PPT、Word、TXT、MD
                  <br />
                  单份最多 80 MB
                </small>
              </div>
            )}
            <div className="file-list">
              {files.map((f) => (
                <div key={f.id} className={'list-row ' + (file === f ? 'active' : '')}>
                  <button
                    className="list-label"
                    title={f.name}
                    onClick={() =>
                      locate({ source: f.id, number: file === f ? pos.number : 1, focus: '' })
                    }
                  >
                    <DocIcon name={f.name} />
                    <span>{f.name}</span>
                  </button>
                  <IconButton
                    className="delete"
                    title={'移除 ' + f.name}
                    disabled={!!uploading || writing}
                    onClick={() => confirm({ type: 'files', id: f.id, name: f.name })}
                  >
                    <Trash2 />
                  </IconButton>
                  <CheckBox
                    label={'选择 ' + f.name}
                    checked={sources.includes(f.id)}
                    onChange={() =>
                      setSources((s) => (s.includes(f.id) ? s.filter((i) => i !== f.id) : [...s, f.id]))
                    }
                  />
                </div>
              ))}
            </div>
          </div>
          <div className="history-area">
            <div className="panel-title">
              <h2>
                <MessagesSquare />
                历史对话
              </h2>
            </div>
            <button className="button wide new-chat" onClick={() => switchChat()}>
              <SquarePen size={16} />
              新建对话
            </button>
            <div className="chat-list">
              {chats.map((c) => (
                <div key={c.id} className={'list-row ' + (chat === c.id ? 'active' : '')}>
                  <button className="list-label" title={c.title} onClick={() => switchChat(c.id)}>
                    <MessageSquare />
                    <span>{c.title}</span>
                  </button>
                  <IconButton
                    title={'删除对话 ' + c.title}
                    className="delete"
                    disabled={writing}
                    onClick={() => confirm({ type: 'chats', id: c.id, name: c.title })}
                  >
                    <Trash2 />
                  </IconButton>
                </div>
              ))}
              {!chats.length && <p className="hint">开始提问后，对话会自动保存。</p>}
            </div>
          </div>
          {dragging && (
            <div className="drop-cover">
              <UploadCloud />
              松开添加资料
            </div>
          )}
        </aside>
        <Preview
          file={file}
          position={pos}
          files={files}
          locate={locate}
          notify={notify}
          upload={() => input.current?.click()}
          rememberPage={(p) => save(prefix + '-page', p)}
          restore={
            left ? (
              <IconButton title="展开资料" onClick={() => collapseLeft(false)}>
                <PanelLeftOpen />
              </IconButton>
            ) : null
          }
        />
        <ChatPanel
          book={book}
          selected={sources}
          model={model}
          chat={chat}
          record={record}
          writing={writingStatus}
          notify={notify}
          locate={locate}
          settings={settings}
          newChat={() => switchChat()}
          restore={
            right ? (
              <IconButton title="展开工具" onClick={() => collapseRight(false)}>
                <PanelRightOpen />
              </IconButton>
            ) : null
          }
        />
        <Studio
          course={course}
          selected={sources}
          model={model}
          locate={locate}
          current={pos}
          minimize={() => collapseRight(true)}
        />
      </main>
      {deleting && (
        <Dialog
          title={deleting.type === 'files' ? '移除资料' : '删除对话'}
          close={() => confirm(undefined)}
        >
          <p>
            确认删除“{deleting.name}”？
            {deleting.type === 'files' ? '历史回答会保留，相关引用将无法跳转。' : ''}
          </p>
          <div className="actions">
            <button className="button" onClick={() => confirm(undefined)}>
              取消
            </button>
            <button className="button danger" onClick={remove}>
              确认删除
            </button>
          </div>
        </Dialog>
      )}
      {!!failures.length && (
        <Dialog title="导入提示" close={() => setFailures([])}>
          {failures.map((f, i) => (
            <p key={i}>
              <AlertCircle size={16} /> {f}
            </p>
          ))}
          <button className="button wide" onClick={() => setFailures([])}>
            知道了
          </button>
        </Dialog>
      )}
    </div>
  )
}

export function EmptyFile({ upload }: { upload: () => void }) {
  return (
    <div className="empty">
      <FolderOpen />
      <p>添加资料后可在此预览原文</p>
      <button className="button" onClick={upload}>
        <Plus size={16} />
        添加资料
      </button>
    </div>
  )
}
