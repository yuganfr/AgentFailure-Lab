# AgentFailure Lab - Deployment Guide

This guide covers deploying the AgentFailure Lab framework for **development and testing**.

> **Note**: Production deployment instructions (AWS, Azure, GCP, Kubernetes, PostgreSQL) are **documented but not validated**. They are provided as reference templates only. The framework has only been tested with SQLite in Docker containers running in mock mode.

---

## Quick Start (Development)

### Option 1: Direct Python (Recommended)

```bash
# 1. Clone and enter directory
git clone https://github.com/YOUR_USERNAME/agentfailure-lab.git
cd agentfailure-lab

# 2. Install dependencies
pip install -r requirements.txt

# 3. Configure environment (uses mock mode by default)
cp .env.example .env
# Edit .env if needed

# 4. Run tests to verify
python -m pytest tests/integration/test_experiment_integration.py -v

# 5. Run demo experiment
python scripts/run_demo.py

# 6. Start dashboard
streamlit run app/dashboard/main.py
# Open http://localhost:8501
```

### Option 2: Using Makefile

```bash
# Install dependencies
make install

# Run tests
make test

# Run demo
make demo

# Start dashboard
make dashboard
```

---

## Docker Deployment (Tested)

### Prerequisites
- Docker 20.10+
- Docker Compose 2.0+

### Quick Deploy (Dashboard Only)

```bash
# Build and start dashboard
docker-compose up -d --build

# Access dashboard at http://localhost:8501
```

### Deploy with Demo Experiment

```bash
# Deploy and run demo experiment
docker-compose --profile runner up -d --build
docker-compose run --rm runner python scripts/run_demo.py
```

### Deploy with Database Viewer

```bash
# Deploy with SQLite web viewer
docker-compose --profile tools up -d --build

# Dashboard: http://localhost:8501
# DB Viewer: http://localhost:8080
```

### Using Deploy Scripts

**Linux/macOS:**
```bash
# Make executable
chmod +x scripts/deploy.sh

# Deploy development
./scripts/deploy.sh

# Deploy and run demo
./scripts/deploy.sh -d

# Deploy with tools
./scripts/deploy.sh -p tools

# View logs
./scripts/deploy.sh --logs

# Stop
./scripts/deploy.sh --stop

# Clean up everything
./scripts/deploy.sh --clean
```

**Windows:**
```cmd
REM Deploy development
scripts\deploy.bat

REM Deploy and run demo
scripts\deploy.bat -d

REM Deploy with tools
scripts\deploy.bat -p tools
```

---

## Production Deployment (Untested - Reference Only)

The following configurations are **documented as templates** but have **not been tested** in production. They require:

- Real NVIDIA NIM API credentials
- PostgreSQL database (SQLite is development-only)
- Validated rate limiting under real load
- TLS/SSL termination (reverse proxy)
- Security hardening

### Template: Production Docker Compose

Create `docker-compose.prod.yml`:

```yaml
version: '3.8'

services:
  dashboard:
    build:
      context: .
      dockerfile: Dockerfile
    container_name: agentfailure-dashboard-prod
    ports:
      - "8501:8501"
    environment:
      - MOCK_MODE=false
      - LOG_LEVEL=INFO
      - DATABASE_URL=postgresql://user:pass@db:5432/agentfailure
    volumes:
      - agentfailure_data:/app/experiments
      - agentfailure_results:/app/results
      - ./.env:/app/.env:ro
    restart: always
    deploy:
      resources:
        limits:
          cpus: '2'
          memory: 4G
        reservations:
          cpus: '1'
          memory: 2G
    healthcheck:
      test: ["CMD", "curl", "-f", "http://localhost:8501/_stcore/health"]
      interval: 30s
      timeout: 10s
      retries: 3
      start_period: 30s

  # PostgreSQL for production (UNTESTED)
  db:
    image: postgres:15-alpine
    container_name: agentfailure-db
    environment:
      - POSTGRES_DB=agentfailure
      - POSTGRES_USER=agentfailure
      - POSTGRES_PASSWORD=${DB_PASSWORD}
    volumes:
      - postgres_data:/var/lib/postgresql/data
    restart: always
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U agentfailure"]
      interval: 10s
      timeout: 5s
      retries: 5

volumes:
  agentfailure_data:
  agentfailure_results:
  postgres_data:

networks:
  default:
    name: agentfailure-prod-network
```

### Template: Cloud Deployments (Reference Only)

#### AWS ECS/Fargate
```bash
# 1. Create ECR repository
aws ecr create-repository --repository-name agentfailure-lab

# 2. Build and push
docker build -t agentfailure-lab .
docker tag agentfailure-lab:latest <account>.dkr.ecr.<region>.amazonaws.com/agentfailure-lab:latest
docker push <account>.dkr.ecr.<region>.amazonaws.com/agentfailure-lab:latest

# 3. Create ECS task definition and service (use AWS Console or CDK)
```

#### Google Cloud Run
```bash
# 1. Build and push to Artifact Registry
gcloud builds submit --tag <region>-docker.pkg.dev/<project>/<repo>/agentfailure-lab

# 2. Deploy to Cloud Run
gcloud run deploy agentfailure-lab \
  --image <region>-docker.pkg.dev/<project>/<repo>/agentfailure-lab \
  --platform managed \
  --region <region> \
  --allow-unauthenticated \
  --port 8501 \
  --memory 4Gi \
  --cpu 2 \
  --set-env-vars MOCK_MODE=false
```

#### Azure Container Instances
```bash
# 1. Build and push to ACR
az acr build --registry <registry> --image agentfailure-lab .

# 2. Deploy
az container create \
  --resource-group <rg> \
  --name agentfailure-lab \
  --image <registry>.azurecr.io/agentfailure-lab:latest \
  --ports 8501 \
  --cpu 2 \
  --memory 4 \
  --environment-variables MOCK_MODE=false
```

