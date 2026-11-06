# Frontend do A5: compila o Vite e serve o dist pelo nginx, com /api
# encaminhado para o backend (mesmo esquema do proxy de desenvolvimento).
FROM node:20-bookworm-slim AS build

WORKDIR /app

COPY package.json package-lock.json ./
RUN npm ci

COPY . .
RUN npm run build

FROM nginx:1.27-alpine

COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/dist /usr/share/nginx/html

EXPOSE 80
