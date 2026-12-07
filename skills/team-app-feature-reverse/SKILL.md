---
name: team-app-feature-reverse
description: "[App 逆向与开源功能拆解复刻] 分析某个 App 的功能实现、拆解竞品交互/协议/数据流，或 copy/移植某个开源项目的核心功能时使用。融合三段式路由：①有源码/开源项目直接浅克隆（git clone --depth 1）到临时目录扒调用链与最小实现；②无源码闭源 App（Electron/macOS Mach-O/Web Bundle/APK/Go/Rust/.NET/SQLite）先走极速原生 CLI 1-Call 拆包取证；③重度二进制反编译（Ghidra/Hopper/IDA 伪代码、动态 Hook、版本二进制 Diff）无缝联动本机官方 REA（reverse-engineer-anything）。触发词：分析这个 app 怎么做的、逆向一下、扒一下这个功能、copy 这个开源项目的功能、看看它是怎么实现的、复刻这个功能。"
---

# App 逆向与开源功能拆解复刻（team-app-feature-reverse）

当老板要求「分析某个 App 的功能是怎么做的」「把某个开源项目/竞品里的 X 功能 copy 过来」「看看这个软件底层怎么实现的」时，按**「先查有无源码/现成逆向 → 开源浅克隆扒实现 → 闭源极速 CLI 拆包 → 重度二进制调官方 REA」**四步走，用最小 Token 与最快路径拿到 `file:line` 或二进制偏移级别的实锤证据，再输出可落地的最小复刻实现。

---

## 一、总控分流决策树（Target Triage）

拿到目标（App 名称、本地 `.app` / 安装包路径、网站 URL 或 GitHub 仓库）后，第一步先定路线：

```text
收到「分析/复刻 X 的某个功能」
  ↓
1. 判源码可得性
   ├─ 已有 GitHub 链接 / 本机源码仓 ───────────────► 走【路线 A：开源浅克隆扒功能】
   ├─ 只给软件名，不确定是否开源 ─────────────────► 先跑 `gh search repos "<名称>"` 查是否开源或已有开源逆向协议库
   └─ 明确是闭源本地包（.app / .asar / .apk / 二进制 / 网页）
        ↓
2. 闭源分层逆向（先快后重）
   ├─ 第一跳（90% 场景 10 秒内搞定）──────────────► 走【路线 B：极速原生 CLI 拆包（LeanREA 路由）】
   │   （Electron app.asar、前端 Bundle/SourceMap、Mach-O 符号与字符串、Go/Rust 依赖、SQLite、APK jadx）
   └─ 第二跳（深层原生伪代码 / 复杂控制流 / 动态 Hook）► 走【路线 C：联动官方 REA（reverse-engineer-anything）】
       （本机路径：`~/projects/rea`，配套官方 skill：`reverse-engineer-anything`）
```

---

## 二、路线 A：开源项目 / 社区已有逆向仓 — 浅克隆扒功能（Clone & Harvest）

凡是目标本身开源，或在 GitHub 上能搜到同协议/同功能的开源复刻实现，**严禁隔空盲猜或只看 README**，直接拉源码进临时目录拆解：

### 1. 检索与极速浅克隆
```bash
# 1) 若只有软件/功能名，先搜 GitHub 高星源码或已有逆向实现
gh search repos "<关键词>" --sort stars --limit 8 --json fullName,stargazersCount,description,url

# 2) 浅克隆到 $TMPDIR（零污染当前工作区，已存在则直接复用）
D="$TMPDIR/re-src/<repo-name>"
[ -d "$D" ] || git clone --depth 1 https://github.com/<owner>/<repo>.git "$D"
```

### 2. 三步剥离核心实现（防把无关架构硬搬过来）
1. **定入口（Entry）**：用 `rg -n` 从 UI 文案、CLI 命令名、路由路径、IPC channel 或导出符号反查触发入口。
2. **追数据流（Data Flow）**：顺着入口往下追 2~3 层，画出「输入参数 → 核心状态变换/算法/协议报文 → 存储/外部调用」的最小调用链（必须附 `file:line`）。
3. **砍包袱（Minimal Porting）**：
   - 区分**「核心机制（必抄）」**与**「原项目宿主胶水（必砍）」**。
   - 复刻到当前项目时，优先复用本仓已有基础设施与标准库，只移植最核心的状态机、算法、Prompt、Schema 或协议交互逻辑。

---

## 三、路线 B：闭源 App / 打包产物 — 极速原生 CLI 拆包（LeanREA Fast-Path）

