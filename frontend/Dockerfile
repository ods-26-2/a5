# Frontend do A5: compila o Vite e serve o dist pelo nginx, com /api
# encaminhado para o backend (mesmo esquema do proxy de desenvolvimento).
FROM node:20-bookworm-slim AS build

WORKDIR /app

COPY package.json package-lock.json ./
RUN npm ci

COPY . .
RUN npm run build

FROM nginx:1.27-alpine

# Modelo: ao subir, o nginx troca ${A5_...} pelo valor do ambiente e grava em conf.d/default.conf.
COPY nginx.conf.template /etc/nginx/templates/default.conf.template
ENV A5_S4_MIDIA_URL=http://34.46.113.131:18084 \
    NGINX_ENVSUBST_FILTER=^A5_
COPY --from=build /app/dist /usr/share/nginx/html

EXPOSE 80
