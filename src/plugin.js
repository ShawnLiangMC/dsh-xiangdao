/** 插件本体：具名导出 name / inject / Config / apply，注册六个工具并管理内核进程生命周期。 */
import { XiangdaoBridge } from './bridge.js'
import { resolveSettings } from './settings.js'
import { buildTools } from './tools.js'

export const name = 'dsh-xiangdao'
export const inject = ['tools']

/**
 * 配置 schema。宿主提供 schemastery 时导出标准 schema，由 Cordis 在加载时校验并填默认值；
 * 宿主不提供时不导出 Config，配置按原样透传，由 resolveSettings 自行校验。
 */
export let Config
try {
  const mod = await import('@deepseek-ai/schemastery')
  const Schema = mod.default ?? mod
  Config = Schema.object({
    kernelPath: Schema.string().default(''),
    skillsRoot: Schema.string().default(''),
    pythonPath: Schema.string().default(''),
    nodePath: Schema.string().default(''),
    callTimeoutMs: Schema.number().default(180000),
    startupTimeoutMs: Schema.number().default(30000),
    autoSession: Schema.boolean().default(true),
  })
} catch (error) {
  console.warn(`[dsh-xiangdao] 未加载 @deepseek-ai/schemastery，配置跳过 schema 校验：${error?.message ?? error}`)
}

export function apply(ctx, config = {}) {
  const settings = resolveSettings(config)
  const bridge = new XiangdaoBridge(settings)

  // 内核进程随插件卸载或热替换一起结束：ctx.effect 的返回值就是清理函数。
  ctx.effect(() => () => bridge.stop(), 'dsh-xiangdao.bridge')

  for (const tool of buildTools({ settings, bridge })) ctx.tools.register(tool)

  if (!settings.kernelRoot || !settings.skillsRoot || !settings.pythonPath) {
    console.warn(
      `[dsh-xiangdao] 运行环境不完整，工具已注册但首次调用会失败；先调用 xiangdao_doctor。` +
        `kernel=${settings.kernelRoot || '未找到'} skills=${settings.skillsRoot || '未找到'} python=${settings.pythonPath || '未找到'}`,
    )
  }

  // 排查安装问题时用：XIANGDAO_DEBUG=1 时在加载阶段做一次真实握手并打印结果。
  if (process.env.XIANGDAO_DEBUG === '1') {
    bridge.listTools().then(
      (tools) => console.log(`[dsh-xiangdao] 启动自检通过，内核工具：${tools.join('、')}`),
      (error) => console.warn(`[dsh-xiangdao] 启动自检失败：${error?.message ?? error}`),
    )
  }
}
