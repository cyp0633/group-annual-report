# 网站后端

整个网站要登录才能看。没登录的人只能看到登录页，数据接口也会拒绝他们。

每位群友有一个自己的专属链接，打开就能进网站，“我的报告”里是自己的那一份。群友输入 QQ 号，链接会发到他的 QQ 邮箱；它一直不变，可以反复打开，换设备也能用。

链接里的 `key` 由 QQ 号和服务器上的密钥（`server/data/secret`，第一次启动时自动生成）算出来。没有密钥就算不出别人的链接，请求里写别人的 QQ 号也没有用。

`app.py` 只用 Python 标准库，需要 Python 3.12 以上，不用装依赖。

## 数据放在哪

`analysis.publish_site` 把算好的数据分开放：

| 目录 | 内容 | 谁能看 |
|---|---|---|
| `server/data/site/` | 昵称、全群统计、奖项、关系网、可以在群里公开的话题、时间线上的聊天原文 | 有专属链接的群友 |
| `server/data/reports/<QQ号>.json` | 个人统计、作息、词云、被引用的原话、判词；插画是同名的图片 | 有专属链接的本人 |

`frontend/dist/` 里只有网页程序，没有数据，谁都能下载。头像存在 `users.json` 里，分享长图要用；有些页面仍会由浏览器直接向 QQ 的服务器要头像。

## 本地预览

```bash
python3 server/app.py --dev
```

```bash
cd frontend && bun run dev
```

这时不发邮件，输入任意成员的 QQ 号就直接进去。改过 `app.py` 要重新启动它。`--dev` 只能在本机用：经过 Caddy 转发的请求会被拒绝。

## 部署

下面假设网站放在 `/srv/annual-report`，域名是 `report.example.com`，换成自己的即可。

1. 在自己的电脑上生成数据，再构建网页：

   ```bash
   uv run -m analysis.publish_site
   ```

   ```bash
   cd frontend && bun run build
   ```

2. 第一次部署时，在服务器上建好用户和目录，再给自己的登录用户写权限：

   ```bash
   sudo useradd --system --shell /usr/sbin/nologin annual-report; sudo mkdir -p /srv/annual-report/frontend/dist /srv/annual-report/server/data/{site,reports} && sudo chown -R "$USER" /srv/annual-report
   ```

3. 上传。服务器上的密钥 `server/data/secret` 不会被覆盖；它一旦丢失，所有人的链接都会变：

   ```bash
   rsync -av --delete frontend/dist/ user@server:/srv/annual-report/frontend/dist/
   ```

   ```bash
   rsync -av --delete server/data/reports/ user@server:/srv/annual-report/server/data/reports/
   ```

   ```bash
   rsync -av --delete server/data/site/ user@server:/srv/annual-report/server/data/site/
   ```

   ```bash
   rsync -av server/app.py server/config.example.toml server/annual-report.service server/Caddyfile.example user@server:/srv/annual-report/server/
   ```

4. 在服务器上把 `config.example.toml` 复制成 `config.toml`，填网址和发信邮箱。发信用普通邮箱就行，要先在邮箱设置里打开 SMTP，拿到授权码。

5. 让服务能读写自己的数据，别的用户看不到，然后启动。这一步只在第一次部署时做：

   ```bash
   cd /srv/annual-report/server && sudo chown -R "$USER":annual-report data config.toml && sudo chmod -R u=rwX,g=rwX,o= data config.toml
   ```

   ```bash
   sudo cp /srv/annual-report/server/annual-report.service /etc/systemd/system/ && sudo systemctl daemon-reload && sudo systemctl enable --now annual-report
   ```

6. 把 `Caddyfile.example` 的内容加进 `/etc/caddy/Caddyfile`，改好域名，再执行 `sudo systemctl reload caddy`。Caddy 会自动申请 HTTPS 证书。不要删掉里面的 `log_skip`：链接里带着 `key`，访问日志会把它记下来。

7. 用自己的 QQ 号获取一次链接，确认邮件能收到。

更新数据时不用重启服务，大家的链接也不变。更新 `app.py` 之后要执行 `sudo systemctl restart annual-report`。

## 有人收不到邮件

先请对方看垃圾箱，再确认 QQ 邮箱已经开通。实在不行，在服务器上查出他的链接，私发给他：

```bash
sudo -u annual-report python3 /srv/annual-report/server/app.py link 10001
```

发信失败的原因在 `journalctl -u annual-report` 里。

## 有人的链接泄露了

在 `config.toml` 的 `[resets]` 里写上 `10001 = 1`，再执行 `sudo systemctl restart annual-report`。他的旧链接立刻失效，重新获取会得到新的，别人的不受影响。以后再泄露，就把数字加 1。

## 限制

- 拿到链接的人就能看整个网站和那份报告，所以能进对方 QQ 邮箱的人也能看到。
- 打开之后，`key` 会从地址栏移到浏览器的存储里，直接分享当前网页不会带上它。转发邮件里的原链接则会。
- 每个 QQ 号每分钟最多发 1 封，每小时 5 封，每天 10 封；每个 IP 每小时 20 封。
- 只给有报告的 QQ 号发信，所以这一年没说过话的群友进不来。

## 测试

```bash
python3 -m unittest discover server
```
