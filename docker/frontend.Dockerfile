# ---- Stage 1: 前端构建 ----
FROM node:22-alpine AS build
WORKDIR /app

# 先拷 lock 独立安装层：改源码不重装依赖。
# 用 npm install 而非 npm ci：lock 由不同 npm 大版本在不同平台生成时，
# 平台可选依赖（如 rolldown 的 wasm 回退链）物化差异会导致 ci 严格校验误报；
# install 仍按 lock 锁定版本，仅对跨平台可选依赖容错。
COPY frontend/package.json frontend/package-lock.json ./
RUN npm install --no-audit --no-fund

COPY frontend/ .
# 社区模式：VITE_MODULES=editor,ai（.env.community），产物输出 frontend/dist/
RUN npm run build:community

# ---- Stage 2: nginx 服务 ----
FROM nginx:alpine
COPY docker/nginx-community.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/dist /usr/share/nginx/html
EXPOSE 80
