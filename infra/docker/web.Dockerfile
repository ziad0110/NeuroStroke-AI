FROM node:24-alpine AS build
WORKDIR /repo
COPY package*.json ./
COPY apps/web/package.json apps/web/package.json
RUN npm ci
COPY apps/web apps/web
COPY assets/anatomy/z-anatomy-brain assets/anatomy/z-anatomy-brain
COPY assets/anatomy/mni-icbm152-2009c assets/anatomy/mni-icbm152-2009c
COPY scripts/sync-anatomy-assets.mjs scripts/sync-anatomy-assets.mjs
ENV API_INTERNAL_URL=http://api:8000
RUN npm run build
FROM node:24-alpine
WORKDIR /repo
ENV NODE_ENV=production HOSTNAME=0.0.0.0 PORT=3000
COPY --from=build --chown=node:node /repo/apps/web/.next/standalone ./
COPY --from=build --chown=node:node /repo/apps/web/.next/static ./apps/web/.next/static
COPY --from=build --chown=node:node /repo/apps/web/public ./apps/web/public
USER node
CMD ["node", "apps/web/server.js"]
