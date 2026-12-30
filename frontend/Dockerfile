# ── Dev stage (used by Docker Compose: target: dev) ───────────────────────────
FROM node:20-slim AS dev

WORKDIR /app

# Pre-create runtime dirs owned by node so volumes inherit the right owner
RUN mkdir -p /app/.next /app/node_modules && chown -R node:node /app

USER node

# Copy package manifests and install dependencies as node
COPY --chown=node:node package.json package-lock.json ./
RUN npm ci

# Source is bind-mounted from host at runtime for HMR.
# node_modules are kept in a named volume so host bind-mount does not shadow them.

EXPOSE 3000

CMD ["npm", "run", "dev"]

# ── Build stage ───────────────────────────────────────────────────────────────
FROM dev AS build

COPY --chown=node:node . .

# Baked into the JavaScript at build time
ARG NEXT_PUBLIC_API_URL=http://localhost:8080
ENV NEXT_PUBLIC_API_URL=$NEXT_PUBLIC_API_URL
ENV NEXT_TELEMETRY_DISABLED=1

RUN npm run build && npm prune --omit=dev

# ── Production stage ──────────────────────────────────────────────────────────
FROM node:20-slim AS prod

WORKDIR /app
ENV NODE_ENV=production
ENV NEXT_TELEMETRY_DISABLED=1

COPY --from=build --chown=node:node /app /app

USER node
EXPOSE 3000

CMD ["npm", "run", "start"]