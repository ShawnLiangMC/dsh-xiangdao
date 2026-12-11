/** 环境自检：把「装上就崩」变成一份逐项可修的清单。 */
import { spawnSync } from 'node:child_process'
import { existsSync, statSync } from 'node:fs'
import { join } from 'node:path'
import { EXPECTED_TOOLS } from './bridge.js'
import { SKILL_DIRS } from './settings.js'

function isDir(path) {
  try {
    return statSync(path).isDirectory()
  } catch {
    return false
  }
}

function version(cmd) {
  try {
    const result = spawnSync(cmd, ['--version'], { encoding: 'utf8', timeout: 8000 })
    if (result.error) return { ok: false, detail: result.error.message }
    const first = (result.stdout || result.stderr || '').trim().split('\n')[0]
    return result.status === 0 ? { ok: true, detail: first || 'ok' } : { ok: false, detail: `退出码 ${result.status}：${first}` }
  } catch (error) {
    return { ok: false, detail: String(error?.message ?? error) }
  }
}

function check(id, label, ok, detail, hint) {
  const entry = { id, label, ok, detail }
  if (!ok && hint) entry.hint = hint
  return entry
}

/**
 * @param settings resolveSettings 的结果
 * @param options.probe 是否真的拉起内核进程做一次握手（默认 true）
 * @param options.bridge 复用已有桥；不传则不探测
 */
export async function runDoctor(settings, { probe = true, bridge } = {}) {
  const checks = []

  const python = settings.pythonPath ? version(settings.pythonPath) : { ok: false, detail: '未找到解释器' }
  checks.push(
    check(
      'python',
      'Python 解释器',
      Boolean(settings.pythonPath) && python.ok,
      settings.pythonPath ? `${settings.pythonPath}（来源 ${settings.pythonSource}）→ ${python.detail}` : python.detail,
      '在 profile 的 cordis.patch.yml 里按 id: xiangdao 设置 config.pythonPath，或设置环境变量 XIANGDAO_PYTHON。内核只用标准库，3.10 及以上即可。',
    ),
  )

  const entry = settings.kernelRoot ? join(settings.kernelRoot, 'xiangdao', 'mcp_server.py') : ''
  const content = settings.kernelRoot ? join(settings.kernelRoot, 'content') : ''
  const kernelOk = Boolean(entry) && existsSync(entry) && isDir(content)
  checks.push(
    check(
      'kernel',
      'Python 内核',
      kernelOk,
      settings.kernelRoot ? `${settings.kernelRoot}` : '未找到内核目录',
      '设置 config.kernelPath 或 XIANGDAO_KERNEL_ROOT 指向含 xiangdao/ 与 content/ 的目录；或运行 npm run vendor 把内核打进 vendor/kernel。',
    ),
  )

  const missingSkills = Object.values(SKILL_DIRS).filter((name) => !settings.skillsRoot || !isDir(join(settings.skillsRoot, name)))
  checks.push(
    check(
      'skills',
      '六个技能包',
      missingSkills.length === 0,
      settings.skillsRoot
        ? missingSkills.length === 0
          ? settings.skillsRoot
          : `缺少：${missingSkills.join('、')}`
        : '未找到技能包目录',
      '设置 config.skillsRoot 或 XIANGDAO_SKILLS_ROOT 指向包含六个技能包子目录的根目录；或运行 npm run vendor -- --skills <路径> 随包分发。',
    ),
  )

  const lunar = settings.skillsRoot ? join(settings.skillsRoot, SKILL_DIRS.bazi, 'lunar_python') : ''
  checks.push(
    check(
      'lunar_python',
      '八字包内置历法库',
      Boolean(lunar) && isDir(lunar),
      lunar ? `${lunar}` : '无法定位（技能包目录缺失）',
      '八字技能包应自带 lunar_python 目录（1.4.8）。缺失说明技能包不完整，重新获取该技能包。',
    ),
  )

  const node = settings.nodePath ? version(settings.nodePath) : { ok: false, detail: '未找到 node' }
  checks.push(
    check(
      'node',
      'Node 解释器（紫微与星座本命盘需要）',
      Boolean(settings.nodePath) && node.ok,
      settings.nodePath
        ? `${settings.nodePath}（来源 ${settings.nodeSource}${settings.nodeViaElectron ? '，按 Electron 模式调用' : ''}）→ ${node.detail}`
        : node.detail,
      '设置 config.nodePath 或环境变量 BOX_AGENT_NODE。DSH 桌面端若未把 node 放进 PATH，这一步会失败。',
    ),
  )

  if (probe && bridge) {
    try {
      const tools = await bridge.listTools()
      const missing = EXPECTED_TOOLS.filter((name) => !tools.includes(name))
      checks.push(
        check(
          'bridge',
          '内核握手与工具清单',
          missing.length === 0,
          missing.length === 0 ? `已就绪：${tools.join('、')}` : `缺少工具：${missing.join('、')}`,
          '内核版本与插件预期不一致，确认 vendor/kernel 与 xiangdao-agent 同步。',
        ),
      )
    } catch (error) {
      checks.push(
        check('bridge', '内核握手与工具清单', false, String(error?.message ?? error), '先修好上面各项，再重跑 xiangdao_doctor。'),
      )
    }
  }

  const ok = checks.every((item) => item.ok)
  return {
    ok,
    checks,
    settings: {
      kernelRoot: settings.kernelRoot,
      skillsRoot: settings.skillsRoot,
      pythonPath: settings.pythonPath,
      nodePath: settings.nodePath,
      callTimeoutMs: settings.callTimeoutMs,
      startupTimeoutMs: settings.startupTimeoutMs,
      autoSession: settings.autoSession,
    },
    hint: ok
      ? '环境就绪，可以直接用 xiangdao_chat 开始对话。'
      : '按各检查项的 hint 补齐；也可以在 profile 的 cordis.patch.yml 里按 id: xiangdao 覆盖 config。',
  }
}
