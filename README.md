# LLM Router

A production-ready, commercial LLM API Router built with FastAPI, React, and LiteLLM Proxy. Supports local models (Ollama/llama.cpp) and 100+ cloud providers with unified OpenAI-compatible API.

## 🏗️ Architecture

```
┌─────────────────┐     ┌──────────────────┐     ┌─────────────────┐
│   React Portal  │────▶│  FastAPI Backend │────▶│  LiteLLM Proxy  │
│  (User Mgmt,    │     │  (Auth, Billing, │     │  (Routing,      │
│   Dashboard)    │◄────│   Key Mgmt)      │◄────│   Fallbacks,    │
└─────────────────┘     └──────────────────┘     │   Rate Limits)  │
                                                  └────────┬────────┘
                                                           │
                    ┌──────────────────────────────────────┼──────────┐
                    │                                      │          │
              ┌─────▼─────┐  ┌──────────┐  ┌──────────┐  ┌▼────────┐ │
              │  Qwen API │  │ DeepSeek │  │  Ollama  │  │llama.cpp│ │
              └───────────┘  └──────────┘  └──────────┘  └─────────┘ │
```

## 🚀 Features

- **Multi-Provider Support**: OpenAI, Anthropic, DeepSeek, Qwen, Moonshot, and 100+ more via LiteLLM
- **Local Models**: Native Ollama and llama.cpp integration for zero-cost inference
- **User Management**: Registration, authentication with JWT tokens
- **API Key Management**: Create, revoke, and manage API keys with rate limits
- **Billing & Usage**: Track costs, token usage, and request analytics
- **Rate Limiting**: Per-key rate limiting to prevent abuse
- **Budget Controls**: Monthly budget limits per API key
- **Fallbacks**: Automatic failover between providers
- **Responsive UI**: Modern React dashboard with Tailwind CSS

## 📋 Requirements

- Docker & Docker Compose
- Python 3.11+ (for local development)
- Node.js 18+ (for local development)
- 4GB+ RAM (8GB recommended with local models)

## 🛠️ Quick Start

### 1. Clone and Configure

```bash
cd llm-router

# Copy environment file
cp .env.example .env

# Edit .env with your settings
nano .env
```

### 2. Start Services

```bash
# Build and start all services
docker-compose up --build -d

# Or run in foreground for debugging
docker-compose up --build
```

### 3. Access the Application

| Service | URL | Description |
|---------|-----|-------------|
| Portal | http://localhost:3000 | React user dashboard |
| API | http://localhost:8000 | FastAPI backend |
| LiteLLM | http://localhost:4000 | LLM proxy endpoint |

### 4. Create Admin User

```bash
# Register first user via API
curl -X POST http://localhost:8000/auth/register \
  -H "Content-Type: application/json" \
  -d '{"email": "admin@example.com", "password": "admin123", "name": "Admin"}'
```

### 5. Pull Local Models (Optional)

```bash
# Pull models via Ollama
docker-compose exec ollama ollama pull llama3.2
docker-compose exec ollama ollama pull qwen2.5
docker-compose exec ollama ollama pull mistral
```

## 🔧 Configuration

### Environment Variables

| Variable | Description | Default |
|----------|-------------|---------|
| `SECRET_KEY` | JWT signing key | auto-generated |
| `LITELLM_MASTER_KEY` | LiteLLM admin key | auto-generated |
| `DATABASE_URL` | PostgreSQL connection | postgres:5432 |
| `REDIS_URL` | Redis connection | redis:6379 |
| `OPENAI_API_KEY` | OpenAI API key | - |
| `ANTHROPIC_API_KEY` | Anthropic API key | - |
| `DEEPSEEK_API_KEY` | DeepSeek API key | - |

### LiteLLM Configuration

Edit `litellm-proxy/config.yaml` to customize:

- **Models**: Add/remove providers
- **Rate Limits**: Adjust global limits
- **Budgets**: Set monthly spending caps
- **Fallbacks**: Configure provider failover

## 📖 API Usage

### Using OpenAI SDK

```python
from openai import OpenAI

client = OpenAI(
    api_key="your-api-key-from-portal",
    base_url="http://localhost:8000/v1"
)

# Use any supported model
response = client.chat.completions.create(
    model="llama3.2",  # or "gpt-4o", "claude-3-5-sonnet"
    messages=[
        {"role": "user", "content": "Hello!"}
    ]
)

print(response.choices[0].message.content)
```

### Using cURL

```bash
curl http://localhost:8000/v1/chat/completions \
  -H "Authorization: Bearer your-api-key" \
  -H "Content-Type: application/json" \
  -d '{
    "model": "qwen2.5",
    "messages": [{"role": "user", "content": "Hello!"}]
  }'
```

## 🧪 Testing

### Unit Tests

```bash
# Run backend unit tests
cd backend
pytest ../tests/unit -v
```

### Integration Tests

```bash
# Run API integration tests
pytest tests/integration -v
```

### E2E Tests

```bash
cd tests

# Install dependencies
npm install

# Install browsers
npx playwright install

# Run E2E tests
npx playwright test

# View report
npx playwright show-report
```

## 🚢 Production Deployment

### Docker Compose (Recommended)

```bash
# Production mode
docker-compose -f docker-compose.yml -f docker-compose.prod.yml up -d
```

### Kubernetes

```bash
# Deploy to k8s
kubectl apply -f k8s/
```

### Cloud Providers

#### AWS
- Use ECS or EKS for orchestration
- RDS for PostgreSQL
- ElastiCache for Redis
- Application Load Balancer for ingress

#### GCP
- GKE for Kubernetes
- Cloud SQL for PostgreSQL
- Memorystore for Redis
- Cloud Load Balancing

#### Alibaba Cloud
- ACK for Kubernetes
- RDS PostgreSQL
- ApsaraDB for Redis
- Server Load Balancer

## 📊 Monitoring

LiteLLM Proxy exposes Prometheus metrics at:
- `http://localhost:4000/metrics`

Grafana dashboard available in `monitoring/` folder.

## 🔒 Security

- All API keys are hashed with SHA-256 before storage
- JWT tokens expire after 24 hours
- Rate limiting per API key
- Budget controls prevent overspending
- CORS configured for frontend domain

## 📝 Roadmap

- [ ] Team/organization support
- [ ] Usage alerts and notifications
- [ ] Advanced analytics dashboard
- [ ] Multi-region deployment
- [ ] Webhook support
- [ ] Custom model fine-tuning UI

## 🤝 Contributing

1. Fork the repository
2. Create a feature branch (`git checkout -b feature/amazing-feature`)
3. Commit changes (`git commit -m 'Add amazing feature'`)
4. Push to branch (`git push origin feature/amazing-feature`)
5. Open a Pull Request

## 📄 License

MIT License - See [LICENSE](LICENSE) for details.

## 💬 Support

- GitHub Issues: Report bugs and request features
- Discussions: Ask questions and share ideas

---

Built with ❤️ using FastAPI, React, and LiteLLM
