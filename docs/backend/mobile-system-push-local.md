# EMAS 移动推送：本地后端测试

本地测试阶段由 Pandora 后端调用 EMAS Push OpenAPI，EMAS 再通过自有通道或华为、OPPO、vivo 厂商通道向已绑定的 Android 设备发送通知。App 内的任务通知记录仍负责历史、未读数和流程状态。

## 后端本地配置

在 `backend/.env` 填写以下服务端配置。模板见 `backend/.env.example`：

| 变量 | 值从哪里获取 |
| --- | --- |
| `EMAS_PUSH_ACCESS_KEY_ID` | 专门用于后端调用 EMAS OpenAPI 的 RAM 子账号 AccessKey ID |
| `EMAS_PUSH_ACCESS_KEY_SECRET` | 上述 RAM 子账号的 AccessKey Secret |
| `EMAS_PUSH_APP_KEY` | EMAS 移动推送 Android 应用的 AppKey，使用数字值 |
| `EMAS_PUSH_ENABLED` | 本地联调时设为 `true`；临时停用可设为 `false` |
| `EMAS_PUSH_REGION_ID` | 使用 `cn-hangzhou` |
| `EMAS_PUSH_ENDPOINT` | 使用 `cloudpush.aliyuncs.com` |

RAM AccessKey 与 AppKey/AppSecret、Huawei/OPPO/vivo 厂商密钥用途不同。只把 RAM AccessKey 放在后端 `.env`，不要放进 Android 配置或提交到 Git。

本项目通过 `Push` OpenAPI 发送通知。给 `.env` 中 AccessKey 所属 RAM 用户添加以下自定义策略即可只允许该 API 操作：

```json
{
  "Version": "1",
  "Statement": [
    {
      "Effect": "Allow",
      "Action": ["mpush:Push"],
      "Resource": ["*"]
    }
  ]
}
```

当前 `Push` OpenAPI 的 RAM 授权信息将资源类型标为全部资源，因此策略以单一 `mpush:Push` Action 限定操作范围。若改用系统策略 `AliyunMPushFullAccess`，它会授予移动推送的完整管理权限。

## 向手机发送一条本地测试通知

后端推送使用的 Android 通知渠道 ID 为 `pandora_task_notifications_high`，必须与 Android 客户端创建的高重要性渠道一致。更改渠道 ID 时，需要同时更新后端和客户端并重新安装/升级 App。

任务提醒的 EMAS 请求使用各厂商对应的分类参数：Huawei `WORK`（对应华为本地通知 `CATEGORY_REMINDER`）、OPPO `TODO`、vivo `TODO`。Huawei 的提醒重要级别继续使用 EMAS 应用配置中的 `NORMAL`；vivo 不额外传一级 `AndroidNotificationVivoChannel`，按 EMAS 建议只使用二级分类参数。OPPO 同时请求 `AndroidMessageOppoNotifyLevel=16`（通知栏、锁屏、铃声、振动及横幅）；该级别需要 OPPO 平台授予相应权限，未获批时服务端参数不能强制显示横幅。

OPPO 仍不显示横幅时，先确认 OPPO 平台已开通对应消息分类/横幅权限、EMAS 控制台已完成 OPPO 通道配置，并在 ColorOS 的 Pandora 通知设置中允许横幅且关闭“不重要通知”。EMAS 回执日志可以区分请求已提交和厂商通道实际送达；通知渠道高重要性只表示 Android 允许打断式展示，不覆盖用户或系统关闭的设置。

1. 按 [Android 本地客户端配置说明](../android/mobile-system-push-local.md) 配置 EMAS 客户端参数、构建并安装新的 App。
2. 用 USB 连接手机，启动本地后端，并执行 `adb reverse tcp:8000 tcp:8000`，让手机 App 可以访问电脑上的 API。
3. 在手机 App 登录 Pandora。App 完成 EMAS 设备注册后，会把当前设备绑定到 Pandora 用户 ID。
4. 在 `backend` 目录执行：

   ```powershell
   .\.venv\Scripts\python.exe manage.py send_push_test --user-id <Pandora业务用户ID>
   ```

5. 检查手机通知栏，并在 Android Logcat 查看 `EMAS_PUSH` 注册日志。管理命令显示“已提交”代表 OpenAPI 接受了请求；最终是否到达还受设备通知权限、厂商通道注册和手机系统设置影响。
6. 再通过 App 创建一条真实任务通知，确认系统提醒与原有 App 通知列表同时可用。

测试命令只面向指定的启用业务用户账号，不新增公开 API。任务流程通知在数据库提交后尝试发送；推送配置缺失或服务失败不会影响站内通知。
