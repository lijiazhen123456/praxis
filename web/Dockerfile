FROM node:22-slim AS build
WORKDIR /web
RUN npm install --global pnpm@9.15.9
COPY package.json pnpm-lock.yaml ./
RUN pnpm install --frozen-lockfile --ignore-scripts
COPY .umirc.ts tsconfig.json ./
COPY src ./src
COPY public ./public
RUN pnpm run setup && pnpm build
FROM nginxinc/nginx-unprivileged:1.28-alpine
COPY --from=build /web/dist /usr/share/nginx/html
COPY deploy/nginx.conf /etc/nginx/conf.d/default.conf
