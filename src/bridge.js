/** 与 Python 内核（xiangdao.mcp_server）的 stdio JSON-RPC 桥：按行分隔的 JSON-RPC 2.0。 */
import { spawn } from 'node:child_process'
import { buildChildEnv } from './settings.js'

export const PROTOCOL_VERSION = '2025-06-18'
export const CLIENT_INFO = Object.freeze({ name: 'dsh-xiangdao', version: '0.1.0' })

/** 内核必须提供的工具，缺一个就判启动失败。 */
export const EXPECTED_TOOLS = Object.freeze([
  'xiangdao_chat',
  'xiangdao_plan',
  'xiangdao_report',
  'xiangdao_date_select',
  'xiangdao_capabilities',
])

const STDERR_LINES = 40
const ABORT_KILL_GRACE_MS = 1500
const SIGKILL_AFTER_MS = 1000

function abortError(signal) {
  const reason = signal?.reason
  if (reason instanceof Error) return reason
  const error = new Error(typeof reason === 'string' ? reason : '调用已取消')
  error.name = 'AbortError'
  return error
}

export class XiangdaoBridge {
  #settings
  #child = null
  #ready = false
  #starting = null
  #stopped = false
  #nextId = 1
  #buffer = ''
  #stderr = []
  /** 已写入但尚未收到应答的请求：id -> child。用于判断内核是否卡死。 */
  #awaiting = new Map()
  /** 仍在等待的 Promise：id -> { resolve, reject }。 */
  #pending = new Map()

  serverInfo = null
  toolNames = []

  constructor(settings) {
    this.#settings = settings
  }

  get running() {
    return this.#child !== null && this.#ready
  }

  get stderrTail() {
    return this.#stderr.join('\n')
  }

  /** 启动前检查：缺项时给出可执行的修复提示，而不是让内核报一句无关的错。 */
  preflight() {
    const settings = this.#settings
    const missing = []
    if (!settings.pythonPath) missing.push('Python 解释器（config.pythonPath 或环境变量 XIANGDAO_PYTHON）')
    if (!settings.kernelRoot) missing.push('内核目录（config.kernelPath、XIANGDAO_KERNEL_ROOT 或随包 vendor/kernel）')
    if (!settings.skillsRoot) missing.push('技能包目录（config.skillsRoot、XIANGDAO_SKILLS_ROOT 或随包 vendor/skills）')
    if (missing.length > 0) {
      throw new Error(`[dsh-xiangdao] 运行环境不完整，缺少：${missing.join('；')}。先调用 xiangdao_doctor 查看明细。`)
    }
  }

  async ensureStarted() {
    if (this.#stopped) throw new Error('[dsh-xiangdao] 插件已卸载，内核进程不再可用')
    if (this.#child && this.#ready) return
    if (!this.#starting) {
      this.#starting = this.#start().finally(() => {
        this.#starting = null
      })
    }
    await this.#starting
  }

  async listTools() {
    await this.ensureStarted()
    return [...this.toolNames]
  }

  /** 调用内核工具，返回文本内容；内核判定为失败时抛错，桥本身保持可用。 */
  async callTool(name, args = {}, { signal, timeoutMs } = {}) {
    await this.ensureStarted()
    const result = await this.request('tools/call', { name, arguments: args }, { signal, timeoutMs })
    const text = (result?.content ?? [])
      .filter((block) => block?.type === 'text' && typeof block.text === 'string')
      .map((block) => block.text)
      .join('\n')
    if (result?.isError) throw new Error(text || `[dsh-xiangdao] ${name} 执行失败`)
    return text
  }

