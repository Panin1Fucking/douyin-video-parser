# GitHub + Render 部署

## 配置抖音 Cookie

### Edge F12 单行方式（推荐）

1. 在 Edge 打开抖音，按 F12，选择 **网络 / Network**，然后刷新抖音页面。
2. 选择域名为 `www.douyin.com` 的页面请求，或 Fetch/XHR 中的抖音请求，在 **标头 / Headers → 请求标头 / Request Headers** 中找到 `Cookie`。
3. 只复制该字段的值，即 `名称=值; 名称=值` 这一整行。不要复制响应中的 Set-Cookie，也不要复制全部请求标头或 Copy as cURL。
4. Render 服务的 **Environment → Environment Variables → Edit → Add Environment Variable**：Key 填 `DOUYIN_COOKIE`，Value 粘贴刚才的一整行，保存并重新部署。
5. 等待 Live 后重新测试。如果没有 Cookie 字段，请确认选择了已完成的抖音域名请求，且打开 F12 后已经刷新页面。

该变量只在服务端读取，会转换成仅限 `.douyin.com` 的临时 Cookie 文件，不作为全局请求头发送到视频 CDN。`DOUYIN_COOKIE` 优先于下方私密文件配置。不要把真实值写到 render.yaml 或 GitHub。

### 文件方式（可选）

1. 在电脑浏览器访问抖音并确认视频可以播放。使用你信任的 Cookie 导出工具，仅导出 douyin.com 域名，选择 **Netscape cookies.txt** 格式；JSON 或请求头中的一行 Cookie 字符串不适用。可先尝试访客会话。
2. 在 Render 的 video-save 服务页面，进入 **Environment → Secret Files → Add Secret File**。
3. Filename 填 `douyin-cookies.txt`（不带目录）；Contents 粘贴导出文件的全部文本，包括 `# Netscape HTTP Cookie File` 文件头及后续记录。
4. 保存并重新部署（Save, rebuild, and deploy 或 Save and deploy，按当前页面选项）。等待 Live 后重新解析。

代码默认读取 `/etc/secrets/douyin-cookies.txt`，无需额外环境变量。自定义路径可设置 `DOUYIN_COOKIE_FILE`。每次任务将私密文件复制至独立临时目录供 yt-dlp 使用，结束后删除副本。Cookie 不会返回前端。不要将 Cookie 上传 GitHub、发到聊天或提交到陌生解析网站。Cookie 可能过期，且从本地会话复制到服务器后不一定被平台接受。

1. 在 GitHub 新建仓库，将本项目文件上传到仓库根目录，包括 `render.yaml` 和 `server`。不要上传缓存、密码或虚拟环境。
2. 登录 https://dashboard.render.com/ ，选择 **New → Blueprint**，连接该 GitHub 仓库。
3. Render 读取 `render.yaml` 后，设置 `SITE_PASSWORD` 为你的长访问密码，创建服务。`SECRET_KEY` 自动生成。
4. 部署完成后打开 Render 提供的 `https://你的服务名.onrender.com`，输入密码即可使用。之后推送 GitHub 更新将自动部署。

无需购买域名。免费实例可能闲置休眠，首次打开需要等待；配额和可用性以 Render 当前控制台为准。服务器重启会清除任务与视频缓存。保持一个 worker，因为任务保存在内存中。

## 本地运行网站

```powershell
python -m pip install -r server/requirements.txt
$env:SITE_PASSWORD = '换成你自己的密码'
python server/web.py
```

打开 http://127.0.0.1:8787 。线上请务必设置访问密码。网站为个人使用原型，尚无登录失败限速或多用户管理，不适合作为公开多人服务。

## 验证与限制

真实抖音解析尚未实测。Render 的境外 IP 可能无法访问抖音，抖音也可能要求登录；部署成功不等于解析一定成功。可先更新 yt-dlp 排查，不承诺去水印。请仅下载本人作品或已获授权的内容。

手机浏览器无法保证直接写入系统相册，可使用浏览器保存菜单。两个并发任务，单视频 100MB，约一小时后清理。

README.md 是早期微信小程序说明；本次网站请以本文件为准，小程序不用于网站部署。
