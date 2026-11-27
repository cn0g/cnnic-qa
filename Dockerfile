# 云托管用这个文件构建镜像；本机没有 Docker 也没关系，控制台上传代码包后云端构建。
FROM python:3.12-slim

WORKDIR /app

# PYTHONUNBUFFERED：日志立刻输出，云托管日志里才看得见
# ANONYMIZED_TELEMETRY：关掉 Chroma 的匿名统计，少一次外网请求
ENV PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    ANONYMIZED_TELEMETRY=False

# 用阿里云镜像：清华镜像对部分包返回 403（防盗链），云端构建会直接失败
COPY requirements.txt .
RUN pip install -i https://mirrors.aliyun.com/pypi/simple/ -r requirements.txt

# 只拷运行需要的代码
COPY rag/ ./rag/
COPY app/ ./app/
COPY deploy/serve.py ./deploy/serve.py

# Streamlit 上传上限（20MB）跟着镜像走，和 app.py 里的检查一致
COPY .streamlit/ ./.streamlit/

# 向量库跟着镜像走：索引已经建好，启动不用重新向量化
COPY data/vector_db/ ./data/vector_db/

# 历史和日志写到这个目录
RUN mkdir -p data/local

# 云托管只放行一个端口：网页的 8501；API 的 8000 只在容器内部用
EXPOSE 8501
CMD ["python", "deploy/serve.py"]