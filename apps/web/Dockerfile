FROM node:24-alpine AS build
WORKDIR /web
COPY package.json package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY . .
# Only needed when sign-in is on another address, such as a Supabase project.
ARG VITE_AUTH_URL
ARG VITE_AUTH_KEY
RUN npm run build

FROM nginxinc/nginx-unprivileged:1.29-alpine
# Where nginx sends /api/ and /auth/v1/. AUTH_ORIGIN is the extra address the
# browser may call when sign-in is hosted elsewhere.
ENV API_UPSTREAM=http://api:8000 \
    AUTH_UPSTREAM=http://auth:9999 \
    AUTH_ORIGIN= \
    WEB_ORIGIN= \
    PORT=8080 \
    ACCESS_LOG=/var/log/nginx/access.log \
    TRUSTED_PROXIES=127.0.0.1 \
    REAL_IP_HEADER=X-Real-IP \
    STRICT_TRANSPORT_SECURITY= \
    NGINX_ENTRYPOINT_LOCAL_RESOLVERS=1
COPY nginx.conf.template /etc/nginx/templates/default.conf.template
COPY --from=build /web/dist /usr/share/nginx/html
EXPOSE 8080
