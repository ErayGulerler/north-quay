FROM node:22-bookworm-slim AS ui
WORKDIR /src
COPY package.json tsconfig.json ./
RUN npm install --no-audit --no-fund
COPY frontend frontend
COPY web web
RUN npm run build
FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && useradd --create-home quay
COPY --chown=quay:quay . .
COPY --from=ui /src/web/boot.js web/boot.js
RUN install -d -o quay -g quay /app/reports /app/runtime /app/evaluation/corpus /app/evaluation/labels
USER quay
EXPOSE 8765
CMD ["uvicorn","app:app","--host","0.0.0.0","--port","8765"]

