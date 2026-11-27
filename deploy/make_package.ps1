# 生成可上传到云托管的代码包：
#   build\deploy\      —— 控制台“上传文件夹”就选它
#   build\deploy.zip   —— 也可以上传这个 zip
#
# 只拷贝运行必需的文件。.env、.venv、data\raw 一律不进包：
# 密钥走云托管控制台的环境变量，原始报告云端用不上。
#
# 用法（在项目根目录）：
#   powershell -ExecutionPolicy Bypass -File deploy\make_package.ps1

$ErrorActionPreference = "Stop"

$root = Split-Path -Parent $PSScriptRoot
$buildRoot = Join-Path $root "build"
$stage = Join-Path $buildRoot "deploy"
$zip = Join-Path $buildRoot "deploy.zip"

if (Test-Path $buildRoot) { Remove-Item $buildRoot -Recurse -Force }
New-Item -ItemType Directory -Path $stage -Force | Out-Null
foreach ($d in @("rag", "app", "deploy", "data")) {
    New-Item -ItemType Directory -Path (Join-Path $stage $d) -Force | Out-Null
}

Copy-Item (Join-Path $root "Dockerfile") $stage
Copy-Item (Join-Path $root "requirements.txt") $stage

# Streamlit 上传上限配置，Dockerfile 会把它拷进镜像
New-Item -ItemType Directory -Path (Join-Path $stage ".streamlit") -Force | Out-Null
Copy-Item (Join-Path $root ".streamlit\config.toml") (Join-Path $stage ".streamlit")

# 运行链路：rag 核心 + app 服务层（tests 不进去）
Copy-Item (Join-Path $root "rag\*.py") (Join-Path $stage "rag")
Copy-Item (Join-Path $root "app\*.py") (Join-Path $stage "app")
Copy-Item (Join-Path $root "deploy\serve.py") (Join-Path $stage "deploy")

# 向量库：带上它，云端启动就不用再花 token 重建索引
Copy-Item (Join-Path $root "data\vector_db") (Join-Path $stage "data") -Recurse

Compress-Archive -Path (Join-Path $stage "*") -DestinationPath $zip -Force

$mb = [math]::Round((Get-Item $zip).Length / 1MB, 1)
Write-Host "打包完成：$zip（$mb MB）"
Write-Host "上传文件夹：$stage"