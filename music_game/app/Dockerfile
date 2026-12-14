# Use a small official Python base image
FROM python:3.11-slim

# Set working directory inside the container
WORKDIR /app

# Copy dependency file first (if you have requirements.txt)
# This way Docker can cache dependency installation
COPY app/requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

# Copy the rest of your application code
COPY api/api.py api/openapi.yaml enums.py app/app.py questions.json ./

# Expose a port (adjust if your server binds a different one)
EXPOSE 5000

# Run the Python program
CMD ["python", "app.py"]