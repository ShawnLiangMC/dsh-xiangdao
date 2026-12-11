// 插件契约与工具行为测试：不依赖 DSH，也不拉起 Python 内核。
import assert from 'node:assert/strict'
import test from 'node:test'
import { ToolArgsError } from '@deepseek-ai/dsh-tools'
import { apply, Config, inject, name } from '../index.js'
import { resolveSettings } from '../src/settings.js'
import { buildTools } from '../src/tools.js'
import { assertRegistrable } from './helpers/dsh-tools-stub.mjs'

const baseSettings = Object.freeze({
  kernelRoot: '/tmp/kernel',
  skillsRoot: '/tmp/skills',
  pythonPath: 'python3',
  pythonSource: 'test',
  nodePath: 'node',
  nodeSource: 'test',
  nodeViaElectron: false,
  callTimeoutMs: 1000,
  startupTimeoutMs: 1000,
  autoSession: true,
})

const exec = { agent: {}, signal: undefined }

function fakeCtx() {
  const registered = []
  const effects = []
  return {
    registered,
    effects,
    tools: {
      register(definition) {
        assertRegistrable(definition)
        registered.push(definition)
        return () => {}
      },
    },
    effect(fn, label) {
      const dispose = fn()
      effects.push({ label, dispose })
      return dispose
    },
  }
}

function fakeBridge(responder) {
  const calls = []
  const listed = []
  return {
    calls,
    listed,
    async callTool(toolName, args, options) {
      calls.push({ toolName, args, options })
      const result = responder ? responder(toolName, args) : {}
      if (result instanceof Error) throw result
      return typeof result === 'string' ? result : JSON.stringify(result)
    },
    async listTools() {
      listed.push('listTools')
      return ['xiangdao_chat', 'xiangdao_plan', 'xiangdao_report', 'xiangdao_date_select', 'xiangdao_capabilities']
    },
    stop() {},
  }
}

function toolNamed(bridge, toolName, settings = baseSettings) {
  const tool = buildTools({ settings, bridge }).find((item) => item.name === toolName)
  assert.ok(tool, `未找到工具 ${toolName}`)
  return tool
}

test('插件元数据：具名导出齐全', () => {
  assert.equal(name, 'dsh-xiangdao')
  assert.deepEqual(inject, ['tools'])
  assert.ok(Config, '应导出 Config（schemastery schema 或替身）')
  assert.equal(typeof apply, 'function')
})

test('apply 注册六个工具并挂上清理函数', () => {
  const ctx = fakeCtx()
  apply(ctx, {})
  const names = ctx.registered.map((tool) => tool.name).sort()
  assert.deepEqual(names, [
    'xiangdao_capabilities',
    'xiangdao_chat',
    'xiangdao_date_select',
    'xiangdao_doctor',
    'xiangdao_plan',
    'xiangdao_report',
  ])
  for (const tool of ctx.registered) {
    assert.ok(tool.description.length > 20, `${tool.name} 缺少模型可见的描述`)
    assert.equal(typeof tool.parameters, 'object')
    assert.equal(typeof tool.output.schema, 'object')
    assert.equal(typeof tool.output.render, 'function')
    assert.equal(typeof tool.execute, 'function')
  }
  assert.equal(ctx.effects.length, 1)
  assert.equal(typeof ctx.effects[0].dispose, 'function')
  assert.doesNotThrow(() => ctx.effects[0].dispose())
})

test('配置错误要响亮', () => {
  assert.throws(() => resolveSettings({ callTimeoutMs: -1 }), /callTimeoutMs/)
  assert.throws(() => resolveSettings({ startupTimeoutMs: 'abc' }), /startupTimeoutMs/)
})

test('对话会话按 agent 自动绑定，显式 session_id 优先', async () => {
  const bridge = fakeBridge(() => ({ session_id: 's-1', replies: [] }))
  const chat = toolNamed(bridge, 'xiangdao_chat')
  const agentA = {}
  const agentB = {}

  await chat.execute({ message: '你好' }, { agent: agentA })
  assert.equal(bridge.calls[0].args.session_id, '')

  await chat.execute({ message: '同意' }, { agent: agentA })
  assert.equal(bridge.calls[1].args.session_id, 's-1')

  await chat.execute({ message: '你好' }, { agent: agentB })
  assert.equal(bridge.calls[2].args.session_id, '')

  await chat.execute({ message: '重来', new_session: true }, { agent: agentA })
  assert.equal(bridge.calls[3].args.session_id, '')

  await chat.execute({ message: '继续', session_id: 's-9' }, { agent: agentA })
  assert.equal(bridge.calls[4].args.session_id, 's-9')

  await assert.rejects(() => chat.execute({ message: '   ' }, exec), ToolArgsError)
})

