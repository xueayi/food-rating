FROM python:3.13-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 DATA_DIR=/app/data BACKUP_DIR=/backups
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY config config
COPY ratings ratings
COPY templates templates
COPY static static
COPY manage.py start.sh ./
RUN mkdir -p /app/data /backups /app/staticfiles && chown -R 1000:1000 /app/data /backups /app/staticfiles
USER 1000:1000
RUN SECRET_KEY=build-only INVITE_CODE=build-only python manage.py collectstatic --noinput
CMD ["sh","start.sh"]
