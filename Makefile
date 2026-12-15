# AgentFailure Lab - Makefile for Common Tasks
# Usage: make <target>

.PHONY: help build up down restart logs status clean test demo deploy-dev deploy-prod

# Default target
help:
	@echo "AgentFailure Lab - Makefile Commands"
	@echo ""
	@echo "Development:"
	@echo "  make install       - Install Python dependencies"
	@echo "  make test          - Run integration tests"
	@echo "  make demo          - Run demo experiment"
	@echo "  make dashboard     - Start Streamlit dashboard"
	@echo "  make lint          - Run code quality checks"
	@echo ""
	@echo "Docker Deployment:"
	@echo "  make build         - Build Docker image"
	@echo "  make up            - Start services (detached)"
	@echo "  make down          - Stop services"
	@echo "  make restart       - Restart services"
	@echo "  make logs          - Show service logs"
	@echo "  make status        - Show service status"
	@echo "  make clean         - Clean up containers, volumes, images"
	@echo ""
	@echo "Production Deployment:"
	@echo "  make deploy-dev    - Deploy development environment"
	@echo "  make deploy-prod   - Deploy production environment"
	@echo "  make deploy-demo   - Deploy and run demo experiment"
	@echo "  make deploy-tools  - Deploy with DB viewer"
	@echo ""

# Development targets
install:
	pip install -r requirements.txt

test:
	python -m pytest tests/integration/test_experiment_integration.py -v

demo:
	python scripts/run_demo.py

dashboard:
	streamlit run app/dashboard/main.py

lint:
	ruff check app/ tests/
	mypy app/

# Docker targets
build:
	docker-compose build

up:
	docker-compose up -d

down:
	docker-compose down

restart:
	docker-compose restart

logs:
	docker-compose logs -f

status:
	docker-compose ps

clean:
	docker-compose down -v --rmi all --remove-orphans

# Deployment targets
deploy-dev:
	@./scripts/deploy.sh -b

deploy-prod:
	@cp .env.production .env
	@./scripts/deploy.sh -b

deploy-demo:
	@./scripts/deploy.sh -b -d

deploy-tools:
	@./scripts/deploy.sh -b -p tools

# Windows deployment
deploy-dev-win:
	@scripts\deploy.bat -b

deploy-prod-win:
	@copy .env.production .env
	@scripts\deploy.bat -b

deploy-demo-win:
	@scripts\deploy.bat -b -d

# Utility targets
db-shell:
	sqlite3 agentfailure_lab.db

db-backup:
	@mkdir -p backups
	@cp agentfailure_lab.db backups/agentfailure_lab_$(shell date +%Y%m%d_%H%M%S).db
	@echo "Database backed up to backups/"

db-restore:
	@ls -la backups/
	@echo "Usage: make db-restore FILE=backups/agentfailure_lab_YYYYMMDD_HHMMSS.db"

db-restore-file:
	@cp $(FILE) agentfailure_lab.db
	@echo "Database restored from $(FILE)"

# Release targets
version:
	@python -c "import app; print(app.__version__)" 2>/dev/null || echo "0.1.0"

tag:
	@git tag -a v$(shell make version -s) -m "Release v$(shell make version -s)"
	@git push origin v$(shell make version -s)

# Documentation
docs:
	@echo "Generating documentation..."
	@mkdir -p docs/_build
	@echo "Documentation would be generated here"

# CI/CD simulation
ci: install lint test
	@echo "CI pipeline completed successfully"