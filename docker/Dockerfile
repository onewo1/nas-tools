# syntax=docker/dockerfile:1
# NAStool 3.2.2 自建镜像
# 源码来源：https://github.com/onewo1/nas-tools  (master)
FROM alpine:3.17 AS Builder

ARG S6_OVERLAY_VERSION=3.1.6.2
ARG PYPI_MIRROR=https://pypi.tuna.tsinghua.edu.cn/simple
ARG GIT_BRANCH=master

# 依赖清单取自构建上下文，不再访问已于 2023 年删除的上游仓库
COPY requirements.txt package_list.txt /tmp/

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
        $(grep -v '^s6-overlay' /tmp/package_list.txt | tr '\n' ' ') \
    && ln -sf /usr/bin/python3 /usr/bin/python \
    && curl -fsSL https://rclone.org/install.sh | bash \
    && ARCH=$(uname -m | sed -e 's/x86_64/amd64/' -e 's/aarch64/arm64/') \
    && curl -fsSL "https://dl.min.io/client/mc/release/linux-${ARCH}/mc" --create-dirs -o /usr/bin/mc \
    && chmod +x /usr/bin/mc \
    && curl -fsSL -o /tmp/s6-overlay-noarch.tar.xz "https://github.com/just-containers/s6-overlay/releases/download/v${S6_OVERLAY_VERSION}/s6-overlay-noarch.tar.xz" \
    && curl -fsSL -o /tmp/s6-overlay-arch.tar.xz "https://github.com/just-containers/s6-overlay/releases/download/v${S6_OVERLAY_VERSION}/s6-overlay-$(uname -m).tar.xz" \
    && tar -C / -Jxpf /tmp/s6-overlay-noarch.tar.xz \
    && tar -C / -Jxpf /tmp/s6-overlay-arch.tar.xz \
    && pip install --upgrade pip setuptools wheel -i ${PYPI_MIRROR} \
    && pip install cython -i ${PYPI_MIRROR} \
    && pip install -r /tmp/requirements.txt -i ${PYPI_MIRROR} \
    && pip install --no-deps -i ${PYPI_MIRROR} \
        feapder \
        qbittorrent-api \
        anitopy \
        plexapi \
        transmission-rpc \
        slack-bolt \
    && apk del --purge .build-deps \
    && rm -rf /tmp/* /root/.cache /var/cache/apk/*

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
    REPO_URL="https://github.com/onewo1/nas-tools.git" \
    PYPI_MIRROR="https://pypi.tuna.tsinghua.edu.cn/simple" \
    ALPINE_MIRROR="mirrors.ustc.edu.cn" \
    PUID=0 \
    PGID=0 \
    UMASK=000 \
    WORKDIR="/nas-tools"
WORKDIR ${WORKDIR}
RUN mkdir ${HOME} \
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
