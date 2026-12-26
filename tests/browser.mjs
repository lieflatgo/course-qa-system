import assert from 'node:assert/strict'
import { mkdir } from 'node:fs/promises'
import { chromium } from 'playwright'

const url = process.env.COURSE_URL || 'http://127.0.0.1:8765/'
const browser = await chromium.launch({
  channel: process.env.BROWSER_CHANNEL || (process.platform === 'win32' ? 'msedge' : undefined),
})
const page = await browser.newPage({ viewport: { width: 1440, height: 900 } })
page.setDefaultTimeout(10000)
const errors = []
page.on('pageerror', (e) => errors.push(e.message))
page.on('console', (m) => {
  if (m.type() === 'error') console.error(m.text())
})
await mkdir('tests/output', { recursive: true })
const shot = (name) => page.screenshot({ path: 'tests/output/' + name + '.png' })
const click = (text) => page.getByText(text, { exact: true }).first().click()
const checkPage = async (n) => {
  await page.waitForFunction((n) => document.querySelector('.toolbar input')?.value === String(n), n)
  await page.locator('[data-page="' + n + '"] img').evaluate((el) => el.decode())
}
const config = await (await page.request.get(url + 'api/model')).json()
if (config.enabled || config.embedding.enabled) {
  await browser.close()
  throw Error('Run against a local-mode server to avoid remote calls.')
}
let test
try {
  await page.goto(url + '#/demo', { waitUntil: 'networkidle' })
  await checkPage(12)
  assert.equal(await page.locator('.result').count(), 4)
  await shot('desktop')
  await page.locator('.result').nth(1).click()
  await checkPage(8)
  assert.match(await page.locator('.file-name span').innerText(), /pptx/)
  await page.locator('.citation').first().click()
  await checkPage(12)
  await page.getByTitle('下一页').click()
  await checkPage(13)
  await page.getByTitle('上一页').click()
  await checkPage(12)
  await page.getByTitle('展开预览').click()
  await page.keyboard.press('Escape')
  await page.locator('.expanded').waitFor({ state: 'detached' })
  const chat = await page.locator('.messages').innerText()
  const draft = page.locator('textarea')
  await draft.fill('一份未发送的草稿')
  await click('思维导图')
  await click('生成思维导图')
  await page.locator('.map-frame img').evaluate((el) => el.decode())
  assert.equal(await draft.inputValue(), '一份未发送的草稿')
  assert.equal(await page.locator('.messages').innerText(), chat)
  await shot('map')
  await page.getByTitle('放大导图').click()
  await click('资料定位')
  await page.locator('.file-list input').first().uncheck({ force: true })
  await page.waitForFunction(() => document.querySelectorAll('.result').length === 3)
  await page.locator('.select-all input').check({ force: true })
  await page.waitForFunction(() => document.querySelectorAll('.result').length === 4)
  await page.setViewportSize({ width: 1280, height: 720 })
  await shot('laptop')
  await page.setViewportSize({ width: 390, height: 844 })
  await page.locator('.tabs button').nth(2).click()
  await shot('mobile')
  assert.equal(await page.evaluate(() => document.documentElement.scrollWidth), 390)
  await page.setViewportSize({ width: 1440, height: 900 })
  await page.getByTitle('模型设置').click()
  assert.equal(await page.getByLabel('API 地址（Base URL）').count(), 2)
  assert.equal(await page.locator('.provider select:disabled').count(), 2)
  assert.equal(await page.locator('.provider .primary:disabled').count(), 2)
  await page.route('**/api/model/test', route => route.fulfill({json:{
    models:['chat-model','embedding-model'],ticket:'fixture',base:'https://example.org/v1'
  }}))
  for(const i of [0,1]){
    const form=page.locator('.provider').nth(i)
    await form.locator('input[type=url]').fill('https://example.org')
    await form.locator('input[type=password]').fill('fixture')
    await form.locator('.test').click()
    await form.locator('select').selectOption(i?'embedding-model':'chat-model')
    assert.equal(await form.locator('.primary').isEnabled(),true)
  }
  await shot('providers')
  await page.locator('.provider input[type=password]').first().fill('changed')
  assert.equal(await page.locator('.provider .primary:disabled').count(),1)
  await page.keyboard.press('Escape')
  await page.locator('.brand').click()
  await click('新建课程')
  const name = '测试课程 ' + Date.now()
  await page.locator('dialog input').fill(name)
  await click('创建课程')
  await page.locator('.course-name').getByText(name).waitFor()
  test = page.url().split('#/')[1]
  await page.locator('input[type=file]').setInputFiles({
    name: '练习.txt',
    mimeType: 'text/plain',
    buffer: Buffer.from('班级作业需要测试用例。\f课程测试设计。'),
  })
  await page.locator('.file-list .list-label').waitFor()
  await draft.fill('测试用例')
  await page.getByTitle('发送问题').click()
  await page
    .locator('.answer')
    .getByText(/班级作业/)
    .waitFor()
  await page.reload({ waitUntil: 'networkidle' })
  assert.ok((await page.locator('.answer').innerText()).includes('测试用例'))
  await page.getByTitle('移除 练习.txt').click({ force: true })
  await click('确认删除')
  await page.locator('.file-list .list-label').waitFor({ state: 'detached' })
  const courses = await (await page.request.get(url + 'api/courses')).json()
  const real = courses.find((c) => c.id === process.env.TEST_COURSE)
  if (real) {
    await page.goto(url + '#/' + real.id + '?page=23&find=测试验证')
    await checkPage(23)
    await page.locator('.result').filter({ hasText: '测试验证' }).click()
    await checkPage(23)
    await page.waitForLoadState('networkidle')
    await shot('lecture')
    await click('思维导图')
    await click('生成思维导图')
    await page.locator('.map-frame img').evaluate((el) => el.decode())
    await shot('lecture-map')
    await page.locator('.toolbar input').fill('44')
    await page.locator('.toolbar input').press('Enter')
    await checkPage(44)
    await page.waitForTimeout(200)
    assert.equal(await page.locator('.toolbar input').inputValue(), '44')
  }
  assert.deepEqual(errors, [])
  console.log('Browser checks passed')
} catch (e) {
  console.error(errors)
  await shot('failure')
  throw e
} finally {
  if (test && /^[a-f0-9]{32}$/.test(test)) {
    await page.request.delete(url + 'api/courses/' + test, { headers: { 'X-Course-App': '1' } })
  }
  await browser.close()
}
