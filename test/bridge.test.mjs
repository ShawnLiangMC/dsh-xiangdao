// 集成测试：真的拉起 Python 内核（xiangdao.mcp_server），验证握手、工具调用、会话与取消。
// 需要环境变量 XIANGDAO_KERNEL_ROOT 与 XIANGDAO_SKILLS_ROOT；缺少时整组跳过。
import assert from 'node:assert/strict'
import test from 'node:test'
import { EXPECTED_TOOLS, XiangdaoBridge } from '../src/bridge.js'
import { runDoctor } from '../src/doctor.js'
import { resolveSettings } from '../src/settings.js'

const settings = resolveSettings({})
const skip = settings.kernelRoot && settings.skillsRoot && settings.pythonPath ? false : '需要 XIANGDAO_KERNEL_ROOT 与 XIANGDAO_SKILLS_ROOT'
const e2eSkip = skip || process.env.XIANGDAO_E2E !== '1' ? '需要 XIANGDAO_E2E=1' : false

async function withBridge(fn) {
  const bridge = new XiangdaoBridge(settings)
  try {
    return await fn(bridge)
  } finally {
    bridge.stop()
  }
}

test('内核握手与工具清单', { skip }, async () => {
  await withBridge(async (bridge) => {
    const tools = await bridge.listTools()
    assert.deepEqual([...tools].sort(), [...EXPECTED_TOOLS].sort())
    assert.equal(bridge.serverInfo?.name, 'xiangdao')
    assert.equal(bridge.running, true)
  })
})

test('能力清单与对话会话', { skip }, async () => {
  await withBridge(async (bridge) => {
    const capabilities = JSON.parse(await bridge.callTool('xiangdao_capabilities', {}, { timeoutMs: 60000 }))
    assert.ok(Array.isArray(capabilities.capabilities) && capabilities.capabilities.length > 0)

    const first = JSON.parse(await bridge.callTool('xiangdao_chat', { session_id: '', message: '你好' }, { timeoutMs: 60000 }))
    assert.equal(typeof first.session_id, 'string')
    assert.ok(first.session_id.length > 0)
    assert.ok(Array.isArray(first.replies))

    const second = JSON.parse(
      await bridge.callTool('xiangdao_chat', { session_id: first.session_id, message: '同意' }, { timeoutMs: 60000 }),
    )
    assert.equal(second.session_id, first.session_id)
  })
})

test('择吉返回候选或明确说明无候选', { skip }, async () => {
  await withBridge(async (bridge) => {
    const result = JSON.parse(
      await bridge.callTool('xiangdao_date_select', { start: '2026-12-20', end: '2026-12-22' }, { timeoutMs: 120000 }),
    )
    assert.ok(['ok', 'no_candidate', 'invalid'].includes(result.status))
    if (result.status === 'ok') assert.ok(result.candidates.length > 0)
  })
})

test('已取消的调用立即失败，不打到内核', { skip }, async () => {
  await withBridge(async (bridge) => {
    const controller = new AbortController()
    controller.abort()
    await assert.rejects(
      () => bridge.callTool('xiangdao_capabilities', {}, { signal: controller.signal }),
      (error) => error.name === 'AbortError',
    )
    // 桥本身仍然可用
    const tools = await bridge.listTools()
    assert.equal(tools.length, EXPECTED_TOOLS.length)
  })
})

test('卸载后不再可用', { skip }, async () => {
  const bridge = new XiangdaoBridge(settings)
  await bridge.listTools()
  bridge.stop()
  await assert.rejects(() => bridge.ensureStarted(), /已卸载/)
})

test('环境自检全部通过', { skip }, async () => {
  await withBridge(async (bridge) => {
    const report = await runDoctor(settings, { probe: true, bridge })
    const failed = report.checks.filter((check) => !check.ok)
    assert.deepEqual(failed, [], JSON.stringify(failed, null, 2))
    assert.equal(report.ok, true)
  })
})

test('端到端：对话到出报告', { skip: e2eSkip }, async () => {
  await withBridge(async (bridge) => {
    let sessionId = ''
    let reportId = null
    const unavailable = []
    const script = ['同意', '1993-05-03 11:55', '男', '北京', '今天用香怎么安排', '静坐，有香炉和隔火片']
    let turn = 0
    const transcript = []
    while (turn < 16 && !reportId) {
      const message = script[turn] ?? '继续'
      const value = JSON.parse(await bridge.callTool('xiangdao_chat', { session_id: sessionId, message }, { timeoutMs: 180000 }))
      sessionId = value.session_id
      reportId = value.report_id
      for (const reply of value.replies ?? []) {
        if (reply.kind === 'stage' && reply.available === false) unavailable.push(`${reply.stage}：${reply.reason}`)
      }
      transcript.push(`${message} → ${(value.replies ?? []).map((reply) => reply.kind).join('/')}`)
      turn += 1
    }
    assert.ok(reportId, `未拿到 report_id，对话轨迹：\n${transcript.join('\n')}`)
    assert.deepEqual(unavailable, [], `有解读节不可用（随包技能包或 node 依赖缺失）：\n${unavailable.join('\n')}`)
    const markdown = await bridge.callTool('xiangdao_report', { report_id: reportId, format: 'md' }, { timeoutMs: 60000 })
    assert.ok(markdown.length > 500, '报告正文过短')
  })
})
