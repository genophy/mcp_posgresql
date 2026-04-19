#!/bin/zsh
# PostgreSQL MCP Server 启动脚本
# 使用 conda work 环境中已安装的 Python，无需 conda 命令

set -e

# 从环境变量读取配置（可选）
MCP_HOST="${MCP_HOST:-127.0.0.1}"
MCP_PORT="${MCP_PORT:-9036}"
MCP_LOG_LEVEL="${MCP_LOG_LEVEL:-debug}" # 可选: debug, info, warning, error

echo "=========================================="
echo "  PostgreSQL MCP Server"
echo "=========================================="
echo "  Host:     $MCP_HOST"
echo "  Port:     $MCP_PORT"
echo "  Log:      $MCP_LOG_LEVEL"
echo "  Python:   /opt/anaconda3/envs/work/bin/python"
echo "=========================================="
echo ""

# 检查配置文件是否存在
if [ -f ".mcp/postgres.cnf" ]; then
    echo "✓ 配置文件: .mcp/postgres.cnf"
else
    echo "✗ 警告: .mcp/postgres.cnf 不存在"
    echo "  请设置 POSTGRES_URI 环境变量或创建配置文件"
    exit 1
fi

echo ""
echo "启动中..."
echo ""

# 直接使用 conda work 环境中的 Python 启动
/opt/anaconda3/envs/work/bin/python -m mcp_postgresql.main \
    --host "$MCP_HOST" \
    --port "$MCP_PORT" \
    --log-level "$MCP_LOG_LEVEL"