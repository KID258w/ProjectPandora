# 使用 Jenkins 实现自动部署

> 面向：需要维护发布流程的同学。
> 相关文档：[`cicd-guide.md`](cicd-guide.md)（CI/CD 总览）、[`ci-gates.md`](ci-gates.md)（PR 门禁）。

## 1. 定位与分工

项目采用 **CI 与 CD 分离**：

| 环节 | 工具 | 做什么 |
| --- | --- | --- |
| 持续集成（CI） | GitHub Actions | PR 阶段自动跑 OpenSpec 规格校验、敏感文件扫描、后端测试、Web/Android 构建 |
| 持续部署（CD） | **Jenkins** | 合并到 `main` 后，自动把代码部署到云服务器 |

Jenkins 只承担「执行器 / 调度器 / 记录本 / 入口」四个角色，**部署逻辑全部在服务器上的 `deploy.sh` 里**：

```
deploy.sh   → 真正的部署逻辑（备份、切换、迁移、构建、健康检查、回滚）
Jenkins     → 决定"什么时候、由谁"去执行它
```

好处是：脚本可以手动跑、可以被 Jenkins 跑、也可以换成 crontab 跑，Jenkins 不是唯一入口。

## 2. 架构

```
开发者 push ──► GitHub（dev / main）
                    │
                    │ Jenkins 每 10 分钟检查一次目标分支最新 commit
                    ▼
          Jenkins（与服务同机，127.0.0.1:8080）
                    │ 执行 /opt/pandora/deploy.sh <branch> auto
                    ▼
          /opt/pandora/app  ──►  systemd: pandora-backend（Gunicorn 127.0.0.1:8002）
                                    ▲
          /var/lib/pandora/         │
          ├── db.sqlite3            │（部署不触碰）
          ├── media/                │
          └── backup/               │
                                    │
          Nginx 443 ──► 静态资源 / 反向代理 ──┘
```

关键点：

- Jenkins 与部署目标同机，执行脚本不需要 SSH、不需要跨网络传文件
- Jenkins 只监听 `127.0.0.1:8080`，公网不可达（安全组不放行 8080）
- 代码目录与数据目录严格分离，部署不会影响已有业务数据

## 3. 前置条件

| 项 | 要求 |
| --- | --- |
| 服务器 | Linux（本环境实测 Ubuntu 22.04.5 LTS，2 核 / 1.6G 内存 / 2G swap） |
| 已部署的服务 | Nginx + Gunicorn + systemd（见 `docs/cicd/server-deploy.md` 的等价手工部署流程） |
| 数据与配置 | `/var/lib/pandora/`（数据库、附件、备份）、`/opt/pandora/shared/.env` |
| 服务器可访问 | `codeload.github.com` 与 `api.github.com`（用于取代码和查询 commit） |
| 内存 | Jenkins 自身约 500MB；`vite build` 峰值约 1G。**1.5G 以下建议先加 swap** |

> 内存不足的表现：构建过程中进程被 `Killed`。可加大 swap 或把前端构建移到本地。

## 4. 服务器准备

### 4.1 安装 Java

Jenkins 2.5xx 需要 Java 17 或 21：

```bash
apt-get install -y openjdk-21-jre-headless
java -version
```

### 4.2 安装 Jenkins（国内网络处理）

官方 apt 源在国内经常超时，GPG key 也可能校验失败。推荐**直接用 deb 包安装**：

```bash
# 从官方索引取最新 deb 路径
PKG=$(curl -fsSL https://pkg.jenkins.io/debian-stable/binary/Packages.gz \
  | gunzip | awk '/^Filename:/{print $2}' | tail -1)
PKG=${PKG#./}
echo "$PKG"

# 国内下载慢，用清华镜像（同版本号）
VER=$(basename "$PKG" | sed -E 's/^jenkins_([0-9.]+)_all\.deb$/\1/')
curl -fL --max-time 900 -o /tmp/jenkins.deb \
  "https://mirrors.tuna.tsinghua.edu.cn/jenkins/debian-stable/jenkins_${VER}_all.deb"

# 安装（apt 会自动补依赖）
apt-get install -y daemon psmisc net-tools
apt-get install -y /tmp/jenkins.deb
systemctl enable --now jenkins
```

> 不要用 `dpkg -i` 后不跑 `apt-get install -fy`，否则可能停在「已安装但文件缺失」的坏状态。

### 4.3 内存与权限配置

Jenkins 需要操作 `/opt/pandora` 并执行 `systemctl restart`。本环境（实验/演示服务器）直接以 root 运行：

