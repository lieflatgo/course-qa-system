export interface Course {
  id: string
  name: string
  total: number
  created: number
}
export interface Source {
  id: string
  name: string
  total: number
  mode: 'pdf' | 'text'
  kind: 'page' | 'section' | 'slide'
  searchable: number
}
export interface Chat {
  id: string
  title: string
}
export interface Notebook extends Course {
  files: Source[]
  chats: Chat[]
}
export interface Page {
  number: number
  width: number
  height: number
  text?: string
}
export interface Reference {
  source: string
  number: number
  name: string
  kind: Source['kind']
  focus: string
  match?: string
  snippet: string
}
export interface Turn {
  id: string
  chat: string
  question: string
  answer: string
  refs: Reference[]
  mode: string
}
export interface Endpoint {
  enabled: boolean
  base: string
  model: string
}
export interface Model extends Endpoint {
  embedding: Endpoint
  office: boolean
}
export interface Position {
  source: string
  number: number
  focus: string
}
export interface Outline {
  root: string
  branches: { label: string; children: string[] }[]
}
export type Notice = (message: string) => void

export async function api<T>(
  url: string,
  body?: unknown,
  method = body === undefined ? 'GET' : 'POST',
): Promise<T> {
  const form = body instanceof FormData
  const response = await fetch('/api/' + url, {
    method,
    headers: { 'X-Course-App': '1', ...(!form && body ? { 'Content-Type': 'application/json' } : {}) },
    body: form ? body : JSON.stringify(body),
  }).catch(() => {
    throw new Error('无法连接本地服务，请确认程序已启动。')
  })
  if (!response.ok) {
    const error = await response.json().catch(() => ({}))
    throw new Error(error.detail || '操作失败，请重试。')
  }
  return response.json()
}

export function locationText(kind: Source['kind'], num: number) {
  return '第 ' + num + (kind === 'slide' ? ' 张' : kind === 'section' ? ' 段' : ' 页')
}

export function remember<T>(key: string, fallback: T): T {
  try {
    return JSON.parse(localStorage.getItem(key) || 'null') ?? fallback
  } catch {
    return fallback
  }
}
export function save(key: string, value: unknown) {
  try {
    localStorage.setItem(key, JSON.stringify(value))
  } catch {
    /* optional view preferences */
  }
}
export function openCourse(id: string) {
  window.location.hash = '/' + id
}
