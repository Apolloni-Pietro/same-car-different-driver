# syntax=docker/dockerfile:1

# ── Stage 1: build the static Vite bundle ───────────────────────────────────
# public/data/ (all ~92 MB of qualifying telemetry JSON) is copied verbatim by
# Vite into dist/, so every byte the dashboard needs is baked into the image.
FROM node:22-alpine AS build
WORKDIR /app
COPY package*.json ./
RUN npm ci
COPY . .
RUN npm run build

# ── Stage 2: serve the bundle with nginx ────────────────────────────────────
FROM nginx:1.27-alpine AS serve
COPY --from=build /app/dist /usr/share/nginx/html
COPY nginx.conf /etc/nginx/conf.d/default.conf
EXPOSE 80
