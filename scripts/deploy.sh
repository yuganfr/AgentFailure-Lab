#!/bin/bash
# AgentFailure Lab - Deployment Script
# Usage: ./scripts/deploy.sh [options]

set -e

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

# Default values
COMPOSE_FILE="docker-compose.yml"
PROFILE=""
BUILD=true
DETACH=true
RUN_DEMO=false

# Help function
show_help() {
    echo "AgentFailure Lab - Deployment Script"
    echo ""
    echo "Usage: ./scripts/deploy.sh [OPTIONS]"
    echo ""
    echo "Options:"
    echo "  -h, --help          Show this help message"
    echo "  -b, --no-build      Skip Docker build (use cached image)"
    echo "  -f, --foreground    Run in foreground (not detached)"
    echo "  -p, --profile       Docker Compose profile to use (runner, tools)"
    echo "  -d, --demo          Run demo experiment after deployment"
    echo "  --stop              Stop all running containers"
    echo "  --clean             Stop and remove containers, volumes, and images"
    echo "  --logs              Show logs from running containers"
    echo "  --status            Show status of containers"
    echo ""
    echo "Examples:"
    echo "  ./scripts/deploy.sh                    # Deploy dashboard"
    echo "  ./scripts/deploy.sh -p runner -d       # Deploy and run demo experiment"
    echo "  ./scripts/deploy.sh --profile tools    # Deploy with DB viewer"
    echo "  ./scripts/deploy.sh --stop             # Stop all services"
    echo "  ./scripts/deploy.sh --clean            # Clean up everything"
}

# Parse arguments
while [[ $# -gt 0 ]]; do
    case $1 in
        -h|--help)
            show_help
            exit 0
            ;;
        -b|--no-build)
            BUILD=false
            shift
            ;;
        -f|--foreground)
            DETACH=false
            shift
            ;;
        -p|--profile)
            PROFILE="$2"
            shift 2
            ;;
        -d|--demo)
            RUN_DEMO=true
            shift
            ;;
        --stop)
            echo -e "${YELLOW}Stopping all services...${NC}"
            docker-compose -f "$COMPOSE_FILE" down
            exit 0
            ;;
        --clean)
            echo -e "${YELLOW}Cleaning up...${NC}"
            docker-compose -f "$COMPOSE_FILE" down -v --rmi all --remove-orphans
            exit 0
            ;;
        --logs)
            docker-compose -f "$COMPOSE_FILE" logs -f
            exit 0
            ;;
        --status)
            docker-compose -f "$COMPOSE_FILE" ps
            exit 0
            ;;
        *)
            echo -e "${RED}Unknown option: $1${NC}"
            show_help
            exit 1
            ;;
    esac
done

# Check if Docker is running
if ! docker info > /dev/null 2>&1; then
    echo -e "${RED}Error: Docker is not running. Please start Docker first.${NC}"
    exit 1
fi

# Check if docker-compose is available
if ! command -v docker-compose &> /dev/null; then
    echo -e "${RED}Error: docker-compose not found. Please install Docker Compose.${NC}"
    exit 1
fi

# Build command
COMPOSE_CMD="docker-compose -f $COMPOSE_FILE"

if [[ -n "$PROFILE" ]]; then
    COMPOSE_CMD="$COMPOSE_CMD --profile $PROFILE"
fi

# Build if requested
if [[ "$BUILD" == true ]]; then
    echo -e "${BLUE}Building Docker image...${NC}"
    $COMPOSE_CMD build
fi

# Start services
if [[ "$DETACH" == true ]]; then
    echo -e "${BLUE}Starting services in background...${NC}"
    $COMPOSE_CMD up -d
else
    echo -e "${BLUE}Starting services in foreground...${NC}"
    $COMPOSE_CMD up
fi

# Wait for services to be healthy
echo -e "${BLUE}Waiting for services to be ready...${NC}"
sleep 5

# Check health
if $COMPOSE_CMD ps | grep -q "healthy\|Up"; then
    echo -e "${GREEN}✓ Services are running${NC}"
else
    echo -e "${YELLOW}⚠ Services may still be starting...${NC}"
fi

# Run demo if requested
if [[ "$RUN_DEMO" == true ]]; then
    echo -e "${BLUE}Running demo experiment...${NC}"
    $COMPOSE_CMD run --rm runner python scripts/run_demo.py
fi

# Show access info
echo ""
echo -e "${GREEN}========================================${NC}"
echo -e "${GREEN}  AgentFailure Lab Deployed!${NC}"
echo -e "${GREEN}========================================${NC}"
echo ""
echo -e "Dashboard: ${BLUE}http://localhost:8501${NC}"
if [[ "$PROFILE" == *"tools"* ]]; then
    echo -e "DB Viewer: ${BLUE}http://localhost:8080${NC}"
fi
echo ""
echo "Commands:"
echo "  View logs:    ./scripts/deploy.sh --logs"
echo "  Check status: ./scripts/deploy.sh --status"
echo "  Stop:         ./scripts/deploy.sh --stop"
echo "  Clean up:     ./scripts/deploy.sh --clean"