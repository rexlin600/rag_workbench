#!/usr/bin/env bash
# =============================================================================
# RAG Workbench 基础环境运维管理脚本
# 支持组件: PostgreSQL(含 pgvector), Redis, Neo4j, Milvus(etcd + minio + standalone), Attu
# =============================================================================
# 用法:
#   ./scripts/infra.sh up            启动全部基础环境组件并等待健康就绪（含 Attu）
#   ./scripts/infra.sh down          停止全部基础环境组件
#   ./scripts/infra.sh restart       重启全部基础环境组件
#   ./scripts/infra.sh status        查看所有组件运行状态与端口映射
#   ./scripts/infra.sh logs [svc]    查看日志（例如: ./scripts/infra.sh logs attu）
#   ./scripts/infra.sh init-db       手动执行/重放 PostgreSQL schema.sql 与 init.sql
#   ./scripts/infra.sh reset         清理所有容器及持久化 Volume（危险：会清空本地环境数据）
# =============================================================================

set -euo pipefail

export LANG="${LANG:-C.UTF-8}"
export LC_ALL="${LC_ALL:-C.UTF-8}"

# 自动补齐 macOS / Linux 常用 Docker 路径
export PATH="$HOME/.docker/bin:/Applications/Docker.app/Contents/Resources/bin:/usr/local/bin:/opt/homebrew/bin:$PATH"

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"
COMPOSE_FILE="$ROOT_DIR/docker-compose.yml"
SRC_ENV="$ROOT_DIR/src/rag_workbench/.env"
SRC_ENV_EXAMPLE="$ROOT_DIR/src/rag_workbench/.env.example"
PROJECT_NAME="rag-workbench"

# 终端输出着色
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
CYAN='\033[0;36m'
BOLD='\033[1m'
NC='\033[0m'

info()    { echo -e "${GREEN}[✓]${NC} $*"; }
warn()    { echo -e "${YELLOW}[!]${NC} $*"; }
error()   { echo -e "${RED}[✗]${NC} $*"; }
title()   { echo -e "\n${BOLD}${CYAN}=== $* ===${NC}\n"; }

# -----------------------------------------------------------------------------
# 环境与 Docker 依赖检测
# -----------------------------------------------------------------------------
ensure_docker() {
    if ! command -v docker >/dev/null 2>&1; then
        error "未找到 docker 命令！"
        echo "  - macOS 用户请安装并启动 Docker Desktop: https://www.docker.com/products/docker-desktop/"
        echo "  - Linux 用户请安装 docker-ce: https://docs.docker.com/engine/install/"
        exit 1
    fi

    if ! docker info >/dev/null 2>&1; then
        error "Docker 服务未在运行！"
        echo "  请先启动 Docker Desktop 或执行 'sudo systemctl start docker'，待就绪后再试。"
        exit 1
    fi

    if ! docker compose version >/dev/null 2>&1; then
        error "未检测到 Docker Compose (v2) 插件！"
        echo "  请升级 Docker Desktop 或安装 docker-compose-plugin。"
        exit 1
    fi
}

ensure_env_file() {
    if [[ ! -f "$SRC_ENV" ]]; then
        if [[ -f "$SRC_ENV_EXAMPLE" ]]; then
            cp "$SRC_ENV_EXAMPLE" "$SRC_ENV"
            warn "未找到 $SRC_ENV，已从 .env.example 自动生成副本，请按需修改敏感配置！"
        else
            error "未找到 $SRC_ENV 也无 .env.example 模板！"
            exit 1
        fi
    fi

    # 不再维护根目录 .env 软链：所有脚本与前端都直接读 src/rag_workbench/.env；
    # 本脚本通过 --env-file 把它传给 docker compose，故根软链已冗余。
}

read_env_var() {
    local key="$1"
    local default_val="$2"
    local val=""
    if [[ -f "$SRC_ENV" ]]; then
        val=$(grep -E "^[[:space:]]*${key}=" "$SRC_ENV" | grep -v '^[[:space:]]*#' | tail -n1 | cut -d'=' -f2- || true)
        val=$(echo "$val" | sed -e 's/^[[:space:]]*//' -e 's/[[:space:]]*$//' -e 's/^["'\''\t ]*//' -e 's/["'\''\t ]*$//')
    fi
    echo "${val:-$default_val}"
}

