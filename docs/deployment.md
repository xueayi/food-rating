[← 返回食记](../README.md)

# 部署与配置

食记使用一个 Django 应用容器。Gunicorn 提供 Web 服务，WhiteNoise 提供随项目打包的静态文件。部署时无需 Node.js、外部 CDN 或单独的数据库服务。

## 使用预构建镜像

[Docker Hub](https://hub.docker.com/r/xueayis/food-rating) 提供 `linux/amd64` 和 `linux/arm64` 镜像。已有源码的用户可以继续使用[仓库内的 Compose 配置](../README.md#快速开始)。以下是无需克隆项目的独立部署方式。

在新建的空目录中，用有 Docker 权限的普通用户执行以下命令。NAS 图形界面用户也可以手工创建相同的目录和配置，确保密钥和邀请码为独立的随机值。

```sh
mkdir -p data/backups
(
  set -euC
  umask 077
  secret=$(openssl rand -hex 48)
  invite=$(openssl rand -hex 8)
  printf 'SECRET_KEY=%s\nINVITE_CODE=%s\nALLOWED_HOSTS=localhost,127.0.0.1\nHTTPS=0\nAPP_UID=%s\nAPP_GID=%s\n' \
    "$secret" "$invite" "$(id -u)" "$(id -g)" > .env
)
```

将下面的内容保存为同目录下的 `compose.yaml`。如果 NAS 管理工具不读取项目目录中的 `.env` 来替换 Compose 变量，请在管理界面填写相应变量。

```yaml
services:
  web:
    image: xueayis/food-rating:latest
    init: true
    restart: unless-stopped
    user: "${APP_UID:-1000}:${APP_GID:-1000}"
    env_file: .env
    ports:
      - "${BIND_IP:-127.0.0.1}:${PORT:-8000}:8000"
    volumes:
      - ./data:/app/data
      - ${BACKUP_PATH:-./data/backups}:/backups
    healthcheck:
      test:
        - CMD
        - python
        - -c
        - >-
          import http.client, os;
          c = http.client.HTTPConnection('127.0.0.1', 8000, timeout=4);
          host = os.environ['ALLOWED_HOSTS'].split(',')[0];
          c.request('GET', '/login/', headers={'Host': host, 'X-Forwarded-Proto': 'https'});
          assert c.getresponse().status == 200
      interval: 30s
      timeout: 5s
      retries: 3
      start_period: 15s
```

```sh
docker compose up -d --wait
docker compose exec web python manage.py createsuperuser
docker compose ps
```

默认访问地址为 [http://127.0.0.1:8000/](http://127.0.0.1:8000/)，只能从 Docker 宿主机访问。远程 NAS 可以通过同机反向代理接入。生产部署建议将 `latest` 换为已验证的 `sha-完整提交号` 标签，避免拉取时意外升级。

## 常用配置

以下设置写入 `.env`，每行一个 `名称=值`。仓库的 `init_env.py` 仅用于首次配置，已有 `.env` 时会拒绝覆盖。

| 名称 | 用途 |
| --- | --- |
| `SECRET_KEY` | Django 签名密钥。每个实例生成独立随机值，常规升级时保留 |
| `INVITE_CODE` | 注册邀请码，区分大小写。显式设置 `INVITE_CODE=` 会开放注册 |
| `ALLOWED_HOSTS` | 允许访问的主机名，用英文逗号分隔，不带协议、端口或空格。首项用于容器健康检查 |
| `BIND_IP`、`PORT` | 宿主机监听地址和端口，默认 `127.0.0.1`、`8000` |
| `APP_UID`、`APP_GID` | 容器运行用户和组，默认均为 `1000`。需能写入数据和备份目录 |
| `BACKUP_PATH` | 宿主机备份目录，默认 `./data/backups`。可指向单独挂载且可写的 NAS 目录 |
| `HTTPS` | 反向代理已提供 HTTPS 时设为 `1`，开启 HTTPS 跳转和安全 Cookie |

修改后在项目目录重建容器，让配置生效。轮换邀请码不会影响已有账号。

```sh
docker compose up -d --force-recreate --wait
docker compose logs --tail 30 web
```

## 让朋友访问

准备好域名、证书和 HTTPS 反向代理后，将示例域名替换为自己的域名，并按上节重建容器。

```dotenv
ALLOWED_HOSTS=food.example.org,localhost,127.0.0.1
HTTPS=1
```

同机 Nginx 可将以下内容放进已配置证书的 HTTPS `server` 块。入口应将 HTTP 跳转到 HTTPS，覆盖客户端传入的转发协议，保留原始 Host。上传上限为三张照片预留了表单开销。

```nginx
location / {
    client_max_body_size 65m;
    proxy_set_header Host $http_host;
    proxy_set_header X-Forwarded-Proto $scheme;
    proxy_pass http://127.0.0.1:8000;
}
```

如果反向代理在另一台机器上，将 `BIND_IP` 设为宿主机的内网地址，并限制应用端口仅允许代理访问。图片必须经过应用验证登录状态，避免直接公开 `data/`。建议在入口对登录和注册限流。

用浏览器打开 `https://food.example.org/`。访客应进入登录页，完成登录后才能看到评价。发送给朋友的注册链接为 `https://food.example.org/register/`。

### HTTPS 隧道出现循环跳转

仅当公网入口强制 HTTPS，且隧道最后一跳改写了转发协议时，才需要以下设置。普通反向代理保留默认配置即可。

```dotenv
PUBLIC_HOST=food.example.org
TLS_PROXY_IPS=192.0.2.10,127.0.0.1
```

将示例地址 `192.0.2.10` 换成应用实际看到的直接代理地址。保留健康检查使用的 `127.0.0.1`，并让 `ALLOWED_HOSTS` 首项等于 `PUBLIC_HOST`。只有来源和主机名都匹配才按 HTTPS 处理，其他请求会跳转到对外域名。

## 更新版本

先[备份数据](data.md#备份与恢复)，将要保留的快照另存一份。相同日期的快照会在启动时更新。

**使用预构建镜像**时，先在 Compose 文件里选择目标镜像标签，然后执行以下命令。

```sh
docker compose pull web
docker compose up -d --wait
```

**从仓库构建**时，在工作区没有未提交修改的情况下执行以下命令。

```sh
git pull --ff-only
docker compose up -d --build --wait
```

容器启动时会自动执行数据库迁移。通过 `docker compose ps` 和 `docker compose logs --tail 30 web` 检查状态，再登录核对评分和图片。
