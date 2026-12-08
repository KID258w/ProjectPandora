# Android EMAS 推送：本地客户端配置

本页说明 Android 客户端本地构建需要的 EMAS 和厂商通道参数。后端的 RAM AccessKey、测试命令和本地网络步骤见 [后端本地测试说明](../backend/mobile-system-push-local.md)。

## 配置本地 Android 参数

把 `android/local.properties.example` 复制为 `android/local.properties`，在本机填写以下配置。`local.properties` 已被 Git 忽略，不要提交，也不要把密钥贴到聊天或 issue 中。Gradle 命令行 `-P` 参数和环境变量也可覆盖这些本地属性。

| 属性 | 来源和用途 |
| --- | --- |
| `pandoraEmasAppKey` | EMAS 控制台中 Pandora Android 应用的 AppKey |
| `pandoraEmasAppSecret` | 同一个 EMAS Android 应用对应的 AppSecret，用于初始化客户端 SDK |
| `pandoraHuaweiAppId` | 华为开发者联盟应用信息里的 App ID；华为 EMAS 通道密钥仍在 EMAS 控制台配置 |
| `pandoraOppoAppKey` | OPPO 开放平台的 AppKey |
| `pandoraOppoAppSecret` | OPPO 开放平台的 AppSecret，用于客户端注册；OPPO MasterSecret 只放在 EMAS 控制台 |
| `pandoraVivoAppId` | vivo 开放平台的 AppID |
| `pandoraVivoAppKey` | vivo 开放平台的 AppKey；vivo AppSecret 只放在 EMAS 控制台 |

Android SDK 的 EMAS AppSecret 需要随客户端初始化参数编入 APK，因此仅通过被忽略的本地文件或构建环境传入；它不是后端 OpenAPI 凭证。服务端 RAM AccessKey 必须只留在 `backend/.env`。华为推送还会校验 APK 的签名证书 SHA-256：本地 debug APK 的指纹需登记到华为开发者联盟，本地 debug 签名与其他构建环境的签名可能不同。

如果某厂商的客户端参数暂时为空，该通道会跳过注册；EMAS 自有通道仍可用于可用的设备。App 只在用户登录或恢复有效会话后注册设备并绑定 Pandora 数据库用户 ID，退出账号时解绑。

## 通知横幅

App 使用 `pandora_task_notifications_high` 高重要性渠道，允许系统显示横幅提醒。Android 会保留已创建通知渠道的等级，因此这里使用了新的渠道 ID；升级 App 后会创建新渠道，后端也必须使用相同 ID。用户可以在系统设置中关闭横幅或降低通知等级，厂商系统也可能额外限制横幅显示。

## 构建并安装本地调试包

在 PowerShell 中执行：

```powershell
cd android
adb devices
adb reverse tcp:8000 tcp:8000
.\gradlew.bat :app:assembleDebug
adb install -r .\app\build\outputs\apk\debug\app-debug.apk
```

确认本地 Django 后端正在 `8000` 端口运行后，打开 App 并登录。Android 13 及以上系统首次登录会请求通知权限。设备注册、账号绑定和厂商 Token 日志可在另一个 PowerShell 窗口查看：

```powershell
adb logcat -s EMAS_PUSH PandoraPush
```

本地后端配置、单用户测试推送及真实任务通知的验证步骤见后端说明。点击系统通知会打开 App 的任务通知列表。
