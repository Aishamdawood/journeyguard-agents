FROM python:3.12-slim
WORKDIR /app
COPY . .
ENV PORT=8000 PYTHONUNBUFFERED=1
EXPOSE 8000
CMD ["sh", "-c", "python -m journeyguard serve --host 0.0.0.0 --port ${PORT}"]
