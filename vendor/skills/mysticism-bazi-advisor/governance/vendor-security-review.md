# 第三方依赖安全复核

作者：小浣熊肖恩

## 依赖

- 名称：lunar-python
- 版本：1.4.8
- 许可证：MIT
- 来源：PyPI / GitHub 6tail/lunar-python
- 用途：公历农历转换、四柱、节气和大运基础事实

## 静态扫描说明

安全扫描中的高熵告警来自两类内容：

1. `dist-info/RECORD`：Python 包文件哈希，不是凭据；正式 ZIP 排除 RECORD、REQUESTED、INSTALLER。
2. `ShouXingUtil.py`：第三方库的压缩天文数据常量，不是网络令牌；运行所需，保留。

本轮扫描无 veto、无 penalty，未发现网络外传、运行时安装、危险命令或硬编码凭据。

## 边界

静态未命中不代表运行时绝对安全。版本升级必须重新核验源码、许可、哈希、黄金基准和回归测试。
