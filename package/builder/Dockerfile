FROM python:3.10.10-bullseye AS Builder

# buildx 会自动注入目标架构
ARG TARGETARCH

ENV NASTOOL_CONFIG=/nas-tools/config/config.yaml
ENV py_site_packages=/usr/local/lib/python3.10/site-packages

RUN python -m pip install --upgrade pip
# setuptools 81+ 移除了 pkg_resources，PyInstaller 5.7.0 启动即崩，必须锁到 67.x
RUN pip install "setuptools==67.6.1" wheel "cython==0.29.36" pyinstaller==5.7.0

WORKDIR /nas-tools

# 先装依赖，利用层缓存
COPY requirements.txt ./
COPY third_party.txt ./
# fast-bencode 1.1.3 的 setup.py 与新版 setuptools 不兼容，关掉构建隔离单独装
RUN pip install --no-build-isolation "fast-bencode==1.1.3" && \
    pip install -r requirements.txt && \
    pip install pyparsing && \
    for p in feapder qbittorrent-api anitopy plexapi transmission-rpc slack-bolt; do \
        pip install --no-deps "$p"; \
    done

# 源码直接取自 build context，不再 clone 上游仓库
COPY . .

# 只保留目标架构的扩展模块，PyInstaller 会在分析阶段对不匹配的 .so 崩溃
RUN rm -f web/backend/user.cp310-win_amd64.pyd web/backend/user.cpython-310-darwin.so && \
    if [ "$TARGETARCH" = "arm64" ]; then \
        rm -f web/backend/user.cpython-310-x86_64-linux-gnu.so; \
    else \
        rm -f web/backend/user.cpython-310-aarch64-linux-gnu.so; \
    fi && \
    ls -l web/backend/

RUN cp ./package/rely/hook-cn2an.py ${py_site_packages}/PyInstaller/hooks/ && \
    cp ./package/rely/hook-zhconv.py ${py_site_packages}/PyInstaller/hooks/ && \
    cp ./package/rely/hook-iso639.py ${py_site_packages}/PyInstaller/hooks/ && \
    cp ./third_party.txt ./package/ && \
    mkdir -p ${py_site_packages}/setuptools/_vendor/pyparsing/diagram/ && \
    cp ./package/rely/template.jinja2 ${py_site_packages}/setuptools/_vendor/pyparsing/diagram/ && \
    cp -r ./web/. ${py_site_packages}/web/ && \
    cp -r ./config/. ${py_site_packages}/config/ && \
    cp -r ./scripts/. ${py_site_packages}/scripts/

WORKDIR /nas-tools/package
RUN pyinstaller --noconfirm --clean nas-tools.spec
RUN ls -al /nas-tools/package/dist/

WORKDIR /rootfs
RUN cp /nas-tools/package/dist/nas-tools .

FROM scratch

COPY --from=Builder /rootfs/nas-tools /nas-tools