```bash
sed -i 's/^JENKINS_USER=.*/JENKINS_USER=root/' /etc/default/jenkins

grep -q '^JAVA_ARGS=' /etc/default/jenkins \
  && sed -i 's|^JAVA_ARGS=.*|JAVA_ARGS="-Xmx384m -Xms128m -Djava.awt.headless=true"|' /etc/default/jenkins \
  || echo 'JAVA_ARGS="-Xmx384m -Xms128m -Djava.awt.headless=true"' >> /etc/default/jenkins

systemctl daemon-reload && systemctl restart jenkins
```

> 生产环境不应以 root 运行 Jenkins。更稳妥的做法是给它专用的 sudo 白名单：
> ```
> jenkins ALL=(ALL) NOPASSWD: /bin/systemctl restart pandora-backend, /bin/systemctl status pandora-backend
> ```
> 并把 `/opt/pandora`、`/var/lib/pandora` 的属主交给 `jenkins`。

同时把并发执行器限制为 1，避免两个构建同时跑把 1.6G 内存打爆：

**系统管理 → 节点（Nodes）→ Built-in Node → 齿轮 → Number of executors = 1 → 保存**

### 4.4 访问方式（SSH 隧道）

**不要**在云安全组放行 8080。通过本机转发访问：

```bash
ssh -L 8080:127.0.0.1:8080 root@<服务器IP>
```

然后浏览器打开 `http://127.0.0.1:8080`。首次登录密码在：

```bash
cat /var/lib/jenkins/secrets/initialAdminPassword
```

### 4.5 插件（可选）

本方案**不依赖任何插件**（Freestyle + Execute shell 都是 Jenkins 内置功能）。如果需要 Pipeline 等插件，官方更新中心在国内基本不可用，需切换到国内镜像并**清理缓存**：

```bash
cat > /var/lib/jenkins/hudson.model.UpdateCenter.xml <<'EOF'
<?xml version='1.1' encoding='UTF-8'?>
<sites>
  <site>
    <id>default</id>
    <url>https://mirrors.tuna.tsinghua.edu.cn/jenkins/updates/update-center.json</url>
  </site>
</sites>
EOF

rm -rf /var/lib/jenkins/updates/*      # 关键：不清缓存仍会指向官方源
systemctl restart jenkins
sleep 40
grep -o 'https://[^"]*' /var/lib/jenkins/updates/default.json | sort -u | head -3
```

最后一步必须看到 `mirrors.tuna.tsinghua.edu.cn`，否则镜像没生效。

> 插件下载失败时，日志里常见 `SocketTimeoutException`、`Inconsistent file length`、
> `Plugin is missing: xxx`（级联失败）——都是网络问题，不是配置错误。

## 5. 部署脚本 deploy.sh

脚本放在 `/opt/pandora/deploy.sh`（**不进仓库**，属于服务器本地运维资产；本文档保留完整内容以便重建）。

### 5.1 设计原则

| 原则 | 落地方式 |
| --- | --- |
| 幂等 | 远端 SHA 与线上相同时直接退出 |
| 版本确定 | 按 **commit SHA** 下载代码，而不是按分支名 |
| 原子切换 | 先解压到 `app-new`，再 `mv` 切换，失败可整目录回退 |
| 数据隔离 | 数据库、附件、`.env` 都在代码目录之外 |
| 可回滚 | 保留 `app-old` + 部署前备份数据库 |
| 可观测 | 每步打印进度；Jenkins 保存完整日志 |

### 5.2 完整脚本

