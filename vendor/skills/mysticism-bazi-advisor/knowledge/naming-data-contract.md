# 起名数据源契约

作者：小浣熊肖恩

## 方言谐音

可选 JSON：

```json
{"dataset":"dialect-homophone","version":"...","regions":{"粤语":{"安宁":["已核验提示"]}}}
```

没有地区条目时输出 `unverified`，不得宣称已覆盖该方言。

## 重名率

可选 JSON：

```json
{"dataset":"name-frequency","version":"...","scope":"...","total":1000000,"names":{"张安宁":123}}
```

仅当来源、时间、地域、样本总量齐全时计算频率；否则输出 `unverified`。本技能不附带全国实名数据库。

## 字符兼容

使用 Python `gb18030` 编码测试作为基础系统兼容指标；编码可用不代表所有证件、字体和业务系统均支持，仍需实机核对。
