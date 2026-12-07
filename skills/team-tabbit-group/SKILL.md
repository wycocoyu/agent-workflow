---
name: team-tabbit-group
description: '[浏览器批量分组] 在 Tabbit 浏览器中批量后台打开多个网页（PR、Issue、邮件、文档、工作台等）或将已打开标签页集中归拢到同一个命名颜色标签组（Tab Group）。当用户要求「都在 Tabbit 帮我打开」、「用 Tabbit group 放一起」、「把这几个 PR / 链接归成一个标签组」时使用。单页点击交互与截图走原生 tabbit 技能。'
---

# Tabbit 批量打开与标签组集中归拢（`team-tabbit-group`）

## 为什么需要本技能（防踩坑背景）

1. **原生 `tabbit-cli` 不会自动创建可见 Tab Group**：在 Tabbit 1.21+ 中，仅靠 `tabbit-cli nodejs --task <NAME>` 打开页面再 `finish`，标签页的 `group` 字段仍为 `null`，多个页面会散落在标签栏末尾。
2. **不改官方受管目录**：全局 `tabbit` 技能软链至 `~/Library/Application Support/Tabbit/LocalAgent/skills/tabbit`（由 Tabbit 客户端升级覆写），因此团队将「批量打开 + 原子建组 + 独立回读校验」沉淀为独立的 `team-tabbit-group` 技能。
3. **零焦点抢占与自动去重**：通过 Tabbit 内置 `https://web.tabbit.ai/newtab` 特权扩展接口（`chrome.tabs` + `chrome.tabGroups`）在后台创建/复用标签页、归入指定标题和颜色的分组，再用 `--discard` 销毁临时页并执行独立 inventory 校验。

## 与原生 `tabbit` 技能的分工

| 场景 | 使用入口 |
| --- | --- |
| 一次打开 2 个及以上页面并集中放进一个 Tab Group | **本技能（`team-tabbit-group`）** |
| 将当前已打开的若干散落标签页合并进同一个 Tab Group | **本技能（`team-tabbit-group`）** |
| 单页表单填写、元素点击、DOM 提取、页面截图验收 | 原生 `tabbit` 技能（`~/.local/bin/tabbit-cli`） |

---

## 标准用法（一键确定性脚本）

脚本路径：`${AGENT_WORKFLOW_HOME:-$HOME/agent-workflow}/skills/team-tabbit-group/scripts/tabbit-open-group.py`

### 1. 批量打开一组 URL 并集中放进命名标签组（默认推荐）

当用户让你拉取一批 PR、Issue、邮件或后台链接并在 Tabbit 打开时，**默认直接放进一个语义清晰的 Tab Group**（如项目名 + 任务号）：

```bash
python3 ${AGENT_WORKFLOW_HOME:-$HOME/agent-workflow}/skills/team-tabbit-group/scripts/tabbit-open-group.py \
  --title "Egg Q21" \
  --color blue \
  "https://github.com/thefunniers/study-path-backend/pull/421#issuecomment-6788344732" \
  "https://github.com/thefunniers/admin-be/pull/141" \
  "https://github.com/thefunniers/admin-fe/pull/128" \
  "https://mail.google.com/mail/u/0/#search/thefunniers"
```

行为保证：
- **幂等去重**：同窗口若已存在相同 URL（或仅 `#hash` 锚点不同），自动复用原标签页并更新锚点，绝不重复开出一堆相同页面。
- **同名分组自动合流**：若同窗口已有同名 `--title` 标签组，自动将新老标签页并入同一组，不建重复同名组。
- **后台静默**：默认 `active: false` 不切走用户当前正在看的标签页，更不唤起浏览器抢占终端/IDE 焦点（如需在浏览器窗口内切到首张标签，加 `--activate-first`）。
- **内置独立回读校验**：脚本内部自动二次调用 `tabbit-cli diagnose` 校验 `groups` 列表与 `tabs`，退出码 `0` 即代表已物理确证。

### 2. 将浏览器里已打开的散落页面按 URL 关键字归拢成组

如果页面先前已经散落打开，只需传 `--match`（可重复多次）即可按 URL 子串归拢：

```bash
python3 ${AGENT_WORKFLOW_HOME:-$HOME/agent-workflow}/skills/team-tabbit-group/scripts/tabbit-open-group.py \
  --title "Egg Q21" \
  --color cyan \
  --match "github.com/thefunniers/" \
  --match "test.evernight.me/workbench"
```

`--match` 与位置参数 `urls` 可以同时混用（既收拢已有页，又补开缺失页）。

### 3. 可选参数速查

| 参数 | 说明 |
| --- | --- |
| `--title <名称>` | 必填，标签组标题（建议 `≤ 16` 字符，如 `Egg Q21`、`PR Review`） |
| `--color <颜色>` | 可选，支持 `blue`（默认）、`cyan`、`green`、`purple`、`orange`、`yellow`、`pink`、`red`、`grey` |
| `--collapsed` | 可选，归组后折叠标签组（默认展开方便用户一眼看到全部标签） |
| `--match <子串>` | 可选可重复，把当前窗口 URL 含该子串的已打开标签页一并收入分组 |
| `--activate-first` | 可选，将该组第一个标签设为该浏览器窗口内的当前激活标签 |

---

## 底层原理参考（供自定义扩展使用）

如需在自定义 `tabbit-cli nodejs` 脚本中直接操作分组，先导航临时页至 `https://web.tabbit.ai/newtab`，在 `page.evaluate` 内调用：

```js
const selfTab = await chrome.tabs.getCurrent();
const groupId = await chrome.tabs.group({ tabIds: [tabId1, tabId2] });
await chrome.tabGroups.update(groupId, { title: "Group Name", color: "blue", collapsed: false });
```

操作完成后，务必对只含该临时 `newtab` 的 task 执行 `tabbit-cli finish --task <TASK> --discard`，确保临时管理页被清理且绝不误关用户的业务标签页。
