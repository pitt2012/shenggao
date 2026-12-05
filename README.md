# 声稿

把说出来的话收成一篇笔记，写进你自己的 Obsidian 库。

录音、转写和整理都在这台 Mac 上完成。只有你在设置里保存了 API Key 时，整理好的文字才会离开这台电脑。

Shenggao is a local voice-note app: record, see a live transcript (Mandarin, with occasional English), trim the empty parts yourself, turn the kept draft into one finished note, and save it as Markdown in an Obsidian vault you choose.

## 它做什么

1. **录音。** 打开应用，允许麦克风，开始说。文字会在你说话时一段一段出现。录音进行时，底部有一条固定的控制条，停止按钮留在屏幕上。按 Escape 也会停止。
2. **整理。** 停下之后，每一段都能改、删、并到上一段。空白、口头禅、过短的片段会标成「建议删去」，但不会自己消失。
3. **成文。** 用保留下来的口述稿生成一篇完整、连贯的笔记，而不是把逐字稿原样交出去。
4. **保存。** 写成一个新的 Markdown 文件，放进你指定的库目录。文件名带日期、时间和标题，不会覆盖以前的笔记。留下的录音写成旁边的音频文件，并在正文前嵌入。删掉的分段不会进这个音频文件。

没有云端密钥也可以完成录音、整理和保存。这时的「成文」是本机规则整理：去掉开头的口头禅、补上句号、分成段落，不会编造内容。想要更像文章的改写，再去设置里加一个可选的语言模型。

## 环境

在一台新的 Apple Silicon Mac 上需要：

