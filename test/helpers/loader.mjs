// 解析钩子本体：只拦截 DSH 宿主包，其余走 Node 默认解析。
import { pathToFileURL } from 'node:url'

const REAL_TOOLS = process.env.DSH_TOOLS_LIB
const REAL_SCHEMASTERY = process.env.SCHEMASTERY_PATH

const LOCAL = {
  '@deepseek-ai/dsh-tools': './dsh-tools-stub.mjs',
  '@deepseek-ai/schemastery': './schemastery-stub.mjs',
  '@deepseek-ai/dsh-llm': './dsh-llm-stub.mjs',
  '@deepseek-ai/dsh-util-values': './dsh-util-values-stub.mjs',
}

export async function resolve(specifier, context, nextResolve) {
  if (specifier === '@deepseek-ai/dsh-tools' && REAL_TOOLS) {
    return { url: pathToFileURL(REAL_TOOLS).href, shortCircuit: true }
  }
  if (specifier === '@deepseek-ai/schemastery' && REAL_SCHEMASTERY) {
    return { url: pathToFileURL(REAL_SCHEMASTERY).href, shortCircuit: true }
  }
  const local = LOCAL[specifier]
  if (local) return { url: new URL(local, import.meta.url).href, shortCircuit: true }
  return nextResolve(specifier, context)
}