  request(method, params = {}, { signal, timeoutMs } = {}) {
    const child = this.#child
    if (!child) return Promise.reject(new Error('[dsh-xiangdao] 内核进程未启动'))
    if (signal?.aborted) return Promise.reject(abortError(signal))

    const id = this.#nextId++
    return new Promise((resolve, reject) => {
      const settle = (fn, value) => {
        if (!this.#pending.has(id)) return
        this.#pending.delete(id)
        clearTimeout(timer)
        signal?.removeEventListener('abort', onAbort)
        fn(value)
      }
      const onAbort = () => {
        settle(reject, abortError(signal))
        this.#killIfStuck(child)
      }
      const timer = timeoutMs
        ? setTimeout(() => {
            settle(reject, new Error(`[dsh-xiangdao] ${method} 超过 ${timeoutMs}ms 未返回`))
            this.#killIfStuck(child)
          }, timeoutMs)
        : null

      this.#pending.set(id, { resolve: (value) => settle(resolve, value), reject: (error) => settle(reject, error) })
      this.#awaiting.set(id, child)
      signal?.addEventListener('abort', onAbort, { once: true })

      try {
        child.stdin.write(`${JSON.stringify({ jsonrpc: '2.0', id, method, params })}\n`)
      } catch (error) {
        settle(reject, new Error(`[dsh-xiangdao] 写入内核失败：${error.message}`))
      }
    })
  }

  /** 插件卸载或热替换时调用：结束内核进程，内存里的会话随之消失。 */
  stop() {
    this.#stopped = true
    const child = this.#child
    this.#child = null
    this.#ready = false
    this.#failPending(child, '[dsh-xiangdao] 插件已卸载')
    if (child) this.#kill(child)
  }

  async #start() {
    this.preflight()
    const settings = this.#settings
    const child = spawn(settings.pythonPath, ['-m', 'xiangdao.mcp_server'], {
      cwd: settings.kernelRoot,
      env: buildChildEnv(settings),
      stdio: ['pipe', 'pipe', 'pipe'],
    })
    this.#child = child
    this.#ready = false
    this.#buffer = ''
    child.stdout.setEncoding('utf8')
    child.stderr.setEncoding('utf8')
    child.stdout.on('data', (chunk) => this.#onStdout(chunk))
    child.stderr.on('data', (chunk) => this.#onStderr(chunk))
    child.on('error', (error) => this.#onExit(child, `无法启动 ${settings.pythonPath}：${error.message}`))
    child.on('exit', (code, signal) => this.#onExit(child, `内核进程已退出（code=${code} signal=${signal}）`))

    try {
      const initialized = await this.request(
        'initialize',
        { protocolVersion: PROTOCOL_VERSION, capabilities: {}, clientInfo: CLIENT_INFO },
        { timeoutMs: settings.startupTimeoutMs },
      )
      this.serverInfo = initialized?.serverInfo ?? null
      const listed = await this.request('tools/list', {}, { timeoutMs: settings.startupTimeoutMs })
      this.toolNames = (listed?.tools ?? []).map((tool) => tool.name)
      const missing = EXPECTED_TOOLS.filter((name) => !this.toolNames.includes(name))
      if (missing.length > 0) throw new Error(`[dsh-xiangdao] 内核缺少工具：${missing.join('、')}`)
      this.#ready = true
    } catch (error) {
      if (this.#child === child) this.#child = null
      this.#ready = false
      this.#kill(child)
      throw error
    }
  }

  #onStdout(chunk) {
    this.#buffer += chunk
    let index = this.#buffer.indexOf('\n')
    while (index >= 0) {
      const line = this.#buffer.slice(0, index).trim()
      this.#buffer = this.#buffer.slice(index + 1)
      if (line) this.#onLine(line)
      index = this.#buffer.indexOf('\n')
    }
  }

  #onLine(line) {
    let message
    try {
      message = JSON.parse(line)
    } catch {
      this.#pushStderr(`[stdout 非 JSON] ${line.slice(0, 300)}`)
      return
    }
    const id = message?.id
    if (id === undefined || id === null) return
    this.#awaiting.delete(id)
    const entry = this.#pending.get(id)
    if (!entry) return
    if (message.error) {
      entry.reject(new Error(`[dsh-xiangdao] 内核返回错误：${message.error.message ?? JSON.stringify(message.error)}`))
    } else {
      entry.resolve(message.result)
    }
  }

  #onStderr(chunk) {
    for (const line of chunk.split('\n')) if (line.trim()) this.#pushStderr(line)
  }

  #pushStderr(line) {
    this.#stderr.push(line)
    if (this.#stderr.length > STDERR_LINES) this.#stderr.shift()
  }

  #onExit(child, reason) {
    if (this.#child === child) {
      this.#child = null
      this.#ready = false
    }
    const tail = this.stderrTail
    this.#failPending(child, `[dsh-xiangdao] ${reason}${tail ? `\n内核 stderr：\n${tail}` : ''}`)
  }

  #failPending(child, message) {
    for (const [id, entry] of [...this.#pending]) {
      if (child && this.#awaiting.get(id) !== child) continue
      this.#pending.delete(id)
      this.#awaiting.delete(id)
      entry.reject(new Error(message))
    }
    for (const [id, owner] of [...this.#awaiting]) if (!child || owner === child) this.#awaiting.delete(id)
  }

  /** 取消或超时后内核仍卡在同一个请求上：给一点宽限，然后结束进程，避免后续调用排队卡死。 */
  #killIfStuck(child) {
    const timer = setTimeout(() => {
      for (const owner of this.#awaiting.values()) {
        if (owner === child) {
          this.#kill(child)
          break
        }
      }
    }, ABORT_KILL_GRACE_MS)
    timer.unref?.()
  }

  #kill(child) {
    try {
      child.stdin.end()
    } catch {
      /* stdin 已关闭 */
    }
    try {
      child.kill('SIGTERM')
    } catch {
      /* 进程已结束 */
    }
    const timer = setTimeout(() => {
      if (child.exitCode === null && child.signalCode === null) {
        try {
          child.kill('SIGKILL')
        } catch {
          /* 进程已结束 */
        }
      }
    }, SIGKILL_AFTER_MS)
    timer.unref?.()
  }
}
