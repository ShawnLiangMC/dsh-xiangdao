// 测试用模块解析钩子：把宿主包映射到本地替身，或映射到真实实现（设置环境变量时）。
//   DSH_TOOLS_LIB     指向真实的 dsh-tools lib/index.js（高保真校验）
//   SCHEMASTERY_PATH  指向真实的 schemastery 入口
import { register } from 'node:module'

register('./loader.mjs', import.meta.url)
