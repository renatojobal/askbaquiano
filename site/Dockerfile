# Landing page for askbaquiano.renatojobal.com: one static file behind nginx.
FROM nginx:1.30-alpine
# TLS ends at the proxy: keep redirects relative so they never downgrade to http://
RUN printf 'server {\n  listen 80;\n  absolute_redirect off;\n  root /usr/share/nginx/html;\n  location / { try_files $uri $uri/ =404; }\n}\n' > /etc/nginx/conf.d/default.conf
COPY index.html /usr/share/nginx/html/index.html
