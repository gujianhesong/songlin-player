# 松林听歌

Python + PySide6 的简易桌面客户端：**搜索 → 取流 → 播放**。仅供个人学习，请遵守酷我用户协议与著作权法。

## 打包为单文件 exe（免安装 Python）

双击 `build.bat`，完成后得到 `dist\松林听歌.exe`。  
可将 exe 复制到任意文件夹运行；同目录下会自动生成 `cache\`、`config.json`（Cookie）。

## 一键运行（开发 / 源码）

双击 `run.bat`。首次会自动创建虚拟环境并安装依赖。

或手动：

```powershell
cd D:\studio\Project\kuwo-player
py -3 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python main.py
```

## 使用说明

1. 启动后自动向酷我申请匿名会话（Cookie + Secret）。
2. **酷我听歌** Tab：未搜索时默认展示 **酷我热歌榜** 推荐；可搜索歌曲，**双击**播放，列表支持加载更多。
3. **FM直播** Tab：接入 [Radio Browser](https://www.radio-browser.info/) 中国区**热门电台**，**双击**即播；可加载更多。
4. **网易云音乐** Tab：与酷我听歌相同交互；默认 **云音乐热歌榜** 推荐，搜索走官方 `cloudsearch`，播放经 weapi 取链（VIP/无版权可能无法播放）。
5. **5sing原创** Tab：默认拉取 5sing **原创推荐** 列表（HTML）；搜索限定原创作品，播放经 `mobileapi` 取链。歌词若详情页无 LRC 则显示「暂无」。
6. **咪咕音乐** Tab：默认以关键词「流行」拉搜索列表作推荐；搜索走 `search_all.do`，播放走 `listenSong`（仅部分曲目可试听，热门/VIP 常无法播放）；歌词来自结果中的 `lyricUrl`。
7. **Audius** Tab：开放曲库（偏独立/电子）；热门 `trending` + 搜索 + MP3 流播放；歌词区显示曲目简介（非 LRC）。
8. **我的收藏** Tab：播放条 **☆ 收藏** 收藏当前曲目（按「来源 + mid」区分）；在「我的收藏」双击播放，支持筛选与取消收藏。数据保存在本机 `favorites.json`（与 `config.json` 同目录）。
9. **VIP / 付费曲**：需先在浏览器登录 [kuwo.cn](https://www.kuwo.cn)，在开发者工具中复制 Cookie，点击「粘贴 Cookie（会员账号）」保存到本机 `config.json`。仅在你**已开通会员**的前提下，用你自己的账号权益播放。

## 技术结构

| 文件 | 作用 |
|------|------|
| `kuwo_client.py` | 会话、Secret、搜索、`playUrl`、歌词 |
| `main.py` | Qt 界面 + `QMediaPlayer` 播放在线 MP3 |
| `config.json` | 可选，保存额外 Cookie（勿提交到 Git） |

## 常见问题

- **初始化失败**：检查网络；或粘贴浏览器 Cookie 后重试。
- **能搜到不能播**：多为 VIP / 版权限制；确认会员 Cookie 或换一首免费曲试。
- **没声音**：调高音量滑块；确认 Windows 默认音频设备正常。

接口非官方，可能随时变更。