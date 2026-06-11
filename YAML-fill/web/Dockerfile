FROM nginx:1.27-alpine

# The official nginx image automatically runs envsubst on every *.template
# file placed in /etc/nginx/templates/ and writes the result to
# /etc/nginx/conf.d/ before nginx starts.
#
# BACKEND_HOST — set to "backend" (Docker Compose) or "localhost" (ECS Fargate).
# BACKEND_PORT — FastAPI port (default 8000).
ENV BACKEND_HOST=localhost \
    BACKEND_PORT=8000

COPY nginx.conf.template /etc/nginx/templates/default.conf.template
COPY index.html style.css app.js /usr/share/nginx/html/

EXPOSE 80

HEALTHCHECK --interval=10s --timeout=5s --start-period=5s --retries=3 \
  CMD wget -qO- http://localhost/health || exit 1

CMD ["nginx", "-g", "daemon off;"]
