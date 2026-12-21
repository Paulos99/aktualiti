FROM python:3.12-slim
WORKDIR /app
RUN pip install --no-cache-dir websockets==14.1
COPY server.py /app/server.py
ENV PORT=8080
EXPOSE 8080
CMD ["python", "/app/server.py"]
