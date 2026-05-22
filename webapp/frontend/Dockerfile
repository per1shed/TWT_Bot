FROM node:20-alpine AS build

WORKDIR /app

COPY webapp/frontend/package.json webapp/frontend/package-lock.json* ./
RUN npm ci --ignore-scripts 2>/dev/null || npm install

COPY webapp/frontend/ .

ARG REACT_APP_API_URL
ARG REACT_APP_WEBAPP_DOMAIN
ENV REACT_APP_API_URL=${REACT_APP_API_URL}
ENV REACT_APP_WEBAPP_DOMAIN=${REACT_APP_WEBAPP_DOMAIN}

RUN npm run build

FROM nginx:1.27-alpine

RUN apk add --no-cache gettext

COPY webapp/frontend/nginx.conf.template /etc/nginx/templates/default.conf.template
COPY webapp/frontend/docker-entrypoint.sh /docker-entrypoint.sh
RUN chmod +x /docker-entrypoint.sh
COPY --from=build /app/build /usr/share/nginx/html

EXPOSE 80

ENTRYPOINT ["/docker-entrypoint.sh"]
