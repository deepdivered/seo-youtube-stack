FROM python:3.13-slim
RUN pip install --no-cache-dir fastapi "uvicorn[standard]" "psycopg[binary]" cryptography itsdangerous python-multipart \
    psycopg2-binary trendspyg
WORKDIR /app
COPY app.py status.py keyhelp.py sitesjson.py dashboard.py automations.py insights.py theme.py growth.py setup.py pwa.py mflux.py serpbear.py gauth.py main.py ./
USER 1000
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "3017"]
