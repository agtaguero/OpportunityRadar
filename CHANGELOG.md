# 商机雷达更新日志

版本号遵循语义化版本规则。[查看发布记录](https://github.com/agtaguero/OpportunityRadar/releases)

## [1.0.0](https://github.com/agtaguero/OpportunityRadar/releases/tag/v1.0.0)

首个正式版本面向单用户本机使用。

- 支持四类公开来源、手动录入及 CSV 和 JSON 导入。按链接或规范化标题去重，展示评分明细和竞争线索。
- 支持监控订阅、预算筛选、未读标记及 Markdown 日报。可按订阅筛选和导出结果。
- 支持收藏、跟进日期、收入与成本记录、按来源汇总收益。演示数据与正式记录分开呈现。
- 支持资料修正、回收站和完整 SQLite 快照。恢复时校验备份并写入新文件。

已有早期数据库时，请先按[备份与恢复说明](README.md#资料纠错回收站和备份)保存副本，再启动新版。快照包含备注、金额与订阅配置，请妥善保管。