```bash
#!/usr/bin/env bash
# 用法：
#   ./deploy.sh <branch>          强制部署指定分支
#   ./deploy.sh <branch> auto     仅当远端有新提交时才部署
set -euo pipefail

export PATH=/usr/local/bin:/usr/bin:/bin:/usr/local/sbin:/usr/sbin:/sbin:$PATH
export NODE_OPTIONS="${NODE_OPTIONS:---max-old-space-size=768}"

BRANCH="${1:-main}"
MODE="${2:-force}"
REPO="KID258w/ProjectPandora"
APP=/opt/pandora/app
NEW=/opt/pandora/app-new
OLD=/opt/pandora/app-old
SBK=/var/lib/pandora/backup
VENV=/opt/pandora/venv
PUBLIC_URL=https://pandora.xinphotoshare.click
STAMP="$(date +%Y%m%d-%H%M%S)"

echo "==> 0/7 检查远端最新提交"
REMOTE_SHA="$(curl -fsSL --max-time 20 \
  "https://api.github.com/repos/$REPO/commits/$BRANCH" 2>/dev/null \
  | python3 -c "import sys,json;print(json.load(sys.stdin)['sha'])" 2>/dev/null || true)"
CURRENT_SHA="$(awk '{print $1}' "$APP/.deploy-sha" 2>/dev/null || true)"
echo "    远端: ${REMOTE_SHA:-查询失败}"
echo "    线上: ${CURRENT_SHA:-未记录}"

if [ "$MODE" = "auto" ] && [ -n "$REMOTE_SHA" ] && [ "$REMOTE_SHA" = "$CURRENT_SHA" ]; then
  echo "    已是最新（${REMOTE_SHA:0:12}），跳过部署"
  exit 0
fi

echo "==> 1/7 备份当前代码与数据库"
mkdir -p "$SBK"
tar -czf "$SBK/app-$STAMP.tar.gz" -C /opt/pandora app
cp -a /var/lib/pandora/db.sqlite3 "$SBK/db-$STAMP.sqlite3"
if [ -d /var/lib/pandora/media ]; then
  cp -a /var/lib/pandora/media "$SBK/media-$STAMP"
fi

echo "==> 2/7 下载代码（$BRANCH）"
rm -rf "$NEW" "$NEW.tgz"; mkdir -p "$NEW"
if [ -n "$REMOTE_SHA" ]; then
  TAR_URL="https://codeload.github.com/$REPO/tar.gz/$REMOTE_SHA"
else
  TAR_URL="https://codeload.github.com/$REPO/tar.gz/refs/heads/$BRANCH"
fi
if ! curl -fsSL --max-time 180 -o "$NEW.tgz" "$TAR_URL"; then
  echo "    官方源失败，改用镜像"
  curl -fsSL --max-time 180 -o "$NEW.tgz" \
    "https://ghfast.top/https://github.com/$REPO/archive/refs/heads/$BRANCH.tar.gz"
fi
tar -xzf "$NEW.tgz" -C "$NEW" --strip-components=1
rm -f "$NEW.tgz"
ln -sf /opt/pandora/shared/.env "$NEW/backend/.env"
echo "${REMOTE_SHA:-unknown} $BRANCH $STAMP" > "$NEW/.deploy-sha"

echo "==> 3/7 安装后端依赖"
"$VENV/bin/pip" install -q -r "$NEW/backend/requirements.txt"

echo "==> 4/7 切换代码目录"
rm -rf "$OLD"
mv "$APP" "$OLD"
mv "$NEW" "$APP"

echo "==> 5/7 数据库迁移与静态文件"
cd "$APP/backend"
export PYTHONPATH=/opt/pandora:"$APP/backend"
export DJANGO_SETTINGS_MODULE=prod_settings
"$VENV/bin/python" manage.py migrate --noinput
"$VENV/bin/python" manage.py migrate_legacy_company_item_attachments
"$VENV/bin/python" manage.py collectstatic --noinput >/dev/null

echo "==> 6/7 前端构建"
cd "$APP/web"
if ! npm ci --silent 2>/dev/null; then
  npm install --silent
fi
VITE_API_BASE_URL="$PUBLIC_URL" npm run build --silent

echo "==> 7/7 重启后端并做健康检查"
systemctl restart pandora-backend
for i in $(seq 1 20); do
  if curl -fsS --max-time 3 "$PUBLIC_URL/api/health/" >/dev/null 2>&1; then
    if ! (cd "$APP/backend" && "$VENV/bin/python" manage.py migrate_legacy_company_item_attachments --prune-local); then
      echo "⚠️  COS 中的数据已验证；本地旧附件副本清理失败，保留副本并稍后重试。" >&2
    fi
    echo " ✅ 部署成功：$BRANCH @ ${REMOTE_SHA:0:12}"
    exit 0
  fi
  echo "    健康检查第 $i/20 次未通过，3s 后重试"
  sleep 3
done

echo "❌ 健康检查失败，自动回滚" >&2
rm -rf "$APP.failed"
mv "$APP" "$APP.failed"
if [ -d "$OLD" ]; then
  mv "$OLD" "$APP"
  systemctl restart pandora-backend
  echo "已回滚到上一个版本" >&2
else
  echo "没有可回滚的旧版本，请人工处理" >&2
fi
exit 1
```

### 5.3 使用方式

```bash
chmod +x /opt/pandora/deploy.sh

/opt/pandora/deploy.sh main          # 强制部署 main
/opt/pandora/deploy.sh main auto     # 有更新才部署（Jenkins 定时任务用这个）
```

## 6. Jenkins 任务配置

### 6.1 界面配置