export_compose_env() {
    export DB_HOST="$(read_env_var DB_HOST localhost)"
    export DB_PORT="$(read_env_var DB_PORT 5432)"
    export DB_USER="$(read_env_var DB_USER postgres)"
    export DB_PASSWORD="$(read_env_var DB_PASSWORD 123456)"
    export DB_NAME="$(read_env_var DB_NAME rag_workbench)"

    export REDIS_HOST="$(read_env_var REDIS_HOST localhost)"
    export REDIS_PORT="$(read_env_var REDIS_PORT 6379)"
    export REDIS_PASSWORD="$(read_env_var REDIS_PASSWORD "")"

    export NEO4J_URI="$(read_env_var NEO4J_URI bolt://localhost:7687)"
    export NEO4J_USER="$(read_env_var NEO4J_USER neo4j)"
    export NEO4J_PASSWORD="$(read_env_var NEO4J_PASSWORD "")"
    export NEO4J_DATABASE="$(read_env_var NEO4J_DATABASE neo4j)"

    # Neo4j 认证配置：若配置了密码则开启认证，否则默认 none（免密，对应代码中 auth=None 逻辑）
    local env_neo4j_auth
    env_neo4j_auth="$(read_env_var NEO4J_AUTH "")"
    if [[ -n "$env_neo4j_auth" ]]; then
        export NEO4J_AUTH="$env_neo4j_auth"
    elif [[ -n "$NEO4J_PASSWORD" ]]; then
        # Neo4j 官方容器要求 NEO4J_AUTH 使用 username/password 格式。
        export NEO4J_AUTH="${NEO4J_USER}/${NEO4J_PASSWORD}"
    else
        export NEO4J_AUTH="none"
    fi

    export MILVUS_PORT="$(read_env_var MILVUS_PORT 19530)"
    export MILVUS_USER="$(read_env_var MILVUS_USER "")"
    export MILVUS_PASSWORD="$(read_env_var MILVUS_PASSWORD "")"
    export MILVUS_DB_NAME="$(read_env_var MILVUS_DB_NAME default)"

    export MINIO_ACCESS_KEY="$(read_env_var MINIO_ACCESS_KEY minioadmin)"
    export MINIO_SECRET_KEY="$(read_env_var MINIO_SECRET_KEY minioadmin)"
    export MINIO_CONSOLE_PORT="$(read_env_var MINIO_CONSOLE_PORT 9001)"
    export ATTU_PORT="$(read_env_var ATTU_PORT 8005)"
}

check_port_conflict() {
    local port="$1"
    local svc="$2"
    # 检查端口是否被非本 Docker 容器的宿主机进程占用
    local pid
    pid=$(lsof -nP -iTCP:"$port" -sTCP:LISTEN -t 2>/dev/null | head -n1 || true)
    if [[ -n "$pid" ]]; then
        local pcomm
        pcomm=$(ps -p "$pid" -o comm= 2>/dev/null || true)
        if [[ "$pcomm" != *"com.docker"* && "$pcomm" != *"docker"* ]]; then
            warn "端口 ${port} (${svc}) 已被外部进程 [PID: ${pid} (${pcomm})] 占用！"
            warn "如果启动容器发生端口冲突报错，请先停止该本地服务。"
        fi
    fi
}

preflight_check() {
    check_port_conflict "$DB_PORT" "PostgreSQL"
    check_port_conflict "$REDIS_PORT" "Redis"
    check_port_conflict "7474" "Neo4j HTTP"
    check_port_conflict "7687" "Neo4j Bolt"
    check_port_conflict "$MILVUS_PORT" "Milvus"
    check_port_conflict "9001" "MinIO Console"
    check_port_conflict "$ATTU_PORT" "Attu (Milvus Web GUI)"
}

# -----------------------------------------------------------------------------
# 核心操作命令
# -----------------------------------------------------------------------------
cmd_up() {
    title "启动 RAG Workbench 基础环境"
    ensure_docker
    ensure_env_file
    export_compose_env
    preflight_check

    local compose_cmd=(docker compose -p "$PROJECT_NAME" --env-file "$SRC_ENV" -f "$COMPOSE_FILE")

    info "正在拉取并启动基础依赖组件 (PostgreSQL, Redis, Neo4j, Milvus, Attu)..."
    "${compose_cmd[@]}" up -d --remove-orphans

    echo ""
    info "等待各组件健康检查 (HealthCheck)..."
    local timeout=90
    local elapsed=0
    local all_healthy=0

    while [[ $elapsed -lt $timeout ]]; do
        local unhealthy_count=0
        local starting_count=0

        # 获取当前运行的容器健康状态
        local status_list
        status_list=$(docker compose -p "$PROJECT_NAME" ps --format '{{.Service}}:{{.State}}:{{.Health}}' 2>/dev/null || true)

        for item in $status_list; do
            local svc="${item%%:*}"
            local state_and_health="${item#*:}"
            local state="${state_and_health%%:*}"
            local health="${state_and_health#*:}"
            if [[ "$state" != "running" ]]; then
                unhealthy_count=$((unhealthy_count + 1))
            elif [[ "$health" == "starting" ]]; then
                ((starting_count++))
            elif [[ "$health" == "unhealthy" ]]; then
                ((unhealthy_count++))
            fi
        done

        if [[ $starting_count -eq 0 && $unhealthy_count -eq 0 ]]; then
            all_healthy=1
            break
        fi

        echo -ne "  ⏳ 等待就绪中... (${elapsed}s / ${timeout}s) [启动中: ${starting_count}]\r"
        sleep 3
        elapsed=$((elapsed + 3))
    done
    echo ""

    if [[ $all_healthy -eq 1 ]]; then
        info "所有组件均已通过健康检查！"
    else
        warn "部分组件尚未报告 healthy（可能需要更多初始化时间），请使用 './scripts/infra.sh status' 查看"
    fi

    print_summary
}

