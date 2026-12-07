---
name: utm-windows-test
description: 在 macOS 宿主机通过 UTM CLI（utmctl）操控 Windows 虚拟机执行构建、安装、回归测试与文件交互，规避中文 GBK 乱码与 macOS TCC 权限弹窗挂死。当任务涉及 UTM、Windows 虚拟机测试、跨端 Windows 验证或远程操控 Air 跑 Windows 回归时使用。
---

# UTM Windows 虚拟机测试与防挂死规范

在 macOS 上（尤其通过无头 SSH 会话）操作 UTM 内的 Windows 虚拟机时，严格遵守以下三项实测底线。

## 一、标准命令入口（`utmctl`）

统一使用 UTM 内置 CLI，不依赖手动点 GUI：

```bash
UTMCTL="/Applications/UTM.app/Contents/MacOS/utmctl"

# 1. 列出虚拟机与状态
"$UTMCTL" list
"$UTMCTL" status "<VM名称或UUID>"

# 2. 在 Windows 内执行命令（优先通过 python3 接管 stdout/stderr 解码）
"$UTMCTL" exec "<VM名称或UUID>" -- cmd.exe /c "<命令>"
```

## 二、中文 Windows 输出必须按 GBK 解码

中文版 Windows `cmd.exe` / PowerShell 默认代码页常为 CP936（GBK），直接按 UTF-8 读取易乱码或抛 `UnicodeDecodeError`。捕获输出时显式指定编码或让 PowerShell 切 UTF-8：

```python
import subprocess

res = subprocess.run(
    ["/Applications/UTM.app/Contents/MacOS/utmctl", "exec", vm, "--", "cmd.exe", "/c", cmd],
    capture_output=True,
    timeout=60,
)
stdout = res.stdout.decode("gbk", errors="replace")
stderr = res.stderr.decode("gbk", errors="replace")
```

## 三、TCC 权限防挂死铁律（`<=3s` 超时）

访问 `~/Library/Containers/com.utmapp.UTM/Data/Documents` 或任何受 macOS TCC 保护的容器目录时，无头进程可能触发系统权限弹窗而无限阻塞：

- **必须加 `<=3s` 超时保护**（macOS 默认无 `/usr/bin/timeout`，优先直接用 Python `subprocess.run(..., timeout=3)`），超时立刻判定为 TCC 受阻并换用 `utmctl file push/pull` 或显式报错，绝不死等。
- 测试完成后务必恢复现场（卸载临时安装或还原基线版本）并核对退出码 `0` 与真实断言输出，严禁调用 `claude` CLI 跑测。
