FROM python:3.11-slim

WORKDIR /app

# Install dependencies first (cached layer)
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy application code
COPY . .

# Streamlit listens on 8501 (matches .streamlit/config.toml)
EXPOSE 8501

# Ensure data directory exists for SQLite
RUN mkdir -p data/samples

ENTRYPOINT ["python", "-m", "streamlit", "run", "app.py", "--server.address=0.0.0.0"]
