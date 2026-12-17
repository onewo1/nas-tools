# syntax=docker/dockerfile:1
# NAStool 3.3.15 自建镜像
# 源码来源：https://github.com/vankeops/nas-tools
FROM alpine:3.17 AS Builder

ARG S6_OVERLAY_VERSION=3.1.6.2
ARG PYPI_MIRROR=https://pypi.tuna.tsinghua.edu.cn/simple
ARG GIT_BRANCH=master

# 依赖清单取自构建上下文，不再访问已于 2023 年删除的上游仓库
COPY requirements.txt package_list.txt /tmp/

# 阶段 1：系统软件包
RUN sed -i "s#dl-cdn.alpinelinux.org#mirrors.ustc.edu.cn#g" /etc/apk/repositories \
    && apk add --no-cache --virtual .build-deps \
        libffi-dev \
        gcc \
        musl-dev \
        libxml2-dev \
        libxslt-dev \
    && apk add --no-cache \
        xz \
        unzip \
        netcat-openbsd \
        $(grep -v '^s6-overlay' /tmp/package_list.txt | xargs) \
    && ln -sf /usr/bin/python3 /usr/bin/python

# 阶段 2：rclone
RUN set -eux; curl -fsSL https://rclone.org/install.sh | bash

# 阶段 3：minio 客户端 mc（MinIO 已停止在 dl.min.io 分发二进制，失败则跳过，仅影响 minio 传输模式）
RUN set -eux; \
    ARCH=$(uname -m | sed -e 's/x86_64/amd64/' -e 's/aarch64/arm64/'); \
    if curl -fsSL "https://dl.min.io/client/mc/release/linux-${ARCH}/mc" -o /usr/bin/mc; then \
        chmod +x /usr/bin/mc; \
        echo "mc 安装成功"; \
    else \
        echo "WARN: mc 下载失败，已跳过（minio 传输模式将不可用）"; \
        rm -f /usr/bin/mc; \
    fi

# 阶段 4：s6-overlay（官方 release，按架构下载）
RUN set -eux; \
    curl -fsSL -o /tmp/s6-noarch.tar.xz "https://github.com/just-containers/s6-overlay/releases/download/v${S6_OVERLAY_VERSION}/s6-overlay-noarch.tar.xz"; \
    curl -fsSL -o /tmp/s6-arch.tar.xz "https://github.com/just-containers/s6-overlay/releases/download/v${S6_OVERLAY_VERSION}/s6-overlay-$(uname -m).tar.xz"; \
    tar -C / -Jxpf /tmp/s6-noarch.tar.xz; \
    tar -C / -Jxpf /tmp/s6-arch.tar.xz

# 阶段 5：pip 基础工具（锁定到与 requirements 同期版本，新版 setuptools 会编译不过老包）
RUN set -eux; \
    pip install --no-cache-dir "pip==23.0.1" "setuptools==67.6.1" "wheel==0.38.4" -i ${PYPI_MIRROR}; \
    pip install --no-cache-dir "cython==0.29.36" -i ${PYPI_MIRROR}

# 阶段 6：主程序依赖
RUN set -eux; pip install --no-cache-dir -r /tmp/requirements.txt -i ${PYPI_MIRROR}

# 阶段 7：feapder（原 third_party 子模块，其余同名包已进 requirements.txt）
RUN set -eux; pip install --no-cache-dir --no-deps -i ${PYPI_MIRROR} feapder

# 阶段 8：清理编译依赖
RUN set -eux; apk del --purge .build-deps; rm -rf /tmp/* /root/.cache /var/cache/apk/*

COPY --chmod=755 docker/rootfs /

FROM scratch AS APP
ARG GIT_BRANCH=master
COPY --from=Builder / /
ENV S6_SERVICES_GRACETIME=30000 \
    S6_KILL_GRACETIME=60000 \
    S6_CMD_WAIT_FOR_SERVICES_MAXTIME=0 \
    S6_SYNC_DISKS=1 \
    HOME="/nt" \
    NT_HOME="/nt" \
    TERM="xterm" \
    PATH=${PATH}:/usr/lib/chromium \
    LANG="C.UTF-8" \
    TZ="Asia/Shanghai" \
    NASTOOL_CONFIG="/config/config.yaml" \
    NASTOOL_AUTO_UPDATE=false \
    NASTOOL_CN_UPDATE=true \
    NASTOOL_VERSION=${GIT_BRANCH} \
    PS1="\u@\h:\w \$ " \
    REPO_URL="https://github.com/vankeops/nas-tools.git" \
    PYPI_MIRROR="https://pypi.tuna.tsinghua.edu.cn/simple" \
    ALPINE_MIRROR="mirrors.ustc.edu.cn" \
    PUID=0 \
    PGID=0 \
    UMASK=000 \
    WORKDIR="/nas-tools"
WORKDIR ${WORKDIR}
# 缓存破坏点：git clone 层必须随每次提交重建，否则会复用构建缓存里的旧源码
ARG CACHEBUST=0
RUN echo "build: ${CACHEBUST}" \
    && mkdir ${HOME} \
    && addgroup -S nt -g 911 \
    && adduser -S nt -G nt -h ${HOME} -s /bin/bash -u 911 \
    && python_ver=$(python3 -V | awk '{print $2}') \
    && echo "${WORKDIR}/" > /usr/lib/python${python_ver%.*}/site-packages/nas-tools.pth \
    && echo 'fs.inotify.max_user_watches=5242880' >> /etc/sysctl.conf \
    && echo 'fs.inotify.max_user_instances=5242880' >> /etc/sysctl.conf \
    && echo "nt ALL=(ALL) NOPASSWD: ALL" >> /etc/sudoers \
    && git config --global pull.ff only \
    && git clone -b ${GIT_BRANCH} ${REPO_URL} ${WORKDIR} --depth=1 \
    && git config --global --add safe.directory ${WORKDIR} \
    && chmod +x /nas-tools/docker/entrypoint.sh
EXPOSE 3000
VOLUME ["/config"]
ENTRYPOINT [ "/init" ]
