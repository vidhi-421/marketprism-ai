FROM python:3.12-slim
WORKDIR /srv
ENV ADAPTION_MODEL=qwen4-35b-a3b ADAPTION_ENABLED=false
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app app
USER 10001
CMD ["uvicorn","app.main:app","--host","0.0.0.0","--port","8000","--no-access-log"]
