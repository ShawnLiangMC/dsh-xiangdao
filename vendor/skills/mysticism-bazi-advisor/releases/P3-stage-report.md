# P3 阶段报告

作者：小浣熊肖恩

## 变更说明

增加脱敏版本化缓存键、来源和版本治理、上传前审核、白名单打包、ZIP 检查、评测指南、触发回归和 P3 测试。

## 影响范围

- 性能接口与缓存失效策略
- 发布治理、上传审核和可复现打包
- 触发质量、六维评测和最终交付

## 验证步骤

```bash
python3 -m unittest discover -s tests -p 'test_p3_release.py'
python3 scripts/audit_upload.py . --out reports/pre-upload-audit.json
python3 scripts/package_skill.py . --out ../mysticism-bazi-advisor-v1.0.0.zip
python3 scripts/check_zip.py ../mysticism-bazi-advisor-v1.0.0.zip
```

## 扩展接口

- 缓存键可追加数据版本或学校 profile。
- 审核器可增加未引用资源图和许可证检查。
- 打包器可增加平台特定 manifest。

## 回滚方案

停止使用 ZIP 和缓存接口，回到 P2 目录版；历史版本包保持不变，可整体替换回滚。
