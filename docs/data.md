[← 返回食记](../README.md) · [部署指南](deployment.md)

# 数据导入与维护

## 导入评分表

一份表对应一个已存在的用户。支持 UTF-8 编码的 CSV 和 Excel 工作簿（`.xlsx`，读取当前活动工作表）。同一家餐厅的多道菜横向排列，可以按需增加成对的「菜品、评价」列。

```csv
商户,平均分,菜品,评价,菜品,评价,备注
青柚面馆,9.3,葱油拌面,9.8,黄鱼面,8.8,
南风里,,菠萝炒饭,8.2,,,适合两人分享
不推荐,,,,,,
示例餐厅,,,0,,,等餐时间太长
```

将示例保存为项目目录下的 `ratings.csv`。表头和列顺序须与示例一致，保留空列的分隔符。

- **评价**列填 0 到 10 的数字，最多一位小数。空行及整组留空的菜品、评价列会跳过。
- **平均分**可留空。填写后会按本行菜品重新计算并校验，误差超过 `0.000001` 会中止导入。对于循环小数，建议保留足够精度或留空。Excel 公式需先在表格软件中计算并保存。
- **备注**写入该行的每条评价。表中没有日期列，评价时间为导入时间。
- **不推荐**单独占一行，此后所有记录都标记为不推荐。该区域可以留空菜名，直接在「评价」列填写餐厅分数。示例最后一行会导入一条 0 分的餐厅评价。
- **重复记录**在同一文件内会触发错误。数据库里已经存在的同一用户、同一对象的评价会跳过，有差异时提示保留已有修改。

先将文件放进容器，设置目标用户名并预演。以下 `reader` 需要替换为实际账号。

```sh
account=reader
docker compose exec -T web sh -c 'cat > /tmp/ratings.csv' < ratings.csv
docker compose exec web python manage.py import_ratings /tmp/ratings.csv --user "$account"
```

预演结束会回滚。示例在空库中应新增 3 家餐厅、3 道菜、4 条评价，核对 1 个平均分。确认数量无误后，在同一终端加入 `--apply` 写入并清理临时文件。

```sh
docker compose exec web python manage.py import_ratings /tmp/ratings.csv --user "$account" --apply
docker compose exec web rm /tmp/ratings.csv
```

导入 Excel 时，将上述命令中的文件名和容器路径都改为 `.xlsx` 后缀。

## 图片与存储

每条评价或动态最多 3 张图，单张不超过 10 MB。支持 JPEG、PNG、GIF、WebP 和 HEIC。服务端校正方向、移除元数据并转为 WebP。GIF、APNG 和 WebP 动图的大图与缩略图均保留动画，每张最多 500 帧，所有帧合计不超过 5000 万像素。配图链接无需登录即可打开。列表按需加载缩略图，点击后加载大图。若需要保留原片，请自行保存。

| 宿主机默认路径 | 内容 |
| --- | --- |
| `data/db.sqlite3` | 账号、会话、餐厅、菜品、评价和配图索引 |
| `data/media/full/` | 最长边不超过 1600 像素的 WebP 大图 |
| `data/media/thumb/` | 最长边不超过 400 像素的 WebP 缩略图 |
| `data/backups/` | SQLite 快照和增量备份的图片 |

主库应放在本地磁盘上，避免跨主机共享同一个运行中的 SQLite 文件。备份可通过 `BACKUP_PATH` 指向单独的专用存储。请限制数据目录和备份目录的访问权限。

## 备份与恢复

Docker 容器启动后自动备份，此后每 24 小时运行一次，失败后每小时重试。数据库快照按上海日期命名，同日更新，保留最近 30 天。图片按文件名增量复制到备份目录中的 `media/`。删除评价会清理在线配图，历史备份图片不会随快照过期而自动删除。

手动执行备份并查看结果。

```sh
docker compose exec web python manage.py backup
docker compose logs --tail 30 web
```

### 恢复到指定日期

1. 在项目根目录执行 `docker compose down`。将当前 `.env`、`data/` 和要恢复的快照另存到安全位置。当天快照会在下次启动时更新。
2. 在空的暂存目录准备恢复文件。示例使用默认备份路径。修改过 `BACKUP_PATH` 时，将 `backup` 改为实际宿主机路径。

```sh
backup=./data/backups
ls "$backup"/food-*.sqlite3
```

3. 将下面的日期替换为上一步列出的实际备份日期。先将快照与配图复制到暂存目录，检查复制结果。

```sh
day=2026-01-15
(
  set -eu
  test -f "$backup/food-$day.sqlite3"
  mkdir data/restore
  cp "$backup/food-$day.sqlite3" data/restore/db.sqlite3
  if [ -d "$backup/media" ]; then cp -R "$backup/media" data/restore/media; fi
  ls -lh data/restore
)
```

4. 保持停机，将原来的 `data/db.sqlite3`、同名的 SQLite 日志文件及 `data/media/` 移到单独的保留目录。将 `data/restore/` 中的数据库和配图目录移至 `data/` 下，确保容器运行用户可读写。
5. 执行 `docker compose up -d --wait`，登录检查历史评价、图片和用户权限。确认恢复成功后再处理旧数据。

### 迁移到新机器

在原机器备份后停机，将 Compose 配置、`.env` 和完整的 `data/` 安全复制到新机器。若使用外部备份目录，单独迁移或重新挂载该目录。检查 UID、GID、域名及目录权限后，使用同一版本的镜像启动。使用源码构建时还需复制或检出对应版本的代码。
