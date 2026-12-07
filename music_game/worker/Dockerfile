# Use a small official Python base image
FROM python:3.11-slim

# Set working directory inside the container
WORKDIR /worker

# Copy dependency file first (if you have requirements.txt)
# This way Docker can cache dependency installation
COPY worker/requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

# Copy the rest of your application code
COPY enums.py worker/deezerAPI.py worker/musicBrainzAPI.py worker/textutil.py worker/worker.py ./

# Run the Python program
CMD ["python", "worker.py"]