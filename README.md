# 食记

朋友间共用的餐厅与菜品评分网站。Django 5.2、SQLite、Tailwind CSS、HTMX，前端资源随项目提供，部署无需 Node.js 或外部 CDN。

## 使用

登录后，首页右下角的「＋」打开统一评价表单。填写餐厅，菜品留空时评价整家店。可输入新名称，或从建议中选已有名称。选择评过的对象会载入本人原记录，保存时更新。每次可选推荐、不推荐或留空。餐厅和菜品的推荐意向各自统计，重复点击可取消。

评分范围为 0 到 10，支持一位小数。每个人在一家店只占一份权重。餐厅直评优先，删除直评后恢复使用该人的菜品均分。综合分是这些个人分数的算术平均，最后一步四舍五入到一位小数。菜品只按该菜品的评分取平均。

首页支持切换餐厅和菜品、筛选推荐意向、输入关键词回车搜索。点击「综合评分」选择或搜索打分人，视角保存在当前会话中。个人中心可修改密码和管理自己的评价。管理员在 /admin/ 管理账号、餐厅、菜品和评价，也可从详情页进入资料修改。后台可批量清除文字评论或删除整条评分。删除公共资料会一并删除关联评价与配图。

## 启动

已有本地数据时保留 .env 和 data，直接在项目根目录运行下列命令。

```sh
docker compose up -d --build --wait
docker compose ps
```

