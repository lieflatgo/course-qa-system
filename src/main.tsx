import { useCallback, useEffect, useState, type FormEvent } from 'react'
import { createRoot } from 'react-dom/client'
import {
  BookOpen,
  Check,
  ChevronRight,
  Grid2x2,
  Search,
  Settings2,
  Plus,
  Trash2,
  Pencil,
  ArrowUpRight,
  Eye,
  EyeOff,
  CircleHelp,
  Monitor,
  ChevronDown,
  KeyRound,
} from 'lucide-react'
import {
  api,
  openCourse,
  remember,
  save as savePref,
  type Model,
  type Endpoint,
  type Course,
  type Notice,
} from './api'
import { Busy, Dialog, IconButton } from './ui'
import { Workspace } from './Workspace'
import './style.css'

type Role = 'chat' | 'embedding'
function ConnectionForm({
  kind,
  config,
  update,
}: {
  kind: Role
  config: Endpoint
  update: (m: Model) => void
}) {
  const isChat = kind === 'chat'
  const [base, setBase] = useState(config.base)
  const [key, setKey] = useState('')
  const [visible, show] = useState(false)
  const [models, list] = useState<string[]>([])
  const [ticket, tested] = useState('')
  const [model, choose] = useState('')
  const [busy, wait] = useState('')
  const [error, fail] = useState('')
  const [note, message] = useState('')
  function reset() {
    tested('')
    list([])
    choose('')
    fail('')
    message('')
  }
  async function submit(action: string) {
    if (busy) return
    wait(action)
    fail('')
    message('')
    try {
      if (action === 'test') {
        reset()
        const r = await api<{ models: string[]; ticket: string; base: string }>('model/test', {
          base,
          key,
          kind,
        })
        const sorted = [...r.models].sort(
          (a, b) =>
            Number(/embed|bge-|e5-/i.test(a) === isChat) - Number(/embed|bge-|e5-/i.test(b) === isChat),
        )
        setBase(r.base)
        list(sorted)
        tested(r.ticket)
        if (config.enabled && r.models.includes(config.model)) choose(config.model)
        message('连接成功，获取到 ' + r.models.length + ' 个模型。')
      } else {
        const result =
          action === 'disable'
            ? await api<Model>('model?kind=' + kind, undefined, 'DELETE')
            : await api<Model>('model', { kind, base, key, model, ticket })
        update(result)
        setKey('')
        reset()
        show(false)
        message(action === 'disable' ? '已停用' : '验证通过，已启用')
      }
    } catch (e) {
      fail((e as Error).message)
    } finally {
      wait('')
    }
  }
  const reuse = config.enabled && config.base === base
  return (
    <form
      className="provider"
      onSubmit={(e) => {
        e.preventDefault()
        submit(ticket && model ? 'save' : 'test')
      }}
    >
      <div className="row between">
        <h3>{isChat ? '大语言模型' : 'Embedding 向量模型'}</h3>
        <span className={config.enabled ? 'connected' : ''}>{config.enabled ? '已启用' : '未启用'}</span>
      </div>
      <p className="hint">
        {config.enabled
          ? config.model
          : isChat
            ? '生成课程回答和思维导图'
            : '用于资料定位和问答的语义检索'}
      </p>
      <fieldset disabled={!!busy}>
        <label>
          API 地址（Base URL）
          <input
            required
            type="url"
            value={base}
            placeholder="https://token.nbu.edu.cn"
            onChange={(e) => {
              setBase(e.target.value)
              reset()
            }}
          />
        </label>
        <label>
          API Key
          <div className="password">
            <input
              type={visible ? 'text' : 'password'}
              required={!reuse}
              autoComplete="new-password"
              value={key}
              placeholder={reuse ? '留空沿用当前密钥' : '粘贴 API Key'}
              onChange={(e) => {
                setKey(e.target.value)
                reset()
              }}
            />
            <IconButton title={visible ? '隐藏密钥' : '显示密钥'} onClick={() => show(!visible)}>
              {visible ? <EyeOff /> : <Eye />}
            </IconButton>
          </div>
        </label>
        <button
          className="button wide test"
          type="button"
          disabled={!base.trim() || (!reuse && !key.trim())}
          onClick={() => submit('test')}
        >
          {busy === 'test' ? <Busy text="正在获取模型…" /> : '测试连接并获取模型'}
        </button>
        <label>
          模型名称
          <select
            disabled={!ticket}
            value={model}
            onChange={(e) => {
              choose(e.target.value)
              fail('')
            }}
          >
            <option value="">{ticket ? '请选择对应类型的模型' : '请先测试连接'}</option>
            {models.map((m) => (
              <option key={m} value={m}>
                {m}
              </option>
            ))}
          </select>
        </label>
        <div aria-live="polite" className={error ? 'error' : 'success'}>
          {error || note}
        </div>
        <div className="actions">
          {config.enabled && (
            <button type="button" className="text-link" onClick={() => submit('disable')}>
              停用
            </button>
          )}
          <button className="button primary" disabled={!ticket || !model}>
            {busy === 'save' ? <Busy text="正在验证…" /> : '验证并启用'}
          </button>
        </div>
      </fieldset>
    </form>
  )
}
function Settings({
  config,
  close,
  update,
}: {
  config: Model
  close: () => void
  update: (m: Model) => void
}) {
  return (
    <Dialog title="模型设置" close={close}>
      <p className="hint">
        两栏可独立配置。填写域名将自动补全 /v1。
        <a href="https://token.nbu.edu.cn/" target="_blank" rel="noreferrer">
          宁波大学平台 <ArrowUpRight size={13} />
        </a>
      </p>
      <div className="providers">
        <ConnectionForm kind="chat" config={config} update={update} />
        <ConnectionForm kind="embedding" config={config.embedding} update={update} />
      </div>
      <div className="callout">
        <KeyRound size={16} />
        密钥仅在本机服务内存中使用。验证会发送简短请求，可能产生费用。启用向量模型后，语义检索、提问和按主题生成
        AI 导图会把查询和勾选资料的分段文本发送至向量服务。对话模型接收问题和相关摘录。
      </div>
      <div className="actions">
        <button className="button" onClick={close}>
          完成
        </button>
      </div>
    </Dialog>
  )
}