针对没有源码的本地 `.app`、二进制、安装包或网页，优先用本机原生 CLI 工具在 **2~4 次命令内**完成拆包与切片，避免一上来就加载上百 MB 的 JSON：

### 核心纪律
- **副本作业**：在 `$TMPDIR/re/<target-name>` 下解包或转储，APFS 下大文件复制用 `cp -c`，已有解包目录直接复用。
- **先看文件头再动手**：先跑 `file -b <target>` 与目录清单，再选下方最快命令。
- **穿透隐藏目录**：Webpack/Vite 打包产物常藏在 `.webpack/`、`.vite/`，检索解包目录一律用 `rg -uu`（并加 `--glob '!node_modules'` 过滤第三方依赖噪音）。
- **切片替代全读**：严禁直接 `cat` 混淆后的巨型 JS 或反汇编文件；一律用 `rg -o '.{0,200}关键词.{0,200}' <file> | head -n 30` 切片，或将反汇编一次性导出到文件后再 `rg`/`awk`。
- **证据分级**：结论中明确标注每项事实是 **已见实证（Seen，附 `file:offset` / 符号 / 字符串）**、**静态推断（Inferred）** 还是 **未确认（Unknown）**。

### 1. 一键起手式（One-Call Recon）

**macOS 桌面 App / 原生 Mach-O 二进制**：
```bash
# 先看 App 包结构（判断是 Electron、Flutter、Tauri、Qt 还是纯原生 Swift/ObjC）
APP="/Applications/Foo.app"
ls -la "$APP/Contents/MacOS" "$APP/Contents/Resources" "$APP/Contents/Frameworks" 2>/dev/null
plutil -p "$APP/Contents/Info.plist" | head -n 60

# 对核心 Mach-O 二进制跑一次性画像（架构、动态库、导出/导入符号、关键字符串、反汇编落盘）
T="$APP/Contents/MacOS/Foo"; D="$TMPDIR/re/$(basename "$T")"; mkdir -p "$D"
file "$T"; lipo -info "$T"; otool -L "$T"
echo '--- EXPORTS'; nm -gU "$T" | head -120
echo '--- IMPORTS'; nm -u "$T" | rg -v '^__Z|napi_' | tr '\n' ' '; echo
echo '--- STRINGS'; strings -a -n 6 "$T" | rg -v '^[_$.]' | head -300
otool -tV "$T" > "$D/dis.txt"
echo '--- FUNCS'; rg '^[_a-zA-Z].*:$' "$D/dis.txt" | rg -v '^_?_?Z?N?St3' | head -120
```
- 定位某个字符串被哪个函数调用：在 `$D/dis.txt` 中 `rg -n 'literal pool for: "关键词'`，再往上看最近的函数标号。
- 读取单个函数的调用链：
  `awk '/^FUNC_LABEL:$/{p=1;next} p&&/^[_a-zA-Z].*:$/{exit} p' "$D/dis.txt" | rg 'bl|b\.|cmp|literal|mov'`

**Electron 应用（`Contents/Resources/app.asar`）**：
```bash
A="/Applications/Foo.app/Contents/Resources/app.asar"
X="$TMPDIR/re/foo-asar"; rm -rf "$X"
npx -y @electron/asar extract "$A" "$X" && jq '{name,version,main,dependencies}' "$X/package.json"
find "$X" -path '*/node_modules' -prune -o -type f \( -name '*.js' -o -name '*.cjs' -o -name '*.mjs' -o -name '*.node' \) -print | head -80
ls "${A}.unpacked/node_modules" 2>/dev/null || true
# 扫描 IPC 通道与 preload 暴露接口
rg -uu -n -o --glob '!node_modules' '.{0,100}(ipcMain\.(handle|on)|ipcRenderer\.(invoke|send)|contextBridge\.exposeInMainWorld).{0,140}' "$X" | head -80
```
- 追特定功能关键词：
  `rg -uu -o --glob '!node_modules' '.{0,220}NEEDLE.{0,220}' "$X" | head -30`

### 2. 全栈产物极速路由表