1. **New Item** → 名称 `pandora-deploy` → **Freestyle project**
2. 勾选 **This project is parameterized（参数化构建）**
   - Add Parameter → **Choice Parameter**
   - Name：`BRANCH`
   - Choices（每行一个，`main` 放第一行作为默认值）：
     ```
     main
     dev
     ```
3. **Triggers** → 勾选 **Build periodically（定时构建）**
   - 日程表：`H/10 * * * *`（每 10 分钟检查一次）
4. **Build Steps** → Add build step → **Execute shell（执行 shell）**
   ```bash
   /opt/pandora/deploy.sh $BRANCH auto
   ```
5. 勾选 **Discard old builds（丢弃旧的构建）**：保持 7 天 / 最多 20 个
6. **Save**

> `H` 是 Jenkins 的散列占位符，会随机到某一分钟，避免多个任务整点同时触发。

### 6.2 配置文件兜底（UI 异常时）

新版 Jenkins 在缺少 UI 插件（`bootstrap5-api` 等）时，「增加构建步骤」可能点不出编辑框。此时可直接写 job 的配置文件，绕过界面：

```bash
mkdir -p /var/lib/jenkins/jobs/pandora-deploy
cat > /var/lib/jenkins/jobs/pandora-deploy/config.xml <<'EOF'
<?xml version='1.1' encoding='UTF-8'?>
<project>
  <description>Pandora 自动部署</description>
  <keepDependencies>false</keepDependencies>
  <properties>
    <hudson.model.ParametersDefinitionProperty>
      <parameterDefinitions>
        <hudson.model.ChoiceParameterDefinition>
          <name>BRANCH</name>
          <choices class="java.util.Arrays$ArrayList">
            <a class="string-array">
              <string>main</string>
              <string>dev</string>
            </a>
          </choices>
          <description>要部署的分支</description>
        </hudson.model.ChoiceParameterDefinition>
      </parameterDefinitions>
    </hudson.model.ParametersDefinitionProperty>
  </properties>
  <scm class="hudson.scm.NullSCM"/>
  <canRoam>true</canRoam>
  <disabled>false</disabled>
  <blockBuildWhenDownstreamBuilding>false</blockBuildWhenDownstreamBuilding>
  <blockBuildWhenUpstreamBuilding>false</blockBuildWhenUpstreamBuilding>
  <triggers>
    <hudson.triggers.TimerTrigger>
      <spec>H/10 * * * *</spec>
    </hudson.triggers.TimerTrigger>
  </triggers>
  <concurrentBuild>false</concurrentBuild>
  <builders>
    <hudson.tasks.Shell>
      <command>/opt/pandora/deploy.sh $BRANCH auto</command>
    </hudson.tasks.Shell>
  </builders>
  <publishers/>
  <buildWrappers/>
</project>
EOF

chown -R jenkins:jenkins /var/lib/jenkins/jobs 2>/dev/null || true
systemctl restart jenkins
```

### 6.3 触发方式

| 方式 | 操作 |
| --- | --- |
| 定时自动 | 每 10 分钟检查一次，有新提交就部署（无需人工） |
| 手动 | Job 页面 → **Build with Parameters** → 选分支 → 构建 |
| API 触发 | `curl -u <user>:<token> -X POST "http://127.0.0.1:8080/job/pandora-deploy/buildWithParameters?BRANCH=main"` |

## 7. 部署流程详解

| 步骤 | 动作 | 为什么 |
| --- | --- | --- |
| 0/7 | 查询远端 commit SHA，与 `app/.deploy-sha` 比对 | 无变化直接退出，避免无意义重启 |
| 1/7 | 打包 `app` 目录，复制数据库和 `/var/lib/pandora/media` | 回滚与灾难恢复的底线 |
| 2/7 | 按 SHA 下载 tarball → 解压到 `app-new` → 链 `.env` | 按 SHA 保证部署的正是审核过的版本 |
| 3/7 | `pip install -r requirements.txt` | 失败时线上仍是旧版本 |
| 4/7 | `mv app app-old && mv app-new app` | 原子切换，不出现"半个版本" |
| 5/7 | `migrate` + 旧事项附件迁移 + `collectstatic` | 先备份本地媒体，再核验迁移到私有 COS |
| 6/7 | `npm ci` + `vite build` | 静态产物交给 Nginx 直接读 |
| 7/7 | 重启 gunicorn，轮询 `/api/health/` 20 次 | 进程起来 ≠ 服务可用 |
| 健康检查失败 | 新目录改名 `app.failed`，`app-old` 换回 `app`，重启 | 本地媒体副本仍保留，旧版本可以读取 |
| 健康检查通过 | 用 `--prune-local` 清理已验证迁移的本地副本 | 清理失败不影响已上线功能，可重试 |

