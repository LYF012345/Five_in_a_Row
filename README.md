# 弈境 · 五子棋

一款用 **Vue 3 + FastAPI** 开发的五子棋小游戏。默认由你执黑，和混合 AI 对弈。也可以切换到「玩家对决」，和朋友在同一台设备上轮流落子。

**无需 API Key 就能玩。** 安装依赖并构建前端后，双人对战和本地 AI 都能离线运行。配置 DeepSeek 后，模型会参与选点，遇到超时或无效回复时由本地算法接手。

[快速开始](#快速开始) · [配置 DeepSeek](#配置-deepseek) · [Linux 部署](#linux-部署) · [Windows 打包](#windows-打包) · [设计方案](./设计方案.md)

## 游戏玩法

| 功能 | 说明 |
| --- | --- |
| 棋盘 | 15 × 15，黑先白后。在空交叉点落子，横、竖或斜向连续五子及以上获胜，无禁手 |
| 人机对战 | 玩家执黑，AI 执白。白棋落下后显示选点来源 |
| 玩家对决 | 两人同屏轮流操作。当前版本没有远程联机房间 |
| 悔棋 | 双人模式撤回最近一手。人机模式可在 AI 思考时撤回黑棋，白棋已落下时一并撤回。不能连续悔棋，败方不能撤回对方的获胜手 |
| 对局结束 | 弹窗显示结果、落点和手数。选择「查看棋盘」回看连线，或「再来一局」沿用当前模式 |
| 继续游戏 | 同一浏览器刷新可恢复进行中的棋局。服务重启会清空对局 |

## 快速开始

准备 Git、Python 3.11 或更高版本，以及 Node.js 22.12+（含 npm）。以下命令从仓库根目录执行。

### 1. 获取源码

```bash
git clone https://github.com/LYF012345/Five_in_a_Row.git
cd Five_in_a_Row
```

### 2. 安装并启动

**Windows PowerShell**

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
npm.cmd --prefix frontend ci
npm.cmd --prefix frontend run build
.\start.cmd
```

首次安装完成后，双击根目录的 `start.cmd` 即可再次启动。运行期间保持终端打开。

**macOS / Linux**

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
npm --prefix frontend ci
npm --prefix frontend run build
python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

### 3. 打开游戏

访问 [http://127.0.0.1:8000](http://127.0.0.1:8000)，点击棋盘即可落子。FastAPI 同时提供游戏页面和接口，无需另启前端服务。按 `Ctrl+C` 停止服务。

## 配置 DeepSeek

此步骤可选。把根目录的 [`.env.example`](./.env.example) 复制为 `.env`，填入**对应网关签发的密钥**，然后重启后端。已有 `.env` 时直接编辑，避免覆盖原配置。

```dotenv
DEEPSEEK_API_KEY=
DEEPSEEK_BASE_URL=https://maas.whu.edu.cn/v1
DEEPSEEK_MODEL=deepseek-v4-flash
```

默认地址为武汉大学模型网关，需要相应的访问权限。更换服务时请同步修改地址、模型名和密钥。后端会在地址后追加 `/chat/completions`。模型调用可能消耗网关额度。

### AI 怎么下棋

1. **先看胜负。** Python 检查四个方向的五格连线。白棋能赢就直接落子，否则优先堵住黑棋下一手的获胜点。
2. **筛选空位。** 对攻防位置打分，从已有棋子周围两格内选出最多 12 个合法候选点。只有一个候选点时直接落子。
3. **模型选择。** 将黑白棋坐标和编号列表交给 DeepSeek，每回合最多请求一次。模型只需回复 `{"choice":2}` 这样的编号。
4. **本地接手。** 未配置密钥、网络异常、编号无效或模型等待超过 **4.5 秒**时，采用本地评分最高的候选点。悔棋后，通过对局版本号拒收迟到的回复。

可在 [backend/ai.py](./backend/ai.py) 调整 `TIME_LIMIT` 和候选点评分。4.5 秒是模型请求的时间预算，页面显示还需加上本地计算及通信耗时。

## Linux 部署

适合在个人服务器运行，通过 SSH 隧道访问。先在服务器按上面的 Linux 步骤安装依赖并构建前端。仅更新前端时重新构建即可。服务器运行阶段只需 Python 环境、后端代码和 `frontend/dist/`。

如需开机启动，可在使用 systemd 的机器上创建 `/etc/systemd/system/gomoku.service`。以下假设项目位于 `/opt/Five_in_a_Row`，运行账户为已存在的普通用户 `gomoku`，请按实际路径和用户修改。

```ini
[Unit]
Description=Gomoku
After=network.target

[Service]
User=gomoku
WorkingDirectory=/opt/Five_in_a_Row
ExecStart=/opt/Five_in_a_Row/.venv/bin/python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000 --workers 1
Restart=on-failure

[Install]
WantedBy=multi-user.target
```

先停止占用 8000 端口的手动服务，再执行以下命令。

```bash
sudo systemctl daemon-reload
sudo systemctl enable --now gomoku
sudo systemctl status gomoku
```

在自己的电脑上建立隧道，将 `user@server` 替换为 SSH 登录账户和服务器地址。

```bash
ssh -N -L 18000:127.0.0.1:8000 user@server
```

保持隧道连接，访问 [http://127.0.0.1:18000](http://127.0.0.1:18000)。

**部署边界**：当前对局保存在单进程内存中，请使用一个 worker。项目没有用户鉴权、限流和费用控制，请勿直接将带密钥的接口开放到公网。GitHub Pages 只能托管静态文件，无法单独运行本项目的 Python 接口。

## Windows 打包

在 Windows 上完成开发环境安装，配置根目录 `.env`，再运行以下命令。

```powershell
.\.venv\Scripts\python.exe -m pip install pyinstaller
.\.venv\Scripts\python.exe package_game.py
```

脚本会重新构建前端，生成 `release/弈境五子棋.exe`。双击后自动选择本地端口并打开浏览器，按回车退出。运行成品无需另装 Python 或 Node.js。

> **注意**：现有打包脚本只接受默认武汉大学网关，并要求填写密钥。密钥会嵌入 EXE，持有该文件的人可能提取并使用它。请勿将 EXE、`.env` 或含密钥的压缩包上传到公开仓库或 Releases。只想离线游玩时，按快速开始运行源码即可。

## 开发与测试

开发前端时保持后端运行，在第二个终端执行 `npm --prefix frontend run dev`（Windows 可用 `npm.cmd`）。打开 Vite 输出的地址，`/games` 请求会代理到本机 8000 端口。

在已激活的虚拟环境中运行以下命令。测试使用模拟网关，不消耗真实 API 额度。

```bash
python -m unittest backend.test_game -v
```

| 文件 | 作用 |
| --- | --- |
| [frontend/App.vue](./frontend/App.vue) | 棋盘交互、悔棋、落子记录和结算弹窗 |
| [frontend/style.css](./frontend/style.css) | 棋盘、棋子和响应式布局 |
| [backend/main.py](./backend/main.py) | 对局接口、胜负判定和版本校验 |
| [backend/ai.py](./backend/ai.py) | 候选点评分、模型请求和异常处理 |
| [backend/test_game.py](./backend/test_game.py) | 规则、并发、悔棋和模型异常测试 |
| [desktop.py](./desktop.py) · [package_game.py](./package_game.py) | Windows 启动器与打包脚本 |

## 常见问题

- **打开首页返回 404**：检查 `frontend/dist/index.html` 是否存在。先构建前端，再重启后端挂载静态文件。
- **白棋一直显示本地落子**：直接取胜和防守会跳过模型。其他情况可查看后端日志的 `reason`，例如 `no_key` 表示未配置密钥，`timeout` 表示网关超时，`http_429` 表示受到限流。
- **修改了页面却没生效**：8000 端口提供构建后的页面。重新执行 `npm --prefix frontend run build` 并刷新，或使用 Vite 开发服务器。