test('关闭自动会话时不绑定', async () => {
  const bridge = fakeBridge(() => ({ session_id: 's-1' }))
  const chat = toolNamed(bridge, 'xiangdao_chat', { ...baseSettings, autoSession: false })
  const agent = {}
  await chat.execute({ message: '你好' }, { agent })
  await chat.execute({ message: '同意' }, { agent })
  assert.deepEqual(bridge.calls.map((call) => call.args.session_id), ['', ''])
})

test('方案工具：参数校验与字段映射', async () => {
  const bridge = fakeBridge(() => ({ status: 'ok' }))
  const plan = toolNamed(bridge, 'xiangdao_plan')
  const valid = { birth_datetime: '1993-05-03T11:55:00', use_date: '2026-12-20', scene: '静坐', consent: true }

  await plan.execute(valid, exec)
  assert.deepEqual(bridge.calls[0].args, valid)

  await plan.execute(
    { ...valid, use_hour: 9, duration_min: 45, tools: ['香炉', ' 香灰 '], avoid_materials: ['沉香'], is_minor: false, longitude: 116.4 },
    exec,
  )
  assert.deepEqual(bridge.calls[1].args, {
    ...valid,
    use_hour: 9,
    duration_min: 45,
    tools: ['香炉', '香灰'],
    avoid_materials: ['沉香'],
    is_minor: false,
    longitude: 116.4,
  })

  const invalid = [
    { ...valid, birth_datetime: '1993/05/03' },
    { ...valid, use_date: '2026-13-01' },
    { ...valid, scene: '' },
    { ...valid, consent: false },
    { ...valid, use_hour: 24 },
    { ...valid, duration_min: 4 },
    { ...valid, longitude: 200 },
    { ...valid, tools: '香炉' },
  ]
  for (const args of invalid) {
    await assert.rejects(() => plan.execute(args, exec), ToolArgsError, JSON.stringify(args))
  }
  assert.equal(bridge.calls.length, 2, '非法参数不应打到内核')
})

test('择吉工具：区间与星期校验', async () => {
  const bridge = fakeBridge(() => ({ status: 'ok', candidates: [] }))
  const tool = toolNamed(bridge, 'xiangdao_date_select')

  await tool.execute({ start: '2026-12-20', end: '2026-12-22', exclude_weekdays: [0, 6] }, exec)
  assert.deepEqual(bridge.calls[0].args, { start: '2026-12-20', end: '2026-12-22', exclude_weekdays: [0, 6] })

  for (const args of [
    { start: '2026-12-22', end: '2026-12-20' },
    { start: '2026-12-01', end: '2027-02-01' },
    { start: '2026-12-20', end: '2026-12-22', exclude_weekdays: [7] },
    { start: '2026-02-30', end: '2026-03-02' },
  ]) {
    await assert.rejects(() => tool.execute(args, exec), ToolArgsError, JSON.stringify(args))
  }
  assert.equal(bridge.calls.length, 1)
})

test('报告工具：格式透传与文本渲染', async () => {
  const bridge = fakeBridge(() => '# 报告')
  const report = toolNamed(bridge, 'xiangdao_report')

  assert.equal(await report.execute({ report_id: 'r-1' }, exec), '# 报告')
  assert.deepEqual(bridge.calls[0].args, { report_id: 'r-1', format: 'md' })

  await report.execute({ report_id: 'r-1', format: 'html' }, exec)
  assert.equal(bridge.calls[1].args.format, 'html')

  assert.deepEqual(report.output.render({}, '# 报告'), [{ type: 'text', text: '# 报告' }])
  await assert.rejects(() => report.execute({ report_id: ' ' }, exec), ToolArgsError)
})

test('能力清单与自检工具', async () => {
  const bridge = fakeBridge(() => ({ coverage: {}, capabilities: [] }))
  const capabilities = toolNamed(bridge, 'xiangdao_capabilities')
  const value = await capabilities.execute({}, exec)
  assert.deepEqual(value, { coverage: {}, capabilities: [] })
  assert.deepEqual(capabilities.output.render({}, { a: 1 }), [{ type: 'text', text: '{\n  "a": 1\n}' }])

  const doctor = toolNamed(bridge, 'xiangdao_doctor')
  const quiet = await doctor.execute({ probe: false }, exec)
  assert.equal(quiet.checks.length, 5)
  assert.equal(bridge.listed.length, 0)

  const probed = await doctor.execute({}, exec)
  assert.equal(probed.checks.length, 6)
  assert.equal(bridge.listed.length, 1)
  assert.equal(typeof probed.ok, 'boolean')
})

test('内核错误原样抛给模型', async () => {
  const bridge = fakeBridge(() => new Error('内核炸了'))
  const chat = toolNamed(bridge, 'xiangdao_chat')
  await assert.rejects(() => chat.execute({ message: '你好' }, exec), /内核炸了/)
})