## 8. 回滚

**自动**：健康检查失败时脚本自行回滚（见第 7 步）。

**手动**：

```bash
cd /opt/pandora
mv app app-broken && mv app-old app
systemctl restart pandora-backend
```

**数据回滚**（仅当新版本迁移不可逆时）：

```bash
systemctl stop pandora-backend
cp -a /var/lib/pandora/backup/db-YYYYMMDD-HHMM.sqlite3 /var/lib/pandora/db.sqlite3
systemctl start pandora-backend
```

> 代码回滚与数据回滚是两件事：换回旧代码不会自动让数据库回到旧结构。

## 9. 为什么用定时轮询而不是 Webhook

| 方式 | 优点 | 代价 |
| --- | --- | --- |
| Webhook | push 秒级触发 | 必须把 Jenkins 暴露到公网（高危面）、要额外域名与证书、依赖 GitHub 插件 |
| **定时轮询** | 零公网暴露、零插件依赖、实现简单 | 最多 10 分钟延迟 |

对低频发布、内网环境，延迟不是瓶颈，安全性收益更大。且 SHA 比对让轮询几乎零成本：无变化时脚本 2 秒退出。

## 10. 故障排查

| 现象 | 原因 | 处理 |
| --- | --- | --- |
| Jenkins 起不来，日志 `failed to find a valid Java installation` | 未装 JDK | `apt-get install -y openjdk-21-jre-headless` |
| 插件安装大量失败（SocketTimeout / Inconsistent file length） | 官方更新中心国内不可达 | 换清华镜像并**清理 `/var/lib/jenkins/updates/*`** |
| 「增加构建步骤」点不出编辑框 | 缺少 UI 插件（bootstrap5-api 等） | 用 6.2 的 config.xml 方式，或补齐 UI 插件 |
| 构建日志 `Killed` | 内存不足 | 加 swap、限制 JVM 堆、或把前端构建移到本地 |
| `ln: failed to create symbolic link .../backend/.env` | 解压时未剥离顶层目录 | `tar --strip-components=1` |
| `migrate` 失败 | 迁移与现有数据冲突 | 用第 8 节的数据回滚，再排查迁移 |
| 健康检查失败 | 环境变量缺失、迁移失败、端口冲突 | `journalctl -u pandora-backend -n 80` |
| 每次构建都"跳过部署" | 远端 SHA 与线上一致 | 正常行为；有更新时才会部署 |

## 11. 验收清单

- [ ] Jenkins 服务 `active`，只能通过 SSH 隧道访问（安全组未放行 8080）
- [ ] Job `pandora-deploy` 存在，包含参数 `BRANCH`、定时构建、Execute shell
- [ ] 手动执行 `/opt/pandora/deploy.sh main` 成功
- [ ] Jenkins 触发一次「已是最新，跳过部署」，状态 `SUCCESS`
- [ ] 向 `main` 推送新提交后，Jenkins 自动完成一次完整部署
- [ ] `/opt/pandora/app/.deploy-sha` 记录的是最新 commit SHA
- [ ] `/var/lib/pandora/backup/` 每次部署前新增一份 app 与 db 备份
- [ ] 健康检查失败时能自动回滚（可人为制造失败验证）
- [ ] 部署后业务数据与附件未丢失

## 12. 已知局限

1. **10 分钟延迟**：轮询机制的代价；要实时需上 Webhook 并暴露 Jenkins
2. **构建占用生产资源**：前端构建在服务器上执行，1.6G 内存下偶有压力
3. **单机单实例**：重启期间有秒级中断，无零停机能力
4. **回滚不含数据库迁移**：不可逆迁移需人工恢复备份
5. **Jenkins 以 root 运行**：实验环境可接受，生产应改独立用户 + sudo 白名单
6. **无测试门禁**：部署前不跑测试，依赖 GitHub Actions 的 PR 检查兜底
7. **未做通知**：部署结果需人工查看，可后续接入邮件/企业微信

## 13. 后续可改进

- 把部署结果通知到群（邮件/Webhook → 企业微信机器人）
- 部署前增加一次 `manage.py check --deploy` 与数据库连通性检查
- 用 `git worktree` 或软链接（`releases/<sha>` + `current`）替代 `app/app-old`，支持保留多个历史版本
- 数据层切换 MySQL 后，把备份策略改为 `mysqldump`
- 引入 Webhook + 反向代理（独立子域名 + 证书）实现秒级触发
