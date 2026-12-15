FROM python:3.10.10-alpine AS Builder

ARG TARGETARCH

ENV NASTOOL_CONFIG=/nas-tools/config/config.yaml
ENV py_site_packages=/usr/local/lib/python3.10/site-packages

RUN apk add --no-cache build-base git libxslt-dev libxml2-dev musl-dev gcc libffi-dev
RUN pip install --upgrade pip setuptools
RUN pip install wheel cython pyinstaller==5.7.0

WORKDIR /nas-tools

COPY requirements.txt ./
COPY third_party.txt ./
RUN pip install -r requirements.txt && \
    pip install pyparsing && \
    for p in feapder qbittorrent-api anitopy plexapi transmission-rpc slack-bolt; do \
        pip install --no-deps "$p"; \
    done

# 源码直接取自 build context，不再 clone 上游仓库
COPY . .

# web/backend/user.*.so 全部是 glibc/macOS/Windows 产物，musl 下无法加载，必须全部移除
RUN rm -f web/backend/user.cp310-win_amd64.pyd \
          web/backend/user.cpython-310-darwin.so \
          web/backend/user.cpython-310-x86_64-linux-gnu.so \
          web/backend/user.cpython-310-aarch64-linux-gnu.so && \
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
