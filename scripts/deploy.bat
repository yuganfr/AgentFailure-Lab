@echo off
REM AgentFailure Lab - Windows Deployment Script
REM Usage: scripts\deploy.bat [options]

setlocal enabledelayedexpansion

REM Colors
set RED=
set GREEN=
set YELLOW=
set BLUE=
set NC=

REM Default values
set COMPOSE_FILE=docker-compose.yml
set PROFILE=
set BUILD=true
set DETACH=true
set RUN_DEMO=false

REM Parse arguments
:parse_args
if "%~1"=="" goto :run_deploy
set ARG=%~1
shift

if "%ARG%"=="-h" goto :show_help
if "%ARG%"=="--help" goto :show_help
if "%ARG%"=="-b" set BUILD=false&goto :parse_args
if "%ARG%"=="--no-build" set BUILD=false&goto :parse_args
if "%ARG%"=="-f" set DETACH=false&goto :parse_args
if "%ARG%"=="--foreground" set DETACH=false&goto :parse_args
if "%ARG%"=="-p" set PROFILE=%~1&shift&goto :parse_args
if "%ARG%"=="--profile" set PROFILE=%~1&shift&goto :parse_args
if "%ARG%"=="-d" set RUN_DEMO=true&goto :parse_args
if "%ARG%"=="--demo" set RUN_DEMO=true&goto :parse_args
if "%ARG%"=="--stop" goto :stop_services
if "%ARG%"=="--clean" goto :clean_all
if "%ARG%"=="--logs" goto :show_logs
if "%ARG%"=="--status" goto :show_status

echo Unknown option: %ARG%
goto :show_help

:show_help
echo AgentFailure Lab - Deployment Script
echo.
echo Usage: scripts\deploy.bat [OPTIONS]
echo.
echo Options:
echo   -h, --help          Show this help message
echo   -b, --no-build      Skip Docker build (use cached image)
echo   -f, --foreground    Run in foreground (not detached)
echo   -p, --profile       Docker Compose profile to use (runner, tools)
echo   -d, --demo          Run demo experiment after deployment
echo   --stop              Stop all running containers
echo   --clean             Stop and remove containers, volumes, and images
echo   --logs              Show logs from running containers
echo   --status            Show status of containers
echo.
echo Examples:
echo   scripts\deploy.bat                    ^< Deploy dashboard
echo   scripts\deploy.bat -p runner -d       ^< Deploy and run demo experiment
echo   scripts\deploy.bat --profile tools    ^< Deploy with DB viewer
echo   scripts\deploy.bat --stop             ^< Stop all services
echo   scripts\deploy.bat --clean            ^< Clean up everything
exit /b 0

:stop_services
echo Stopping all services...
docker-compose -f %COMPOSE_FILE% down
exit /b 0

:clean_all
echo Cleaning up...
docker-compose -f %COMPOSE_FILE% down -v --rmi all --remove-orphans
exit /b 0

:show_logs
docker-compose -f %COMPOSE_FILE% logs -f
exit /b 0

:show_status
docker-compose -f %COMPOSE_FILE% ps
exit /b 0

:run_deploy
REM Check if Docker is running
docker info >nul 2>&1
if errorlevel 1 (
    echo Error: Docker is not running. Please start Docker first.
    exit /b 1
)

REM Check if docker-compose is available
docker-compose --version >nul 2>&1
if errorlevel 1 (
    echo Error: docker-compose not found. Please install Docker Compose.
    exit /b 1
)

REM Build command
set COMPOSE_CMD=docker-compose -f %COMPOSE_FILE%
if not "%PROFILE%"=="" set COMPOSE_CMD=%COMPOSE_CMD% --profile %PROFILE%

REM Build if requested
if "%BUILD%"=="true" (
    echo Building Docker image...
    %COMPOSE_CMD% build
)

REM Start services
if "%DETACH%"=="true" (
    echo Starting services in background...
    %COMPOSE_CMD% up -d
) else (
    echo Starting services in foreground...
    %COMPOSE_CMD% up
)

REM Wait for services
echo Waiting for services to be ready...
timeout /t 5 >nul

REM Check health
%COMPOSE_CMD% ps | findstr /R "healthy Up" >nul
if not errorlevel 1 (
    echo [OK] Services are running
) else (
    echo [WARN] Services may still be starting...
)

REM Run demo if requested
if "%RUN_DEMO%"=="true" (
    echo Running demo experiment...
    %COMPOSE_CMD% run --rm runner python scripts/run_demo.py
)

REM Show access info
echo.
echo ========================================
echo   AgentFailure Lab Deployed!
echo ========================================
echo.
echo Dashboard: http://localhost:8501
if "%PROFILE%"=="tools" echo DB Viewer: http://localhost:8080
echo.
echo Commands:
echo   View logs:    scripts\deploy.bat --logs
echo   Check status: scripts\deploy.bat --status
echo   Stop:         scripts\deploy.bat --stop
echo   Clean up:     scripts\deploy.bat --clean