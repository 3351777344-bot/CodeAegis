# CodeAegis Cloud Execution API v1

该协议用于连接 CodeAegis 与团队自建的云 Docker Worker。模型供应商只负责生成
Tool Call；CodeAegis Harness 完成审批后，`CloudExecutionBackend` 才会提交任务。

## 安全约束

- 远端地址必须使用 HTTPS；仅 `localhost` 允许 HTTP；
- 远端服务必须验证 `Authorization: Bearer <token>`；
- 客户端不会上传 `.env`、私钥、证书、Git、虚拟环境或 `.codeaegis`；
- 客户端跳过所有符号链接，并对源码总大小设置上限；
- Worker 必须验证归档 SHA-256、Base64 和解压路径；
- Worker 必须在一次性 Docker 容器中执行，不能直接在 API 进程运行命令；
- Worker 必须自行强制超时、断网、非 root、资源限制和任务清理，不能只信任客户端参数。

## `POST /jobs`

请求：

```json
{
  "api_version": "v1",
  "command": "python -m pytest -q",
  "timeout_seconds": 30,
  "workspace": {
    "format": "tar.gz",
    "content_base64": "...",
    "sha256": "...",
    "file_count": 42,
    "source_bytes": 8192
  }
}
```

响应可以直接完成，也可以进入异步队列：

```json
{
  "job_id": "job_01...",
  "status": "queued"
}
```

## `GET /jobs/{job_id}`

运行中：

```json
{"job_id": "job_01...", "status": "running"}
```

完成：

```json
{
  "job_id": "job_01...",
  "status": "completed",
  "exit_code": 0,
  "stdout": "32 passed",
  "stderr": "",
  "duration_seconds": 2.41,
  "timed_out": false
}
```

终态为 `completed`、`failed` 或 `cancelled`。

## `DELETE /jobs/{job_id}`

请求取消指定任务。服务端返回：

```json
{"job_id": "job_01...", "status": "cancelled"}
```

客户端超时后会 best-effort 调用该接口；Worker 仍必须拥有独立的容器超时和回收机制。

## 参考 Worker

仓库提供基于 Python 标准库 HTTP Server 和 `DockerExecutionBackend` 的参考实现：

```powershell
$env:CODEAEGIS_WORKER_TOKEN="replace-with-long-random-token"
$env:CODEAEGIS_WORKER_HOST="127.0.0.1"
$env:CODEAEGIS_WORKER_PORT="8765"
codeaegis-cloud-worker
```

本机联调可以设置：

```env
EXECUTION_BACKEND=cloud
CLOUD_EXECUTION_URL=http://127.0.0.1:8765
CLOUD_EXECUTION_TOKEN=replace-with-long-random-token
```

远程部署必须将 Worker 放在 HTTPS 反向代理/API Gateway 后，并限制来源 IP。
参考 Worker 使用内存任务表，适合单机教学演示；生产或多租户环境应替换为持久化队列，
并为每个租户提供独立凭据、配额和 Worker 池。
