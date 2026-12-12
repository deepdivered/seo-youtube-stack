FROM python:3.13-slim
RUN pip install --no-cache-dir fastapi "uvicorn[standard]" "psycopg[binary]" cryptography itsdangerous python-multipart
WORKDIR /app
COPY app.py status.py keyhelp.py sitesjson.py dashboard.py main.py ./
RUN sed -i 's/("tools", "Tools")\]/("status", "Status"), ("tools", "Tools")]/' app.py \
 && sed -i 's/h = req.url.hostname/h = "hal9000-admin.YOUR-TAILNET.ts.net"/' app.py \
 && sed -i 's#http://%s:%d">%s#https://%s:%d">%s#' app.py \
 && grep -c 'ts.net' app.py && grep -c 'https://%s:%d' app.py
USER 1000
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "3017"]
