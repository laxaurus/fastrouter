FROM ghcr.io/berriai/litellm:main-latest

WORKDIR /app

# Copy configuration
COPY config.yaml /app/config.yaml

# Expose port
EXPOSE 4000

# Start LiteLLM proxy
CMD ["--config", "/app/config.yaml", "--port", "4000", "--host", "0.0.0.0"]