| 目标产物类型 | 最快拆解命令与取证路径 |
|---|---|
| **Electron (`app.asar`)** | `npx -y @electron/asar extract app.asar X`；原生插件看 `app.asar.unpacked/` 中的 `.node`；查自定义 IPC 通道名：`rg -uu -o '"[a-zA-Z0-9_-]+:[a-zA-Z0-9_:-]+"' X \| sort -u` |
| **前端 Web Bundle / 混淆 JS** | 先找 `sourceMappingURL`，若有 `.map` 直接 `jq -r '.sources[]'` / 提取 `sourcesContent`；无 map 先 `npx -y prettier --parser babel F.js > F.pretty.js` 再按行号 `rg -n` 读取 |
| **Mach-O (macOS / iOS)** | `otool -L`（依赖库）、`nm -u`（导入能力表）、`codesign -d --entitlements :- T`（权限）、`otool -ov`（ObjC 类与方法表）、`xcrun swift-demangle --compact` |
| **Go 二进制** | `go version -m T` 一条命令直接出 Go 版本、Module 路径、全部依赖版本与编译参数；即使 strip 过也可跑 `go tool nm T \| rg main\.` |
| **Rust 二进制** | `strings -a T \| rg -o '[a-z0-9_-]+-[0-9]+\.[0-9]+\.[0-9]+/src/[^ :]+' \| sort -u` 直接从 panic 路径提取所用 crate 版本与源码文件名 |
| **Android APK** | `jadx -d "$TMPDIR/re/apk" --show-bad-code app.apk` 后用 `rg` 搜包名与逻辑；仅看清单与资源用 `apktool d --no-src -o X app.apk`；含 `libflutter.so` 为 Flutter，含 `libhermes.so` 用 `hermes-dec` |
| **.NET / C# 程序集 (`.dll`/`.exe`)** | `ilspycmd -p -o "$TMPDIR/re/dotnet" Target.dll` 反编译为 C# 工程后直接 `rg` |
| **本地数据库 (`SQLite`)** | 连同 `-wal` 一起拷贝到 `$TMPDIR` 后只读打开：`sqlite3 "file:$TMPDIR/copy.db?mode=ro" '.schema'` |
| **抓包与网络 (`HAR` / `pcap`)** | HAR：`jq -r '.log.entries[].request \| .method+" "+.url' file.har`；pcap：`tshark -r file.pcap -Y http.request -T fields -e http.host -e http.request.uri` |
| **运行态观测 (macOS)** | 文件读写追踪：`fs_usage -w -f filesys <进程名>`；系统日志：`log stream --predicate 'process == "Foo"'`；LLDB 挂载：`lldb -p <PID>` |

---

## 四、路线 C：联动官方 REA（`reverse-engineer-anything` 深度逆向）

当路线 B 的符号/字符串/快速拆包不足以还原逻辑，遇到以下硬骨头时，切换到本机已安装的官方 **REA (`reverse-engineer-anything`)** 工作流（源码仓位于 `~/projects/rea`，技能位于 `~/.gemini/config/skills/reverse-engineer-anything/SKILL.md`）：

1. **何时升级到官方 REA**：
   - 需要调用 **Ghidra / Hopper / IDA / Cutter** 对无符号原生 C/C++/Rust/Swift 函数生成伪代码（Decompilation）并追踪跨函数 Xrefs、控制流图（CFG）或结构体偏移。
   - 需要使用 REA 结构化的 `analyze-javascript-application` 生成跨进程 Electron / Web 完整证据图谱或做 v1/v2 双版本结构化 Diff。
   - 需要 REA 的固件镜像解包（Binwalk/Unblob 联动）或被动浏览器 CDP 观察窗口。
2. **本机 REA 调用注意事项**：
   - 官方 REA `v6.10.1+` 要求 Node.js `^22.23.4 || ^24.22.1 || >=26.12.1`。
   - 调用前先阅读 `~/.gemini/config/skills/reverse-engineer-anything/SKILL.md` 的目标路由章节，按需通过 CLI（`node $HOME/projects/rea/scripts/rea.mjs <command> --json` 或 `npx -y rea-agents`）执行，避免无脑常驻加载 200+ 个 MCP 工具占满上下文。

---

## 五、交付标准（功能拆解与复刻输出契约）

每次完成 App 逆向或开源功能拆解后，输出必须包含以下三块：

1. **核心机制与证据链（Evidence）**：
   - 开源项目给 `repo + file:line + 1~2 行关键源码`；
   - 闭源 App 给 `产物路径 + 符号/字符串/IPC 通道/反汇编偏移`，明确区分 `Seen`（实证）与 `Inferred`（推断）。
2. **数据流与状态流转竖图**：
   - 用代码块竖排流程图（`↓` 独立成行）画出该功能从触发入口到落盘/网络请求的完整链路。
3. **本仓最小复刻方案（Minimal Rebuild Plan）**：
   - 列出要在我们项目中复刻该功能只需保留的最小模块、数据结构与接口（砍掉原软件多余的包装层），获老板确认后即可直接编码落地。
