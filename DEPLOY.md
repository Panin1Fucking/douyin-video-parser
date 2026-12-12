# GitHub + Render 部署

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
