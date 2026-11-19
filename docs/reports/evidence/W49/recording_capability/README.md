# W49 演示录屏能力

本地提交中的演练脚本保留原八场景的配置，正常检查的标准输出与开工提交逐字一致。需要录制时使用 `--video-dir`，录制宽高跟随 `--viewport`。`--tour` 在八个既有场景后追加十页，独立命名巡览截图。鼠标移动只在录制会话中启用，结束时还原 Playwright 的原点击行为。`--hold-seconds` 缺省为 0。

## 补丁与实际整合

按约定顺序在隔离副本运行七个参考脚本，目标路径重定向到副本内的相对路径。开工时工作树上的演练脚本与本轮提交单独核对和保留。实际退出码见 [检查收据](checks.json)。

| 参考补丁 | 运行结果 | 本轮整合 |
| --- | --- | --- |
| `patch_demo_video.py` | `offline_view context` 锚点出现 0 次 | 锚点已漂移，手工保留开工提交已有的录制目录和停留参数，复用统一浏览器设置。 |
| `patch_demo_tour.py` | 成功 | 沿用十个真实路由，显式开启时追加巡览。 |
| `patch_demo_tour2.py` | 成功 | 以八个默认场景为基线生成本次计划，重复调用不会叠加巡览。 |
| `patch_demo_tour3.py` | `parent set flags` 锚点出现 0 次 | 锚点已漂移，手工实现在父进程解析参数，并将视口与巡览选项逐项传给隔离 worker。 |
| `patch_demo_tour4.py` | 成功 | 核对修正后的转发语义，在巡览收据记录路由，复用已取得的真实审查和版本标识。 |
| `patch_demo_cursor2.py` | 成功 | 录屏 worker 作用域内分别平滑移动到 `Page.click` 和 `Locator.click` 的点击目标。 |
| `patch_demo_videosize.py` | 成功 | 主视图和离线视图共享视口和 `record_video_size` 配置，宽高一一对应。 |

## 验证结果

- 5 项专项测试均通过。覆盖默认八场景、1920×1080、十个巡览 slug、另一视口的原生分辨率和零停留。
- 标准 `--check` 命令在两个版本中均退出 0，输出字节相同。
- 系统 Chrome 的离线测试页对两种点击路径各记录 15 次鼠标移动、共 2 次原生点击，外部请求 0。
- 2026-11-19，最小录制实际写出 1 个 VP8 WebM。`ffprobe` 测得 1920×1080、2.76 秒、8,053 字节。实测使用机器上已有的 FFmpeg 二进制放入一次性本地浏览器缓存。短片仅验证录制管线，完整十八场景录像未重录。

## 重跑方式

在包含 W49 提交的检出中运行下列命令。已准备 Playwright FFmpeg 缓存的机器可直接录制，现有缓存也可通过进程级 `PLAYWRIGHT_BROWSERS_PATH` 指定。输出使用新的临时目录。

```powershell
& .\.venv\Scripts\python.exe -B -m pytest -q tests\test_w46_demo_rehearsal_video.py
$w46Clips = Join-Path ([IO.Path]::GetTempPath()) ("w46-native-" + [guid]::NewGuid().ToString("N"))
& .\.venv\Scripts\python.exe -B scripts\w46_demo_rehearsal.py --check --video-dir $w46Clips --viewport 1920x1080 --hold-seconds 1.5
```

最小命令只录离线检查页。完整演练使用 `--run`，可追加 `--tour`，并在 `--out-dir` 指定新的 W46 或 W46b 证据子目录。