function Library({
  list,
  edit,
  remove,
}: {
  list: Course[]
  edit: (c?: Course) => void
  remove: (c: Course) => void
}) {
  const [q, setQ] = useState('')
  const visible = list.filter((c) => c.name.toLowerCase().includes(q.trim().toLowerCase()))
  return (
    <main className="library">
      <div className="row between library-heading">
        <h1>我的课程</h1>
        <div className="row">
          <label className="search-field">
            <Search />
            <input
              type="search"
              value={q}
              onChange={(e) => setQ(e.target.value)}
              placeholder="搜索课程"
            />
          </label>
          <button className="button primary" onClick={() => edit()}>
            <Plus size={18} />
            新建课程
          </button>
        </div>
      </div>
      <div className="course-grid">
        {visible.map((c, i) => (
          <article key={c.id} className={'course-card tint' + (i % 4)}>
            <button className="enter" onClick={() => openCourse(c.id)}>
              <div className="book">
                <BookOpen />
              </div>
              <h2>{c.name}</h2>
              <span>
                {new Date(c.created * 1000).toLocaleDateString('zh-CN')} · {c.total} 份资料
                {c.id === 'demo' ? ' · 示例' : ''}
              </span>
            </button>
            <div className="row">
              <IconButton title={'重命名 ' + c.name} onClick={() => edit(c)}>
                <Pencil />
              </IconButton>
              <IconButton title={'删除 ' + c.name} onClick={() => remove(c)}>
                <Trash2 />
              </IconButton>
            </div>
          </article>
        ))}
      </div>
      {!visible.length && (
        <p className="empty">{q ? '没有匹配的课程' : '新建课程，添加课件或习题开始学习。'}</p>
      )}
    </main>
  )
}