- **Python 3.11 或 3.12**。请装 [python.org](https://www.python.org/downloads/macos/) 的 Python 3.12，并勾选 Add python to PATH。系统自带的 `python3` 往往是 3.9，`./start.sh` 会跳过它，改用 `python3.12` 或 `python3.11`。
- **Node.js 20 或更新版本。** `frontend/dist` 在 `.gitignore` 里，克隆下来的仓库没有构建好的界面。在 `frontend` 目录运行 `npm run build` 之后，应用才能打开页面。
- **Xcode 命令行工具**（`xcode-select --install`），用来编译 `macapp/` 里的原生应用。需要其中的 `swiftc` 和 `codesign`。
- **音频编码器。** macOS 自带 `afconvert`，保存时优先用它把留下的录音转成 `.m4a`。没有 `afconvert` 时改用 `ffmpeg`。两个都没有就写成 `.wav`。
- 一个 Obsidian 库，或者任何一个你希望放入 Markdown 的文件夹。
- 不需要 Docker。

第一次转写会从 Hugging Face 下载模型，大约 460MB，之后可以离线录音。

## 安装

在项目目录：

```bash
git clone https://github.com/pitt2012/shenggao.git
cd shenggao
chmod +x start.sh macapp/build_app.sh
```

先构建界面。克隆后必须做这一步，`frontend/dist` 不会随仓库一起提交：

```bash
cd frontend
npm ci
npm run build
cd ..
```

`./start.sh` 在发现没有 `frontend/dist/index.html`、并且本机有 npm 时，也会自己执行 `npm ci` 和 `npm run build`。

再准备 Python 虚拟环境。Apple Silicon 上安装 `mlx-whisper`（同时装上 CPU 备用引擎）。`mlx-whisper` 装不上时，`./start.sh` 会改用 `faster-whisper`。

```bash
./start.sh --no-browser
```

看到「声稿已启动」后，用 Ctrl+C 停掉。关掉浏览器窗口不会结束这个进程。日常使用请改开下面的原生应用，由它自己启动和关闭 Python。

只想用浏览器、暂时不编译应用时，可以留着 `./start.sh`，用 Safari、Chrome 或 Edge 打开：

```text
http://127.0.0.1:8741
```

不要用编辑器里的内置预览，也不要用局域网 IP，否则浏览器会拒绝麦克风。服务只监听 `127.0.0.1`。

换端口或开发界面（仅浏览器方式）：

```bash
SHENGGAO_PORT=8755 ./start.sh
./start.sh --dev
```

`--dev` 的界面在 `http://127.0.0.1:8742`，接口仍在 `8741`。原生应用固定使用 `8741`，不读你在 shell 里另设的端口。

## 原生应用

优先使用安装在 `/Applications/声稿.app` 的原生应用，标识是 `local.shenggao.app`。它自己运行 `.venv/bin/python -m shenggao`，在窗口里打开 `http://127.0.0.1:8741`。关掉窗口就会退出，并停掉它启动的服务，所以不会像 `./start.sh` 那样在关窗口后留下 Python 进程。

仓库里用来编译的文件是：

- `macapp/App.swift`
- `macapp/Info.plist`
- `macapp/icon.icns`
- `macapp/声稿.entitlements`

没有 `packaging/macos/build_app.py`。在 Apple Silicon 的 Mac 上，依赖和 `frontend/dist` 准备好之后：

```bash
./macapp/build_app.sh
```

脚本会：

1. 用 `swiftc` 把 `App.swift` 编成 arm64 可执行文件（macOS 12 或更新，链接 Cocoa 和 WebKit）。
2. 按 `Info.plist` 组装应用包：可执行文件名是「声稿」，图标是 `Contents/Resources/icon.icns`。
3. 用 `macapp/声稿.entitlements` 做 ad-hoc 签名。这份授权包含麦克风、音频输入，以及本地网络的 client / server。`Info.plist` 里还有麦克风用途说明，并允许访问本机的 HTTP。
4. 安装到 `/Applications/声稿.app`。这个位置不能写时，换一个目录再装：

   ```bash
   SHENGGAO_APP_DEST="$HOME/Applications/声稿.app" ./macapp/build_app.sh
   ```

5. 把当前项目的绝对路径写入 `~/Library/Application Support/shenggao/project-path.txt`，并保证 `start.sh` 可执行。应用靠这两点找到项目，然后启动 `.venv/bin/python -m shenggao`。虚拟环境不存在时，它会再试 `~/.local/bin/python3.12`。

应用查找项目的顺序是：

1. `~/Library/Application Support/shenggao/project-path.txt` 里的一行路径，且该目录下的 `start.sh` 必须是可执行文件。
2. 否则，若 `~/Documents/ChatGPT/项目/shenggao/start.sh` 可执行，就用那个目录。新机器上请依赖第 1 条；`./macapp/build_app.sh` 会写好它。

启动时，应用会先结束任何仍在监听 `127.0.0.1:8741` 的进程，再启动自己的服务，这样上次崩溃或 `./start.sh` 留下的进程不会占着端口，加载的也是当前项目里的代码。退出时（最后的窗口关闭即退出），它会停掉自己启动的 Python，并清掉 `127.0.0.1:8741` 上的监听，等到这些进程退出；大约两秒后仍未退出就强制结束。

启动失败时看 `~/Library/Logs/声稿/server.log`。若 macOS 因开发者无法验证而拦截，在「系统设置 → 隐私与安全性」里仍要打开，或按住 Control 点按应用图标选「打开」。

第一次打开后，到「系统设置 → 隐私与安全性 → 麦克风」允许「声稿」。系统弹出的说明来自 `Info.plist`。若系统另外询问本地网络，也允许。应用窗口里的页面不需要再单独用浏览器打开。

## 设置 Obsidian 库

点右上角「设置」。

- **库路径**填库的根目录，也就是里面有 `.obsidian` 文件夹的那一层。可以粘贴路径，在 Mac 上也可以点「选择…」打开系统的文件夹窗口。
- **子文件夹**默认是 `语音笔记`。不存在的话，保存时会在库里面创建。不能写成 `..` 跑到库的外面。
- 如果这个文件夹里没有 `.obsidian`，仍然可以保存，但 Obsidian 可能不会把它显示出来。

例子（换成你自己的路径）：

```text
/Users/你/Documents/MyVault
```

设置写在 `~/.shenggao/settings.json`（目录权限 `0700`，文件权限 `0600`）。这里有库路径，以及可选的语言模型密钥。这个文件在用户主目录，不在仓库里。不要把它拷进仓库，也不要提交。`.gitignore` 会忽略仓库里的 `.venv/`、`node_modules/`、`frontend/dist/`、`.shenggao/`、`settings.json`、`.env` 和录音文件。

保存出来的文件类似：

```markdown
---
title: "项目进度"
created: "2026-12-01T19:41:00+08:00"
tags:
  - 语音笔记
source: 声稿
---

# 项目进度

*2026年12月1日 19:41*

![[2026-12-01 1941 项目进度.m4a]]

正文……

---

## 口述稿

你保留下来的分段。
```

文件名形如 `2026-12-01 1941 项目进度.md`。同一分钟里标题相同时，会自动加上 ` 2`、` 3`，笔记和旁边的录音都不会覆盖旧文件。可以在设置里关掉「附带口述稿」或打开「附带分段时间」。

保存时会把这次**留下**的录音写成同名的 `.m4a`（本机没有 `afconvert` 和 `ffmpeg` 时用 `.wav`），放在笔记旁边，并在成稿正文前嵌入 `![[文件名]]`。删掉的分段不会进这条录音。一段都不留时，不会写出音频文件。

## 语音模型

| 电脑 | 默认引擎 | 默认模型 | 体积 |
| --- | --- | --- | --- |
| Apple Silicon | MLX | `mlx-community/whisper-large-v3-turbo-q4` | 约 460MB |
| 其他 Mac / 本机没有 MLX | faster-whisper | `small` | 约 500MB |

4-bit 的 turbo 是为 MacBook Air 选的：中文和夹杂的英文都能用，内存压力比完整的 fp16 模型小。内存 16GB 及以上、又想要更高识别率时，把模型改成：

```text
mlx-community/whisper-large-v3-turbo
```

CPU 引擎可以把模型改成 `medium` 或 `large-v3`。中文会好一些，实时转写会更慢。语言保持「中文（可夹杂英文）」即可。

模型缓存在 `~/.cache/huggingface/hub`。设置里的「预先下载并加载模型」会提前下载；你也可以直接开始录音，下载时日志里能看到进度，这段时间说的话会先存着，模型好了再补上文字。

如果 Hugging Face 很慢或打不开，先指定镜像再启动，然后开始一次录音，或在设置里点「预先下载并加载模型」。下载进度在这个终端里，模型会进 `~/.cache/huggingface/hub`：

```bash
export HF_ENDPOINT=https://hf-mirror.com
./start.sh
```

从访达打开的「声稿」不会继承终端里的变量。镜像下载完成之后，再打开原生应用，它会使用已经缓存的模型。

## 可选：用模型生成成文

没有填写 API Key 时，不会有任何文字被送出这台电脑。密钥非空时才会调用接口。

填写一个兼容 OpenAI 的接口之后，「生成成文」才会把**你已经整理过的口述稿**（不是音频）发给它。音频始终不上传。

本机 [Ollama](https://ollama.com/)：

```text
接口地址  http://127.0.0.1:11434/v1
模型名    qwen2.5:7b
API Key   ollama
```

Ollama 不校验密钥，但这里需要一个非空的值才会启用。云端接口则填服务商给你的 Key，例如：

```text
接口地址  https://api.deepseek.com/v1
模型名    deepseek-chat
```

密钥只进 `~/.shenggao/settings.json`。接口失败时，页面会说明原因，并退回本机整理，你仍然可以编辑后保存。

## macOS 麦克风权限

原生应用申请麦克风的是「声稿」自己。允许一次之后，窗口里的页面即可录音。

用 `./start.sh` 在浏览器里打开时，申请的是**那个浏览器**：

1. 地址必须是 `http://127.0.0.1:8741`（或你改过的端口）。用 `localhost` 通常也可以；用局域网 IP、`file://`，或编辑器内置网页，浏览器会直接拒绝。
2. 第一次点「录音」，浏览器会弹出询问。选允许。
3. 若已经拒绝过：点地址栏左侧的锁或设置图标，把麦克风改成允许。
4. 打开 **系统设置 → 隐私与安全性 → 麦克风**，勾选 Safari、Google Chrome 或 Microsoft Edge，看你用的是哪一个。原生应用则勾选「声稿」。
5. 改完系统权限后，用 **Command + Q 完全退出**浏览器或声稿再打开。只关窗口不够，旧进程还会记着「不允许」。
6. 外接麦克风在 **系统设置 → 声音 → 输入** 里选择，并看输入电平是否在动。

页面上如果提示没有权限，按上面的顺序做一遍即可。

## 隐私

- 录音在保存之前只留在这台电脑的内存里。保存笔记时，留下的部分会写成音频文件，和 Markdown 放在同一个库文件夹里。
- 音频不会上传。就算设置了成文接口，送出去的也只有整理后的文字。
- 转写模型在本机运行。
- 笔记和录音只写进你填的那个文件夹。
- 不填写成文接口时，没有任何文字被发到外面。
- 服务不监听局域网。`main.py` 会把监听地址限制在本机。

## 常见问题

**`python -m shenggao` 报 `No module named shenggao`。**  
可编辑安装会在虚拟环境的 `site-packages` 里放一个 `.pth` 文件，指向 `src/`。macOS 上如果这个文件带了隐藏标志 `UF_HIDDEN`，Python 3.11 及更新版本会跳过它，模块就找不到。在项目目录执行：

```bash
.venv/bin/python - <<'PY'
import pathlib, site, stat
hidden = stat.UF_HIDDEN
for folder in site.getsitepackages():
    for path in pathlib.Path(folder).glob("*.pth"):
        if path.stat().st_flags & hidden:
            print(path)
PY
chflags nohidden .venv/lib/python3.*/site-packages/*.pth
```

或者在 `site-packages` 里做一条指向源码包的符号链接：

```bash
ln -sfn "$PWD/src/shenggao" .venv/lib/python3.*/site-packages/shenggao
```

然后重新运行 `.venv/bin/python -m shenggao`。

**一直停在「正在下载语音模型」。**  
看 `~/Library/Logs/声稿/server.log`，或启动 `./start.sh` 的那个终端。网络不通时，试上面的 `HF_ENDPOINT`。

**转写是空的。**  
确认输入设备、说话音量，以及系统和应用（或浏览器）两层麦克风权限。过短的气口不会单独成段。

**8GB 内存的 MacBook Air 很卡。**  
保持默认的 q4 模型，转写时先关掉占内存的大应用。不要改成完整的 `whisper-large-v3-turbo`，除非机器有 16GB 或更多。

**Intel Mac 或 mlx 安装失败。**  
`./start.sh` 会改用 faster-whisper。可以在设置里把模型留空（`small`），或改成 `medium`。`macapp/build_app.sh` 只编译 arm64。

**Obsidian 里看不到新笔记。**  
路径要指到库的根目录，而不是某篇笔记，也不是 iCloud 里一个还没同步完的空文件夹。保存成功后，页面上有完整路径。

**端口被占用。**  
原生应用打开时会自己清掉 `127.0.0.1:8741`。浏览器方式用 `SHENGGAO_PORT=8755 ./start.sh`，并用新端口打开页面。

**打开应用后提示找不到程序文件夹或找不到 Python。**  
确认 `~/Library/Application Support/shenggao/project-path.txt` 里是本仓库的路径，且 `start.sh` 有执行权限。再运行一次 `./start.sh --no-browser`，让它建好 `.venv`，然后 Ctrl+C，重新打开「声稿」。

## 开发

```bash
cd frontend && npm ci && npm run build
./start.sh --dev
.venv/bin/python -m pytest
```

Python 依赖写在 `pyproject.toml`。`requirements.lock` 记录的是 CPU 引擎和开发工具的已测版本；Apple Silicon 额外的 `mlx-whisper` 固定为 `0.4.3`，写在 `pyproject.toml` 的 `apple` 附加依赖里。界面依赖的锁定版本是 `frontend/package-lock.json`。

## English quick start

On a new Apple Silicon Mac: install Python 3.12, Node.js 20+, and the Xcode command-line tools. `afconvert` is already part of macOS and is used to write `.m4a`; `ffmpeg` is the fallback.

```bash
git clone https://github.com/pitt2012/shenggao.git
cd shenggao
chmod +x start.sh macapp/build_app.sh
cd frontend && npm ci && npm run build && cd ..
./start.sh --no-browser
```

`frontend/dist` is gitignored, so the `npm run build` step is required after cloning. Stop `./start.sh` with Ctrl+C once the server is up. Closing a browser tab leaves that Python process running.

Then build the native app and open it:

```bash
./macapp/build_app.sh
open "/Applications/声稿.app"
```

The app bundle id is `local.shenggao.app`. On launch it stops anything still listening on `127.0.0.1:8741`, then runs `.venv/bin/python -m shenggao`. On quit it stops the server it started and any other listener on that port, waiting about two seconds for those processes to exit before forcing them to quit. The build script records this checkout in `~/Library/Application Support/shenggao/project-path.txt`, which is how the app finds the project. There is no `packaging/macos/build_app.py` in this repo.

Allow Microphone (and Local Network, if macOS asks) for 声稿. Set the Obsidian vault path in Settings. Settings, including an optional LLM key, live in `~/.shenggao/settings.json` and must never be committed. Saving a note writes the kept recording as `.m4a` (or `.wav` when no encoder is available) beside the Markdown and embeds `![[filename]]`. Discarded segments are omitted from that audio. While recording, a fixed bottom dock keeps stop on screen; Escape also stops.

If `python -m shenggao` fails with `No module named shenggao`, a macOS-hidden `.pth` file (`UF_HIDDEN`) was skipped by Python. Run `chflags nohidden` on the `.pth` files in the virtualenv `site-packages`, or symlink `src/shenggao` into that directory.
