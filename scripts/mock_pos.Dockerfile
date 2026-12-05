FROM python:3.11-slim
WORKDIR /app
COPY scripts/mock_pos.py /app/mock_pos.py
USER nobody
CMD ["python", "-u", "mock_pos.py", "--host", "0.0.0.0", "--port", "8080", "--data", "/data/transactions.json"]
