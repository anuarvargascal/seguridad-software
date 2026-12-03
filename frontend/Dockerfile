# Etapa 1: construcción de la SPA
FROM node:24-alpine AS construccion
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY . .
RUN npm run build

# Etapa 2: nginx sin privilegios
FROM nginx:1.30-alpine
COPY nginx-main.conf /etc/nginx/nginx.conf
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=construccion /app/dist /usr/share/nginx/html

# UID/GID 101 = usuario nginx de la imagen oficial. No se usa root en runtime.
RUN chown -R 101:101 /usr/share/nginx/html /etc/nginx/conf.d \
    && chmod -R a-w /usr/share/nginx/html

USER 101:101
EXPOSE 8080
