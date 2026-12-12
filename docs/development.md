[← 返回食记](../README.md) · [部署指南](deployment.md)

# 开发与测试

应用使用 Python 3.13、Django 5.2、SQLite、Django Templates、Tailwind CSS 和 HTMX。Pillow 与 pillow-heif 负责图片处理。运行所需的前端静态文件已经提交到仓库，只有修改样式或运行浏览器测试时才需要 Node.js。

## 本地开发

在独立的开发目录检出仓库，安装 Python 3.13 和 uv。以下命令适用于 macOS 和 Linux。开发库与正式数据应分开存放。

```sh
uv venv --python 3.13
source .venv/bin/activate
uv pip install -r requirements.txt
test -f .env || python3 init_env.py
export DATA_DIR="$PWD/data/dev"
python manage.py migrate
python manage.py createsuperuser
DEBUG=1 python manage.py runserver 127.0.0.1:8001
```

访问 [开发首页](http://127.0.0.1:8001/)。开发服务器只在本机使用。换终端后记得重新激活虚拟环境并设置相同的 `DATA_DIR`。

## 代码入口

| 位置 | 负责的内容 |
| --- | --- |
| [ratings/models.py](../ratings/models.py) | 餐厅、菜品、评价、图片和唯一性约束 |
| [ratings/catalog.py](../ratings/catalog.py) | 个人与综合评分、推荐统计、搜索和排序 |
| [ratings/views.py](../ratings/views.py) | 会话、权限、表单提交、配图访问 |
| [ratings/images.py](../ratings/images.py) | 图片解码、压缩和缩略图生成 |
| [templates/](../templates/) · [assets/style.css](../assets/style.css) · [static/editor.js](../static/editor.js) | 页面模板、样式和评价编辑交互 |
| [ratings/management/commands/](../ratings/management/commands/) | 表格导入和备份命令 |

## 运行测试

```sh
python manage.py test
python manage.py makemigrations --check --dry-run
```

使用 Node.js 22 和本机 Chrome 运行手机视口测试。Playwright 会启动独立的 Django 进程和临时数据库，测试结束后清理。测试脚本默认使用项目根目录的 `.venv/bin/python`。

```sh
npm ci
npm run build
npx playwright test
```

没有 Chrome 时，执行 `npx playwright install chromium`，然后运行 `PW_CHANNEL=chromium npx playwright test`。提交模板或样式调整前，检查生成的 `static/site.css` 是否同步更新。Docker 镜像会在构建时收集静态文件。

## 镜像发布

[GitHub Actions 工作流](../.github/workflows/image.yml) 对拉取请求运行镜像构建、迁移检查和 Django 测试。推送到 `main` 或在该分支手动触发时，测试通过后会向 Docker Hub 发布 `linux/amd64` 和 `linux/arm64` 镜像。浏览器测试在本地单独运行。

自行发布时，在 GitHub 仓库的 **Settings → Secrets and variables → Actions** 中配置变量 `DOCKERHUB_USERNAME` 和密钥 `DOCKERHUB_TOKEN`。镜像使用 `latest` 与 `sha-完整提交号` 两个标签。发布流程不会连接部署服务器，更新实例请按[升级步骤](deployment.md#更新版本)操作。

请勿提交 `.env`、用户上传内容、数据库、备份或含有真实评价的截图。更新文档截图时请使用独立的演示数据。