#### Kubernetes (Helm - Template Only)
```yaml
# helm/values.yaml
replicaCount: 2

image:
  repository: agentfailure-lab
  tag: latest
  pullPolicy: IfNotPresent

service:
  type: LoadBalancer
  port: 8501

resources:
  limits:
    cpu: 2000m
    memory: 4Gi
  requests:
    cpu: 1000m
    memory: 2Gi

env:
  - name: MOCK_MODE
    value: "false"
  - name: DATABASE_URL
    valueFrom:
      secretKeyRef:
        name: agentfailure-secrets
        key: database-url
  - name: NVIDIA_NIM_API_KEY
    valueFrom:
      secretKeyRef:
        name: agentfailure-secrets
        key: nvidia-api-key

ingress:
  enabled: true
  className: nginx
  annotations:
    cert-manager.io/cluster-issuer: letsencrypt-prod
  hosts:
    - host: agentfailure.example.com
      paths:
        - path: /
          pathType: Prefix
  tls:
    - secretName: agentfailure-tls
      hosts:
        - agentfailure.example.com
```

---

## Configuration Reference

### Environment Variables

| Variable | Required | Default | Description |
|----------|----------|---------|-------------|
| `NVIDIA_NIM_API_KEY` | No* | - | API key for NVIDIA NIM |
| `NVIDIA_NIM_BASE_URL` | No | https://integrate.api.nvidia.com/v1 | API endpoint |
| `NVIDIA_NIM_MODEL` | No | nvidia/nemotron-3-ultra-550b-a55b | Model identifier |
| `MOCK_MODE` | No | true | Use mock mode (no API calls) |
| `MAX_REQUESTS_PER_MINUTE` | No | 25 | Rate limit |
| `MIN_REQUEST_INTERVAL_SECONDS` | No | 3.0 | Min interval between requests |
| `DATABASE_URL` | No | sqlite:///./agentfailure_lab.db | Database connection |
| `LOG_LEVEL` | No | INFO | Logging level |

*Required only when `MOCK_MODE=false`

### Database Options

**SQLite (Development/Testing - Tested):**
```bash
DATABASE_URL=sqlite:///./agentfailure_lab.db
```

**PostgreSQL (Production - Untested):**
```bash
DATABASE_URL=postgresql://user:pass@host:5432/agentfailure
```

**MySQL (Production - Untested):**
```bash
DATABASE_URL=mysql://user:pass@host:3306/agentfailure
```

---

## Monitoring & Maintenance

### Health Checks

```bash
# Dashboard health
curl http://localhost:8501/_stcore/health

# Container health
docker-compose ps
```

### Logs

```bash
# All services
docker-compose logs -f

# Specific service
docker-compose logs -f dashboard
```

### Database Backup

```bash
# SQLite backup
cp agentfailure_lab.db backups/agentfailure_lab_$(date +%Y%m%d_%H%M%S).db

# PostgreSQL backup (untested)
docker-compose exec db pg_dump -U agentfailure agentfailure > backups/dump_$(date +%Y%m%d).sql
```

### Database Restore

```bash
# SQLite
cp backups/agentfailure_lab_20240101_120000.db agentfailure_lab.db

# PostgreSQL (untested)
docker-compose exec -T db psql -U agentfailure agentfailure < backups/dump_20240101.sql
```

---

## Troubleshooting

### Common Issues

**Dashboard not accessible:**
```bash
# Check container status
docker-compose ps

# Check logs
docker-compose logs dashboard

# Verify port mapping
docker-compose port dashboard 8501
```

**Database locked (SQLite):**
```bash
# Ensure only one process accesses SQLite
docker-compose down
# Remove lock file if exists
rm -f agentfailure_lab.db-wal agentfailure_lab.db-shm
docker-compose up -d
```

**Rate limiting errors:**
```bash
# Check MOCK_MODE
docker-compose exec dashboard env | grep MOCK_MODE

# Increase limits in .env
MAX_REQUESTS_PER_MINUTE=10
MIN_REQUEST_INTERVAL_SECONDS=10.0
```

**Out of memory:**
```bash
# Increase memory limits in docker-compose.yml
deploy:
  resources:
    limits:
      memory: 8G
```

---

## Security Checklist (For Production)

- [ ] Set `MOCK_MODE=false` only with valid API credentials
- [ ] Use strong `NVIDIA_NIM_API_KEY` from secure secret store
- [ ] Configure `DATABASE_URL` with authentication (PostgreSQL)
- [ ] Enable TLS/SSL for production (reverse proxy)
- [ ] Set up firewall rules (restrict port 8501)
- [ ] Regular security updates for base images
- [ ] Scan images for vulnerabilities: `docker scout cves agentfailure-lab`
- [ ] Use non-root user in container (already configured)
- [ ] Rotate API keys periodically
- [ ] Enable audit logging

---

## Support

For deployment issues:
1. Check logs: `docker-compose logs -f`
2. Verify environment: `docker-compose exec dashboard env`
3. Test database: `docker-compose exec dashboard python -c "from app.storage.database import db_manager; db_manager.init_db(); print('OK')"`
4. Check health endpoint: `curl http://localhost:8501/_stcore/health`

---

## Version Information

- **Framework**: AgentFailure Lab v0.1.0 (research prototype)
- **Python**: 3.11+
- **Streamlit**: 1.35+
- **Docker**: 20.10+
- **Docker Compose**: 2.0+
- **Tested Configuration**: Docker + SQLite + Mock Mode
- **Untested**: PostgreSQL, MySQL, Cloud deployments, Real LLM integration