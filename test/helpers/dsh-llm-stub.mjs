// 测试替身：真实 dsh-tools 依赖的 HarnessError 最小实现。
export class HarnessError extends Error {
  constructor(message, code, options) {
    super(message, options)
    this.name = 'HarnessError'
    this.code = code
  }
}