cmd_down() {
    title "停止 RAG Workbench 基础环境"
    ensure_docker
    ensure_env_file
    export_compose_env
    local compose_cmd=(docker compose -p "$PROJECT_NAME" --env-file "$SRC_ENV" -f "$COMPOSE_FILE")
    info "停止并移除容器..."
    "${compose_cmd[@]}" --profile tools down --remove-orphans
    info "基础环境容器已全部停止。"
}

cmd_restart() {
    title "重启 RAG Workbench 基础环境"
    ensure_docker
    ensure_env_file
    export_compose_env
    local compose_cmd=(docker compose -p "$PROJECT_NAME" --env-file "$SRC_ENV" -f "$COMPOSE_FILE")
    if [[ $# -gt 0 ]]; then
        info "重启指定服务: $*"
        "${compose_cmd[@]}" restart "$@"
    else
        info "重启所有服务..."
        "${compose_cmd[@]}" restart
    fi
    info "重启指令已发送。"
}

cmd_status() {
    title "RAG Workbench 基础环境状态"
    ensure_docker
    ensure_env_file
    export_compose_env
    local compose_cmd=(docker compose -p "$PROJECT_NAME" --env-file "$SRC_ENV" -f "$COMPOSE_FILE")
    "${compose_cmd[@]}" ps
    print_summary
}

cmd_logs() {
    ensure_docker
    ensure_env_file
    export_compose_env
    local compose_cmd=(docker compose -p "$PROJECT_NAME" --env-file "$SRC_ENV" -f "$COMPOSE_FILE")
    "${compose_cmd[@]}" logs -f "$@"
}

cmd_init_db() {
    title "初始化 / 重新导入 PostgreSQL 数据库结构与种子数据"
    ensure_docker
    ensure_env_file
    export_compose_env

    local container_id
    container_id=$(docker compose -p "$PROJECT_NAME" ps -q postgres 2>/dev/null || true)
    if [[ -z "$container_id" ]]; then
        error "PostgreSQL 容器尚未启动！请先运行 ./scripts/infra.sh up"
        exit 1
    fi

    info "正在连接容器内 PostgreSQL (${DB_USER}@${DB_NAME})..."

    if [[ -f "$ROOT_DIR/sql/schema.sql" ]]; then
        info "执行 sql/schema.sql ..."
        docker exec -i "$container_id" psql -U "$DB_USER" -d "$DB_NAME" < "$ROOT_DIR/sql/schema.sql"
        info "schema.sql 执行成功"
    else
        warn "未找到 sql/schema.sql"
    fi

    if [[ -f "$ROOT_DIR/sql/init.sql" ]]; then
        info "执行 sql/init.sql ..."
        docker exec -i "$container_id" psql -U "$DB_USER" -d "$DB_NAME" < "$ROOT_DIR/sql/init.sql"
        info "init.sql 种子数据注入成功"
    else
        warn "未找到 sql/init.sql"
    fi

    # 图谱词表种子（全局预设 8 包；幂等 ON CONFLICT，可重复执行）
    if [[ -f "$ROOT_DIR/sql/seed_graph_schema_type.sql" ]]; then
        info "执行 sql/seed_graph_schema_type.sql ..."
        docker exec -i "$container_id" psql -U "$DB_USER" -d "$DB_NAME" < "$ROOT_DIR/sql/seed_graph_schema_type.sql"
        info "图谱词表种子注入成功"
    else
        warn "未找到 sql/seed_graph_schema_type.sql"
    fi

    info "PostgreSQL 初始化完毕！"
}

cmd_reset() {
    title "⚠️  重置 RAG Workbench 基础环境（清空数据）"
    ensure_docker
    ensure_env_file
    export_compose_env

    echo -e "${RED}${BOLD}警告: 此操作将销毁当前 Docker Compose 管理的所有容器以及全部数据卷 (Volumes)！${NC}"
    echo -e "包括: PostgreSQL 数据库数据、Redis 缓存、Neo4j 图库、Milvus 向量数据。"
    echo ""
    read -r -p "确定要清空并重置吗？请输入 'yes' 确认: " confirm
    if [[ "$confirm" != "yes" ]]; then
        info "操作已取消。"
        exit 0
    fi

    local compose_cmd=(docker compose -p "$PROJECT_NAME" --env-file "$SRC_ENV" -f "$COMPOSE_FILE")
    info "正在销毁容器并删除所有数据卷..."
    "${compose_cmd[@]}" down -v --remove-orphans
    info "清理完毕！可随时执行 ./scripts/infra.sh up 重新创建全新干净环境。"
}

print_summary() {
    echo ""
    echo -e "${BOLD}─────────────────────────────────────────────────────────────────────────────${NC}"
    echo -e "${BOLD}                     服务访问与配置概览 (.env 对齐)                          ${NC}"
    echo -e "${BOLD}─────────────────────────────────────────────────────────────────────────────${NC}"
    printf " %-14s | %-20s | %-16s | %-20s\n" "组件名称" "连接地址 / 端口" "认证凭据" "Web 管理端 / 控制台"
    echo " ---------------+----------------------+------------------+--------------------------"
    printf " %-14s | %-20s | %-16s | %-20s\n" \
        "PostgreSQL" "localhost:${DB_PORT}" "${DB_USER} / ${DB_PASSWORD}" "DB: ${DB_NAME} (含 pgvector)"
    printf " %-14s | %-20s | %-16s | %-20s\n" \
        "Redis" "localhost:${REDIS_PORT}" "${REDIS_PASSWORD:-[无密码]}" "DB: 0"
    printf " %-14s | %-20s | %-16s | %-20s\n" \
        "Neo4j" "localhost:7687 (bolt)" "${NEO4J_USER} / ${NEO4J_PASSWORD:-[免密]}" "http://localhost:7474"
    printf " %-14s | %-20s | %-16s | %-20s\n" \
        "Milvus" "localhost:${MILVUS_PORT}" "${MILVUS_USER:-[默认无凭据]}" "Metrics: http://localhost:9091"
    printf " %-14s | %-20s | %-16s | %-20s\n" \
        "MinIO (Milvus)" "localhost:9000 (s3)" "${MINIO_ACCESS_KEY} / ***" "http://localhost:${MINIO_CONSOLE_PORT}"
    printf " %-14s | %-20s | %-16s | %-20s\n" \
        "Attu (Milvus)" "localhost:${ATTU_PORT}" "-" "http://localhost:${ATTU_PORT}"
    echo -e "${BOLD}─────────────────────────────────────────────────────────────────────────────${NC}"
    echo ""
    echo "💡 提示："
    echo "  1. 启动后端 API: cd src/rag_workbench && ./start-local.sh"
    echo "  2. 启动前端页面: cd web && ./start-local.sh"
    echo "  3. 查看环境日志: ./scripts/infra.sh logs"
    echo "  4. 停止环境组件: ./scripts/infra.sh down"
    echo ""
}

print_help() {
    echo "RAG Workbench 基础环境运维管理脚本"
    echo ""
    echo "用法: $0 <子命令> [参数]"
    echo ""
    echo "子命令清单:"
    echo "  up             启动基础组件 (PostgreSQL, Redis, Neo4j, Milvus, Attu 等)"
    echo "  down           停止并移除所有基础组件容器"
    echo "  restart [svc]  重启所有服务或指定服务 (如 postgres, neo4j, attu)"
    echo "  status / ps    查看基础环境容器运行状态与端口健康度"
    echo "  logs [svc]     查看日志（加服务名查看单组件日志，如 logs attu）"
    echo "  init-db        重新向 PostgreSQL 导入 schema.sql 与 init.sql 种子"
    echo "  reset          彻底销毁容器并删除数据卷（重置所有本地数据库）"
    echo "  help           显示此帮助信息"
    echo ""
}

case "${1:-help}" in
    up|start)
        shift
        cmd_up "$@"
        ;;
    down|stop)
        cmd_down
        ;;
    restart)
        shift
        cmd_restart "$@"
        ;;
    status|ps)
        cmd_status
        ;;
    logs)
        shift
        cmd_logs "$@"
        ;;
    init-db)
        cmd_init_db
        ;;
    reset)
        cmd_reset
        ;;
    help|--help|-h)
        print_help
        ;;
    *)
        error "未知命令: $1"
        print_help
        exit 1
        ;;
esac
