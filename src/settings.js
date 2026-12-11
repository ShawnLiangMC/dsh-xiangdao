/** 运行环境解析：把插件 config、环境变量与随包 vendor 目录合成一份可执行的设置。 */
import { spawnSync } from 'node:child_process'
import { existsSync, statSync } from 'node:fs'
import { delimiter, dirname, join, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'

/** 插件包根目录（package.json 所在处）。 */
export const PACKAGE_ROOT = resolve(dirname(fileURLToPath(import.meta.url)), '..')

/** 内核约定的六个技能包目录名，与 xiangdao/core.py 的 SKILL_DIRS 保持一致。 */
export const SKILL_DIRS = Object.freeze({
  bazi: 'mysticism-bazi-advisor',
  ziwei: 'ziwei-doushu',
  almanac: 'mysticism-lunar-almanac-professional',
  zodiac: 'mysticism-zodiac-fortune',
  yijing: 'mysticism-yijing-divination',
  scent: 'scent-of-china',
})

const DEFAULTS = Object.freeze({
  callTimeoutMs: 180000,
  startupTimeoutMs: 30000,
  autoSession: true,
})

function text(value) {
  return typeof value === 'string' ? value.trim() : ''
}

function isDir(path) {
  try {
    return statSync(path).isDirectory()
  } catch {
    return false
  }
}

function firstDir(candidates) {
  for (const candidate of candidates) {
    const value = text(candidate)
    if (value && isDir(value)) return resolve(value)
  }
  return ''
}

/** 跑一次 `<cmd> --version`，成功返回首行，失败返回空串。 */
function probe(cmd) {
  try {
    const result = spawnSync(cmd, ['--version'], { encoding: 'utf8', timeout: 8000 })
    if (result.error || result.status !== 0) return ''
    return (result.stdout || result.stderr || '').trim().split('\n')[0] || 'ok'
  } catch {
    return ''
  }
}

function positiveNumber(value, field, fallback) {
  if (value === undefined || value === null || value === '') return fallback
  const number = Number(value)
  if (!Number.isFinite(number) || number <= 0) {
    throw new Error(`[dsh-xiangdao] 配置 ${field} 必须是正数，收到 ${JSON.stringify(value)}`)
  }
  return Math.round(number)
}

/**
 * 解析优先级：插件 config > 环境变量 > 随包 vendor 目录 > 宿主自带运行时。
 * 找不到的项留空，由 xiangdao_doctor 给出可执行的修复提示。
 */
export function resolveSettings(config = {}, env = process.env) {
  const kernelRoot = firstDir([
    config.kernelPath,
    env.XIANGDAO_KERNEL_ROOT,
    join(PACKAGE_ROOT, 'vendor', 'kernel'),
  ])
  const skillsRoot = firstDir([
    config.skillsRoot,
    env.XIANGDAO_SKILLS_ROOT,
    join(PACKAGE_ROOT, 'vendor', 'skills'),
  ])

  let pythonPath = text(config.pythonPath) || text(env.XIANGDAO_PYTHON)
  let pythonSource = pythonPath ? 'config' : ''
  if (!pythonPath) {
    for (const cmd of ['python3', 'python']) {
      if (probe(cmd)) {
        pythonPath = cmd
        pythonSource = 'PATH'
        break
      }
    }
  }
  if (!pythonPath && text(env.HOME)) {
    const bundled = join(
      text(env.HOME),
      '.dsh',
      'dsh-runtimes',
      'dsh-primary-runtime',
      'dependencies',
      'python',
      'bin',
      'python3',
    )
    if (existsSync(bundled)) {
      pythonPath = bundled
      pythonSource = 'dsh-runtime'
    }
  }

  let nodePath = text(config.nodePath) || text(env.BOX_AGENT_NODE)
  let nodeSource = nodePath ? 'config' : ''
  let nodeViaElectron = false
  if (!nodePath) {
    if (probe('node')) {
      nodePath = 'node'
      nodeSource = 'PATH'
    } else if (/(^|[\\/])node$/.test(process.execPath)) {
      nodePath = process.execPath
      nodeSource = 'execPath'
    } else if (/electron|harness/i.test(process.execPath)) {
      // DSH 桌面端把 Electron 当 Node 用，需要 ELECTRON_RUN_AS_NODE=1。
      nodePath = process.execPath
      nodeSource = 'electron'
      nodeViaElectron = true
    }
  }

  return {
    kernelRoot,
    skillsRoot,
    pythonPath,
    pythonSource,
    nodePath,
    nodeSource,
    nodeViaElectron,
    callTimeoutMs: positiveNumber(config.callTimeoutMs, 'callTimeoutMs', DEFAULTS.callTimeoutMs),
    startupTimeoutMs: positiveNumber(config.startupTimeoutMs, 'startupTimeoutMs', DEFAULTS.startupTimeoutMs),
    autoSession: config.autoSession === undefined ? DEFAULTS.autoSession : Boolean(config.autoSession),
  }
}

/** 子进程环境：把内核目录、技能包目录与 Node 解释器交给 Python 内核。 */
export function buildChildEnv(settings, env = process.env) {
  const childEnv = {
    ...env,
    PYTHONPATH: [settings.kernelRoot, env.PYTHONPATH].filter(Boolean).join(delimiter),
    XIANGDAO_SKILLS_ROOT: settings.skillsRoot,
    PYTHONDONTWRITEBYTECODE: '1',
    PYTHONUNBUFFERED: '1',
  }
  if (settings.nodePath) childEnv.BOX_AGENT_NODE = settings.nodePath
  if (settings.nodeViaElectron) childEnv.ELECTRON_RUN_AS_NODE = '1'
  return childEnv
}
