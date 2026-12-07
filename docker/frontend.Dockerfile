# Development image of the frontend (see compose.yaml). Not used in production:
# releases ship a frontend built by .github/workflows/release-build.yml.
FROM node:26-slim

WORKDIR /srv/frontend
RUN chown node:node /srv/frontend
USER node

# Only the dependency manifests are copied: the code is mounted by compose.
COPY --chown=node:node frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund

EXPOSE 5173
CMD ["npx", "react-router", "dev", "--host", "0.0.0.0", "--port", "5173"]
