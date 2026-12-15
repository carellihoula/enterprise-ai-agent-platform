# Frontend image published for self-hosted deployments.
# The API is reached on the same origin (/api/v1, routed by the reverse proxy), so one image
# works on any domain without rebuilding. Override NEXT_PUBLIC_API_URL only for a split setup.
# Built from the repository root (docker build -f frontend/Dockerfile .) so the documentation
# pages under /docs are generated from the docs/ folder.

FROM node:20-alpine AS deps
WORKDIR /app
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci

FROM node:20-alpine AS build
WORKDIR /app
ARG NEXT_PUBLIC_API_URL=/api/v1
# [Version] Set by the release workflow from the Git tag; next.config.ts falls back to package.json
ARG APP_VERSION
ENV APP_VERSION=$APP_VERSION
ENV NEXT_PUBLIC_API_URL=$NEXT_PUBLIC_API_URL
ENV NEXT_TELEMETRY_DISABLED=1
COPY --from=deps /app/node_modules ./node_modules
COPY frontend/ ./
# [Docs Site] Read at build time from ../docs, next to the app as in the repository
COPY docs/ /docs/
RUN npm run build

FROM node:20-alpine AS runtime
WORKDIR /app
ENV NODE_ENV=production
ENV NEXT_TELEMETRY_DISABLED=1
ENV PORT=3000
ENV HOSTNAME=0.0.0.0
COPY --from=build /app/public ./public
COPY --from=build /app/.next/standalone ./
COPY --from=build /app/.next/static ./.next/static
USER node
EXPOSE 3000
CMD ["node", "server.js"]