function App() {
  const [courses, list] = useState<Course[]>([])
  const [id, select] = useState(location.hash.slice(2).split('?')[0])
  const [model, setModel] = useState<Model>()
  const [modal, dialog] = useState('')
  const [target, setTarget] = useState<Course>()
  const [toast, message] = useState('')
  const [error, fail] = useState('')
  const current = courses.find((c) => c.id === id)
  const refresh = useCallback(async () => {
    const data = await api<Course[]>('courses')
    list(data)
    return data
  }, [])
  const notify: Notice = useCallback((msg) => message(msg), [])
  useEffect(() => {
    const onRoute = () => {
      select(location.hash.slice(2).split('?')[0])
      refresh().catch((e) => fail(e.message))
    }
    window.addEventListener('hashchange', onRoute)
    Promise.all([refresh(), api<Model>('model')])
      .then(([cs, cfg]) => {
        if (!location.hash && cs.length) {
          const start = cs.find((c) => c.id === remember('last-course', 'demo')) || cs[0]
          history.replaceState(null, '', '#/' + start.id)
          select(start.id)
        }
        setModel(cfg)
      })
      .catch((e) => fail(e.message))
    return () => window.removeEventListener('hashchange', onRoute)
  }, [refresh])
  useEffect(() => {
    const timer = setTimeout(() => message(''), 4400)
    return () => clearTimeout(timer)
  }, [toast])
  useEffect(() => {
    document.title = (current?.name || '课程空间') + ' · 墨阶'
    if (current) savePref('last-course', current.id)
  }, [current])
  function edit(c?: Course) {
    setTarget(c)
    dialog('edit')
  }
  function close() {
    dialog('')
  }
  async function save(e: FormEvent<HTMLFormElement>) {
    e.preventDefault()
    const name = (new FormData(e.currentTarget).get('name') as string).trim()
    if (!name) return
    try {
      if (target) await api('courses/' + target.id, { name }, 'PATCH')
      else openCourse((await api<{ id: string }>('courses', { name })).id)
      await refresh()
      close()
    } catch (e) {
      notify((e as Error).message)
    }
  }
  async function remove() {
    await api('courses/' + target!.id, undefined, 'DELETE')
    await refresh()
    close()
  }
  if (error)
    return (
      <div className="empty">
        {error}
        <button className="button" onClick={() => location.reload()}>
          重试
        </button>
      </div>
    )
  if (!model)
    return (
      <div className="empty">
        <Busy />
      </div>
    )
  return (
    <>
      <header className="topbar">
        <div className="row brand-side">
          <button
            className="brand"
            onClick={() => openCourse('')}
            title="墨阶 · 面向课程的知识问答和检索"
          >
            <img src="/logo.svg" alt="" />
            墨阶
          </button>
          <span className="vline" />
          <button className="crumb" onClick={() => openCourse('')}>
            <Grid2x2 size={16} />
            课程空间
          </button>
          {current && (
            <>
              <ChevronRight className="crumb-arrow" size={15} />
              <button className="course-name" onClick={() => dialog('switch')}>
                <b>{current.name}</b>
                <ChevronDown size={15} />
              </button>
            </>
          )}
        </div>
        <div className="row global-controls">
          <button className="mode" onClick={() => dialog('model')}>
            <span className="status-dot" />
            {model.enabled ? model.model : model.embedding.enabled ? '语义检索' : '本地模式'}
          </button>
          <button className="button model-button" onClick={() => dialog('model')} title="模型设置">
            <Settings2 size={17} />
            <span>模型设置</span>
          </button>
          <IconButton title="使用帮助" onClick={() => dialog('help')}>
            <CircleHelp />
          </IconButton>
        </div>
      </header>
      {current ? (
        <Workspace
          key={id}
          course={current}
          model={model}
          notify={notify}
          refresh={refresh}
          settings={() => dialog('model')}
        />
      ) : (
        <Library
          list={courses}
          edit={edit}
          remove={(c) => {
            setTarget(c)
            dialog('remove')
          }}
        />
      )}
      {toast && (
        <div className="toast" role="status">
          {toast}
        </div>
      )}
      {modal === 'model' && <Settings config={model} close={close} update={setModel} />}
      {modal === 'switch' && (
        <Dialog title="切换课程" close={close}>
          <div className="course-switch">
            {courses.map((c) => (
              <button
                key={c.id}
                onClick={() => {
                  openCourse(c.id)
                  close()
                }}
              >
                <BookOpen />
                {c.name}
                {c.id === 'demo' ? '（示例）' : ''}
                {c.id === id && <Check />}
              </button>
            ))}
          </div>
          <button className="button wide" onClick={() => edit()}>
            <Plus size={17} />
            新建课程
          </button>
        </Dialog>
      )}
      {modal === 'edit' && (
        <Dialog title={target ? '重命名课程' : '新建课程'} close={close}>
          <form onSubmit={save}>
            <label>
              课程名称
              <input
                name="name"
                autoFocus
                defaultValue={target?.name}
                placeholder="例如，计算机网络"
                required
                maxLength={60}
              />
            </label>
            <div className="actions">
              <button type="button" className="button" onClick={close}>
                取消
              </button>
              <button className="button primary">{target ? '保存' : '创建课程'}</button>
            </div>
          </form>
        </Dialog>
      )}
      {modal === 'remove' && (
        <Dialog title="删除课程" close={close}>
          <p>将永久删除“{target?.name}”的本地资料和全部对话，无法撤销。</p>
          <div className="actions">
            <button className="button" onClick={close}>
              取消
            </button>
            <button className="button danger" onClick={remove}>
              删除课程
            </button>
          </div>
        </Dialog>
      )}
      {modal === 'help' && (
        <Dialog title="墨阶使用帮助" close={close}>
          <div className="help">
            <h3>课程资料</h3>
            <p>
              在课程空间新建课程。添加 PDF、PPTX、DOCX、TXT 或 MD，每份最多 80 MB。
              {model.office
                ? '已检测到 LibreOffice，也支持 PPT 和 DOC。'
                : '未安装 LibreOffice 时，现代 Office 文档使用文字预览。'}
              扫描件仅可预览，检索前请先做文字识别。
            </p>
            <h3>资料与问答</h3>
            <p>
              点击文件名查看原文，勾选框限定检索和提问范围。回答中的数字可跳转到原页。本地模式显示相关摘录，连接模型后可生成回答。
            </p>
            <h3>学习工具</h3>
            <p>
              检索可定位关键字，导图按所选资料或指定主题生成。生成结果仅在工具栏中展示。双击预览页可放大，按
              Esc 退出展开模式。
            </p>
            <div className="callout">
              <Monitor size={17} />
              课程和对话保存在此电脑。示例课程可在课程空间删除。
            </div>
          </div>
        </Dialog>
      )}
    </>
  )
}
createRoot(document.getElementById('root')!).render(<App />)
