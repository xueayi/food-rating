<div align="center">
  <img src="static/bowl.svg" width="68" alt="">
  <h1>食记 · Food Rating</h1>
  <p>和朋友一起记下吃过的餐厅、值得再点的菜，还有每个人的口味。</p>
  <p>
    <a href="https://github.com/xueayi/food-rating/actions/workflows/image.yml"><img src="https://github.com/xueayi/food-rating/actions/workflows/image.yml/badge.svg?branch=main" alt="构建与测试状态"></a>
    <a href="https://hub.docker.com/r/xueayis/food-rating"><img src="https://img.shields.io/badge/Docker%20Hub-amd64%20%7C%20arm64-2496ED?logo=docker&logoColor=white" alt="Docker Hub 提供 amd64 和 arm64 镜像"></a>
  </p>
  <p>
    <a href="#快速开始">快速开始</a> ·
    <a href="#手机上怎么用">手机预览</a> ·
    <a href="#评分怎么算">评分规则</a> ·
    <a href="docs/deployment.md">部署指南</a> ·
    <a href="docs/data.md">导入与备份</a>
  </p>
</div>

![食记桌面首页，按综合分排列餐厅，展示店铺类型、菜品概要、评分人数和推荐意向](docs/screenshots/home.png)

**食记**是一款可以自托管的餐厅与菜品评分应用。约饭前，按综合评分挑一家店。坐下点菜时，选一位口味相近的朋友，看看对方推荐了哪道菜。

- **选餐厅，也能直接找菜。** 搜索店名或菜名，按分数、最近评价或评分人数排序，按店铺类型和推荐意向筛选。首页卡片分别统计店铺的推荐人数和菜品的推荐票数。
- **俳句锐评。** 可选接入兼容 Responses API 的模型，在首页和餐厅详情展示五七五短诗。
- **动态。** 评分和日常分享按更新时间排列。点右下角加号，切换到「动态」即可分享文字、图片、标签、图标和手填地点，无需打分。
- **区分同名店。** 新店可选「公司」或「周边」，同名不同类型独立计分。升级时旧店归为「公司」。
- **神农榜与个人主页。** 按评分条数查看成员排名，点击成员查看个人均分、评分分布、点评和动态。首页显示综合评分，餐厅与菜品详情仍可按成员查看。
- **数据分析。** 分别查看餐厅和菜品的评分分布、均分与实力分。实力分采用贝叶斯收缩估计，减少少量极端评分对排名的影响。
- **一张表单就能记。** 菜品留空评价整家店，填上菜名就给这道菜打分。可以只给分，也可以附上评论和照片。
- **数据留在自己的服务器。** 一个应用容器，SQLite 存评分，文件目录存图片。默认凭邀请码注册，登录后才能查看记录和配图。

## 快速开始

准备好 Git、Python 3 和带 Compose v2 的 Docker。以下命令适用于 macOS 和 Linux，使用仓库内的 Compose 配置从源码构建。已有 NAS 或想直接拉取镜像，可看 [Docker Hub 部署方法](docs/deployment.md#使用预构建镜像)。

```sh
git clone https://github.com/xueayi/food-rating.git
cd food-rating
python3 init_env.py
mkdir -p data/backups
printf 'APP_UID=%s\nAPP_GID=%s\n' "$(id -u)" "$(id -g)" >> .env
docker compose up -d --build --wait
docker compose exec web python manage.py createsuperuser
```

打开 [本机首页](http://127.0.0.1:8000/)，用刚创建的管理员账号登录，点右下角的 **＋** 写下第一条评价。

默认仅本机可访问。给朋友使用前，先[配置 HTTPS 和域名](docs/deployment.md#让朋友访问)，再分享注册链接 `/register/` 和 `.env` 里的 `INVITE_CODE`。请勿分享整个 `.env` 文件。

## 手机上怎么用

| 查看餐厅详情 | 切换评分视角 | 创建菜品评价 |
| :---: | :---: | :---: |
| [![手机上的餐厅详情和菜品评分](docs/screenshots/restaurant.png)](docs/screenshots/restaurant.png) | [![按用户名搜索并切换评分视角](docs/screenshots/people.png)](docs/screenshots/people.png) | [![给一道菜评分、写评论和添加图片](docs/screenshots/review.png)](docs/screenshots/review.png) |

[查看手机首页](docs/screenshots/phone.png) · [查看动态](docs/screenshots/timeline.png)

截图使用虚构的演示数据，点击手机截图可查看大图。

每条评价最多附 **3 张照片**。点击「添加图片」调用系统图片选择器，是否提供拍照取决于手机和浏览器。应用会生成 WebP 大图和缩略图，不保留原图。没有照片时可以自动匹配，或从六种食物图标中选择。

## 启用俳句锐评

默认关闭。超级管理员可在个人主页的「模型设置」中填写完整的 Responses 接口地址、模型名和密钥。请使用可信服务，优先通过 HTTPS 连接。启用后，模型会收到店名、旧俳句及最近 50 条评分的菜名、分数、推荐意向、标签和评论摘录。请先告知成员，避免在评论中填写敏感信息。

容器启动时和之后每小时检查一次，每家店每周按上海时间自周一开始判断是否改写。模型决定保留旧评时，发布日期不变。请求失败或格式校验未通过，保留旧评，6 小时后可重试。可运行 `docker compose exec web python manage.py update_critiques` 立即检查本周尚未处理的餐厅。

模型配置单独保存在持久化目录的 `data/model.json` 中，包含明文密钥。请限制文件访问权限，勿提交到仓库。应用的常规数据库备份不包含此文件，迁移时需安全转移或重新配置。

## 评分怎么算

评分范围为 **0 到 10 分**，可填一位小数。每人对每家餐厅和每道菜各保留一条评价，再次评分会更新原记录。

以截图中的「青柚面馆」为例，**餐厅评分优先于菜品均分**。没有给餐厅单独打分时，使用这个人在该店的菜品均分。

| 打分人 | 葱油拌面 | 黄鱼面 | 餐厅评分 | 计入餐厅综合分 |
| --- | ---: | ---: | ---: | ---: |
| 小满 | 9.8 | 8.8 | 未评 | 9.3 |
| 阿栗 | 9.6 | 9.2 | 9.4 | 9.4 |
| 冬青 | 9.4 | 9.0 | 9.5 | 9.5 |
| **综合分** | **9.6** | **9.0** | | **9.4** |

三个人各占一票，餐厅综合分为 `(9.3 + 9.4 + 9.5) ÷ 3 = 9.4`。菜品分只看给这道菜打过分的人。均分在展示时才四舍五入，未评分不参与计算，**0 分有效**。

「推荐」和「不推荐」由打分人自选，和分数分开统计。可以推荐一家店，同时不推荐其中一道菜。

## 部署与维护

| 想做什么 | 从这里开始 |
| --- | --- |
| 在 NAS 上运行、配置域名、修改邀请码 | [部署与配置](docs/deployment.md) |
| 把已有评分表导入指定账号 | [CSV 和 Excel 导入示例](docs/data.md#导入评分表) |
| 升级、换机器或从备份恢复 | [备份与恢复](docs/data.md#备份与恢复) |
| 在本地运行、修改样式、执行测试 | [开发与测试](docs/development.md) |

管理员可以在 `/admin/` 管理用户、修正餐厅和菜品名称，批量清除文字评论或删除整条评价。普通成员只能编辑和删除自己的评价。

## 参与改进

欢迎在 [Issues](https://github.com/xueayi/food-rating/issues) 提交问题或建议。报告问题时请附上复现步骤、浏览器和部署方式，截图中请隐去账号、私人评价和邀请码。
