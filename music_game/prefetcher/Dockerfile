# Use a small official Python base image
FROM python:3.11-slim

# Set working directory inside the container
WORKDIR /prefetcher

# Copy dependency file first (if you have requirements.txt)
# This way Docker can cache dependency installation
COPY prefetcher/requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

# Copy the rest of your application code
COPY enums.py questions.json worker/deezerAPI.py worker/spotifyAPI.py worker/textutil.py prefetcher/prefetcher.py ./

# Run the Python program
CMD ["python", "prefetcher.py"]