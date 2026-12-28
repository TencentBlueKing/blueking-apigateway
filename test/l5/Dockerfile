FROM node:24.15.0-bookworm

RUN npm install -g --ignore-scripts --no-audit --no-fund @usebruno/cli@3.4.2

WORKDIR /app
COPY cases /app/cases
COPY l5/run.sh /app/l5/run.sh
COPY l5/fixtures /app/l5/fixtures

CMD ["bash", "/app/l5/run.sh", "e2e"]
