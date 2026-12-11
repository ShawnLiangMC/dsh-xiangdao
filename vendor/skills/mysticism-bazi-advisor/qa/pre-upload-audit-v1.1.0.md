# v1.1.0 上传前审核

作者：小浣熊肖恩

## 结果

- 私有绝对路径：0
- 明文凭据：0
- 嵌套 ZIP：0
- 正式包缓存/pyc：0
- 第三方安装记录 RECORD/REQUESTED/INSTALLER：0
- 第三方许可证：已包含 lunar-python MIT LICENSE
- ZIP 顶层：1
- ZIP 文件数：159

## 第三方依赖复核

静态扫描对 `ShouXingUtil.py` 的压缩天文数据产生高熵告警；人工复核为库内数据常量，不是凭据。无 veto、无 penalty。详细说明见 `governance/vendor-security-review.md`。

## 结论

v1.1.0 ZIP 结构可上传。线上真实效果证据不属于包结构门禁，仍按 `qa/online-evidence-gap.md` 待采集。