访问 [食记](http://127.0.0.1:8000/)。只向朋友提供 .env 的 INVITE_CODE 值，请勿分享整个文件。邀请码仅在注册时验证。设为空可开放注册，修改后要重新创建容器。

全新部署且无 .env 时，先运行以下命令。脚本拒绝覆盖已有配置。Linux 使用有 Docker 权限的普通用户运行，在 .env 中配置 APP_UID 和 APP_GID 匹配数据目录所有者，默认均为 1000。

```sh
python3 init_env.py
mkdir -p data/backups
docker compose up -d --build --wait
docker compose exec web python manage.py createsuperuser
```

更换机器时，先在原机器备份，停机后复制项目、.env 和 data 到目的机器，确保容器运行用户有数据目录读写权限。SQLite 主库放在本地文件系统。可用 BACKUP_PATH 指定已挂载且可写的 NAS 备份目录，建议使用专用空目录。不要在两台服务器同时打开同一份 SQLite 数据库。

## 朋友访问

默认只监听 127.0.0.1:8000。通过同机 HTTPS 反向代理接入时，设置 .env 中的 ALLOWED_HOSTS 为逗号分隔的真实主机名（不含协议和端口），HTTPS=1，执行 `docker compose up -d --force-recreate --wait`。代理必须覆盖客户端传入的 X-Forwarded-Proto，保留请求 Host。以下 Nginx 配置置于已配好证书的 HTTPS server 内。

```nginx
location / {
    client_max_body_size 65m;
    proxy_set_header Host $http_host;
    proxy_set_header X-Forwarded-Proto $scheme;
    proxy_pass http://127.0.0.1:8000;
}
```

图片和数据目录不设公共静态映射。若由其他主机代理，可用 BIND_IP 指定仅代理能访问的内网接口，PORT 修改宿主端口。对外提供服务时在代理层为登录和注册设置限流。

## 导入

支持 UTF-8 CSV 或 XLSX 活动表，第一行为商户、平均分、若干组「菜品、评价」、备注。空行跳过，「不推荐」分隔行之后无菜名的分数按餐厅直评导入，0 分有效。均分只用于核对。没有历史日期时，显示时间为导入时间。默认命令预演并回滚，增加 --apply 才写入。再次导入时跳过已有评价并报告冲突。

```sh
docker compose cp ./ratings.csv web:/tmp/ratings.csv
docker compose exec web python manage.py import_ratings /tmp/ratings.csv --user 你的用户名
docker compose exec web python manage.py import_ratings /tmp/ratings.csv --user 你的用户名 --apply
docker compose exec web rm /tmp/ratings.csv
```

## 图片与备份

每条评价最多 3 张，单张最多 20 MB。支持静态 JPEG、PNG、WebP 和 HEIC。浏览器尽可能预压缩，服务端校正方向、移除元数据后生成最长边 1600 和 400 像素的 WebP。原图不归档。列表加载缩略图，点击后再加载大图。数据库与配图分别在 data/db.sqlite3 和 data/media。

容器启动时自动备份，此后每 24 小时一次，失败后每小时重试。默认备份目录为 data/backups，数据库按上海日期命名，同日更新，保留 30 天。图片按不可变文件名增量复制到备份目录的 media，删除评价会清理在线图片，历史备份图片保留。数据库备份含账号与会话，请限制目录访问。升级前可运行以下命令。

```sh
docker compose exec web python manage.py backup
docker compose up -d --build --wait
docker compose logs --tail 30 web
```

恢复时先停机，另存完整 data 及待恢复的快照，选择正确的备份目录和日期。示例将快照恢复到新目录，并保留恢复前的数据库。使用外部 BACKUP_PATH 时请相应更改 backup 路径。

```sh
docker compose down
backup=data/backups
day=2026-12-12
test -f "$backup/food-$day.sqlite3" && mkdir data/restore && cp "$backup/food-$day.sqlite3" data/restore/db.sqlite3
if [ -d "$backup/media" ]; then cp -R "$backup/media" data/restore/; fi
```

确认文件复制成功后，把 data/db.sqlite3 和现有的 data/media 移到单独的保留目录，再将 data/restore 内的文件移至 data，检查所有者和权限，执行 `docker compose up -d --wait`，登录检查评价和图片。首次启动会更新当天的备份。

## 开发与测试

使用 Python 3.13。开发时若 Docker 已占用 8000，请先停容器，避免同一主库被多个实例访问。没有 .env 时先执行 `python3 init_env.py`。

```sh
uv venv --python 3.13
uv pip install -r requirements.txt
source .venv/bin/activate
python manage.py migrate
python manage.py collectstatic --noinput
python manage.py test
python manage.py makemigrations --check --dry-run
DEBUG=1 python manage.py runserver
```

修改样式后用 Node.js 22 执行 `npm ci`、`npm run build` 并重建容器。Chrome 手机视口流程测试使用临时数据库，执行 `npx playwright test`。没有本机 Chrome 时执行 `npx playwright install chromium` 和 `PW_CHANNEL=chromium npx playwright test`。

首页按请求汇总当前可见评价，适合朋友小组使用。用户面板每页 15 人，首页每页 24 项。数据量大幅增长后，可将排名统计下推到数据库查询。

## 拍照和图标

「添加图片」打开系统图片选择器，拍照和相册的可用选项取决于手机和浏览器。没有配图时可选择六种食物图标或保留自动。综合视角显示当前对象最近更新的手选图标，个人视角只看该用户。未指定时按名称中的食物关键词匹配，再按记录编号选择默认图标。

## 发布镜像

GitHub Actions 使用仓库变量 DOCKERHUB_USERNAME 和 Actions 密钥 DOCKERHUB_TOKEN。推送 main 时先构建并运行测试，再为 linux/amd64 和 linux/arm64 发布 food-rating:latest 与 food-rating:sha-完整提交号。拉取请求仅运行测试。发布镜像不包含部署配置、数据库或用户上传的照片。生产部署建议锁定提交标签，升级前备份。

若 HTTPS 入口强制所有客户端使用 TLS，但最后一跳隧道覆盖了转发协议，可在 HTTPS=1 时配置 PUBLIC_HOST 为对外主机名、TLS_PROXY_IPS 为直接连接应用的受信代理 IP（逗号分隔，不带空格）。仅当来源和 Host 均匹配才按 HTTPS 处理，其他请求将重定向到对外域名。此模式需将容器健康检查的来源 127.0.0.1 加入列表，并使用对外主机名进行检查。普通反向代理无需配置这两个选项。
