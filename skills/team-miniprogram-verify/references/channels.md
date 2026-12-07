# 本机入口与版本证据

这些是定位线索，不替代当前探测。不保存 MCP Token，也不把历史客户端名当作可借用的身份。

## 官方开发者工具

- 本机 CLI：`/Applications/wechatwebdevtools.app/Contents/MacOS/wechatide`
- 官方 Skill：`/Applications/wechatwebdevtools.app/Contents/Resources/app.asar.unpacked/wechatide-skill/SKILL.md`
- 先读官方 Skill，再用 `wechatide --help` 和 `wechatide -c <稳定客户端名> <工具> --help` 查参数。
- MCP stdio 入口为 `wechatide mcp`，连接参数使用用户从「设置 → 安全 → 复制 MCP 配置」提供的当前配置。不要从本地私有存储挖 Token，不把 Token 放进可见命令、日志或版本库。用配置支持的安全传递方式，不能保证时先说明限制。
- MCP 初始化的 `clientInfo.name` 与客户端授权有关，不临时随机更换，也不冒用其他产品的已授权身份。
- 2026-10-24 实测 2.02.2608080 / Skill 0.3.11：MCP 初始化、47 个工具枚举、状态读取成功。状态参数的 MCP 名是 `skill-version`，不是 `skillVersion`。只读连接成功不证明页面交互已验收。
- 项目列表当次返回空，但 GUI 存在项目窗口，因此不能拿空列表作为项目不存在的结论。

## wxa-runner

- 本机源码：`~/projects/wxa-runner`
- 上游：<https://github.com/open-wxa/wxa-runner>
- 文档：<https://open-wxa.github.io/wxa-runner/>
- 按需读当前版本的 `docs/cli.md`、`docs/testing.md`、`docs/setup.md`、`docs/features.md`。浏览器直接测试 API 见 `docs/test-api.md`。
- 0.8.0 的试跑入口：`wxa-runner dev <项目绝对路径> --no-watch --port <未占用端口>`。不自动打开可见浏览器，用独立 Playwright 上下文验证并关闭。
- 长驻服务需使用宿主后台执行方式且不设短超时，结束仅停止自己启动的服务。
- 2026-10-24 的模拟状态样本使用内置基础库 3.7.0，与业务项目配置的 3.15.0 不同。列表、空态、失败与重试跑通，但注入了局部页面状态和合成会话，不是全链路业务验收。
- 当次客服插件提示需要开发者登录态，未验证插件兼容性。不要从该结果推断所有页面、Skyline 或最新基础库均可用。

## Cua

加载宿主当前 `cua-driver` Skill，按它的工具发现、窗口绑定、后台交互和验证规则执行。本技能只定义选用时机，不复制底层驱动说明。
