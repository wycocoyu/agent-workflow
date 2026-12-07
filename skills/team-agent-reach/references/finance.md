# 金融行情

雪球股票行情、搜索与热门内容（v1.6.1 可选渠道）。行情可能延迟，不构成投资建议。

## 检查与接入

```bash
agent-reach doctor --text
agent-reach add xueqiu
```

## 常用命令（v1.6.1）

```bash
# 个股行情
agent-reach xueqiu quote NVDA

# 搜索股票/内容
agent-reach xueqiu search "英伟达"

# 热门帖子与热门股票
agent-reach xueqiu hot_posts --limit 10
agent-reach xueqiu hot_stocks --limit 10
```

## 登录与同步

行情和社区路径需分别验收；雪球社区动作需要登录且会话几小时内过期：

```bash
agent-reach login xueqiu
agent-reach login xueqiu --sync
```

## 验收与失败处理

- 以返回股票名称、代码、价格或非空内容列表为成功；退出码 0 但字段为空不算成功。
- HTTP 400 通常是会话过期，不代表股票代码不存在；重新走 `login xueqiu` + `--sync`。
