# PostgreSQL MCP Server

基于 MCP Streamable HTTP 协议的 PostgreSQL 数据库操作服务端。

## 项目创作者

Qwen3.6-35B-A3B-8bit 协助生成，出错也不是我一个人的错。

## 功能

### SQL 执行工具

- **postgresql_query**: 执行 SQL SELECT 查询，返回 JSON 格式结果（只读）
- **postgresql_execute**: 执行数据修改操作（INSERT/UPDATE/DELETE），需要 confirm: true 确认
- **postgresql_script**: 执行包含多条语句的 SQL 脚本

### 数据库目录查询工具

- **postgresql_list_tables**: 查询数据库中的表（表名、所属 schema、预估行数）
- **postgresql_table_schema**: 查询表结构（字段名、数据类型、是否可空、默认值、是否主键）
- **postgresql_column_comments**: 查询表的字段注释
- **postgresql_table_constraints**: 查询表的约束（主键、外键、唯一约束、检查约束）
- **postgresql_paginate**: 分页查询表记录（支持 WHERE、ORDER BY、自定义列）

## 项目结构

```
mcp_postgresql/
├── src/
│   └── mcp_postgresql/
│       ├── __init__.py
│       ├── config.py      # 配置加载 (.mcp/postgres.cnf)
│       ├── database.py    # 数据库连接管理
│       └── main.py        # MCP 服务器入口 (端口 9036)
├── .mcp/
│   └── postgres.cnf       # PostgreSQL 连接配置
├── pyproject.toml         # 项目配置
├── start_server.sh        # 启动脚本
└── README.md
```

## 配置

编辑 `.mcp/postgres.cnf` 或使用环境变量 `POSTGRES_URI`：

```ini
[postgresql]
POSTGRES_URI = "postgresql://用户:密码@主机:端口/数据库"
```

示例：

```ini
[postgresql]
POSTGRES_URI = "postgresql://eno:888888@192.168.8.100:5432/db_stock"
```

## 安装

```bash
# 1. 激活 conda 环境
conda activate work

# 2. 安装项目依赖
pip install -e .
```

---

## 使用方法

### 方式一：本机直接运行

```bash
# 1. 激活 conda 环境
conda activate work

# 2. 启动服务（默认端口 9036，监听 0.0.0.0）
python -m mcp_postgresql.main

# 或自定义端口和日志级别（支持 debug/info/warning/error）
python -m mcp_postgresql.main --port 9036 --log-level debug --host 0.0.0.0

# 3. 验证服务是否启动
curl http://localhost:9036/mcp
```

服务启动后，MCP 客户端通过 Streamable HTTP 协议连接到 `http://localhost:9036/mcp` 端点。

### 方式二：使用启动脚本

```bash
# 基本启动
./start_server.sh

# 自定义端口
MCP_PORT=8080 ./start_server.sh

# 设置调试日志级别
MCP_LOG_LEVEL=debug ./start_server.sh

# 后台运行
nohup ./start_server.sh > mcp_server.log 2>&1 &
```

### 方式三：远程部署 + MCP 客户端调用

**远程服务器部署：**

```bash
# 1. 在远程服务器上激活 conda 环境
conda activate work

# 2. 安装项目
pip install -e .

# 3. 启动服务（监听 0.0.0.0 允许外部访问）
python -m mcp_postgresql.main --host 0.0.0.0 --port 9036

# 或使用 nohup 后台运行
nohup python -m mcp_postgresql.main --host 0.0.0.0 --port 9036 > mcp.log 2>&1 &
```

**MCP 客户端配置：**

在 Cline 或其他 MCP 客户端配置中指定远程 Streamable HTTP 端点：

```json
{
  "mcpServers": {
    "postgresql-server": {
      "url": "http://远程服务器IP:9036/mcp",
      "type": "streamableHttp",
      "disabled": false,
      "autoApprove": ["postgresql_query", "postgresql_execute", "postgresql_script", "postgresql_list_tables", "postgresql_table_schema", "postgresql_column_comments", "postgresql_table_constraints", "postgresql_paginate"]
    }
  }
}
```

---

### cline 案例
`请用 mcp: postgresql-server 查询下 db_stock 数据库有多少条数据。`

![cline 查询数据](./screenshot/p1.png)

`请用 mcp: postgresql-server 查询下 t_stock 的表结构`

![cline 查询表结构](./screenshot/p2.png) 

`通过mcp ，在 db_stock 里， 新增一个表 t_user ， 字段名就是 登录名，密码 之类，你自己决定`

![cline 创建表](./screenshot/p3.png)

`通过mcp ，在 db_stock 里， 为 t_user  创建10条数据，你随便组织。`

![cline 插入数据](./screenshot/p4.png)


`通过mcp ，在 db_stock 里， 将 t_user 的数据 登录名 为 lisi  的 邮箱  更新为 lisi2026@demo.com `
![cline 更新数据](./screenshot/p5.png)

`继续查询 lisi  的数据`
![cline 查询更新后的数据](./screenshot/p6.png)

`删除 t_user 表中的 lisi 数据`
![cline 删除数据](./screenshot/p7.png)

`删除 t_user 表`
![cline 删除表](./screenshot/p8.png)

## 高级功能

### 动态指定数据库连接

客户端可以在请求参数中指定 `postgres_uri` 来覆盖默认配置：

```json
{
  "sql": "SELECT * FROM users LIMIT 10",
  "params": {
    "postgres_uri": "postgresql://other_user:other_pass@192.168.8.200:5432/other_db"
  }
}
```

这允许同一个 MCP 服务器连接多个不同的 PostgreSQL 数据库。

### DEBUG 日志模式

启动时设置 `--log-level debug` 可以记录所有请求和响应详情：

```bash
python -m mcp_postgresql.main --log-level debug
```

DEBUG 模式下会打印：

- 每个工具调用的名称和参数
- 每个响应的内容和执行时间（毫秒）

示例输出：

```
2026-04-20 04:30:00 - mcp_postgresql.requests - DEBUG - === MCP Request ===
2026-04-20 04:30:00 - mcp_postgresql.requests - DEBUG - Tool: postgresql_query
2026-04-20 04:30:00 - mcp_postgresql.requests - DEBUG - Params: {
  "sql": "SELECT * FROM users",
  "params": null
}
2026-04-20 04:30:00 - mcp_postgresql.responses - DEBUG - === MCP Response ===
2026-04-20 04:30:00 - mcp_postgresql.responses - DEBUG - Tool: postgresql_query
2026-04-20 04:30:00 - mcp_postgresql.responses - DEBUG - Elapsed: 15.23 ms
2026-04-20 04:30:00 - mcp_postgresql.responses - DEBUG - Response: {...}
```

---

## MCP 协议说明

本项目使用 **MCP Streamable HTTP** 传输协议，这是 MCP 推荐的生产环境传输方式。

### Streamable HTTP 特点

- 基于标准 HTTP POST 请求
- 支持 JSON-RPC 2.0 格式
- 支持会话持久化和连接保持
- 自动处理连接生命周期

### 工具参数说明

| 工具名                       | 必需参数                    | 可选参数                      | 说明                                         |
| ---------------------------- | --------------------------- | ----------------------------- | -------------------------------------------- |
| postgresql_query             | sql                         | params, postgres_uri          | 执行 SELECT 查询                             |
| postgresql_execute           | sql                         | params, confirm, postgres_uri | 执行数据修改，confirm=true 才执行写操作      |
| postgresql_script            | sql                         | auto_execute                  | 执行多条 SQL，auto_execute=true 才执行写操作 |
| postgresql_list_tables       | 无                          | schema                        | 列出表，schema="\*" 列出所有 schema          |
| postgresql_table_schema      | table_name                  | schema                        | 查询表结构                                   |
| postgresql_column_comments   | table_name                  | schema                        | 查询字段注释                                 |
| postgresql_table_constraints | table_name                  | schema                        | 查询表约束                                   |
| postgresql_paginate          | table_name, page, page_size | columns, where, order_by      | 分页查询                                     |

---

## 安全说明

- **postgresql_query** 仅支持 SELECT 语句
- **postgresql_execute** 需要设置 `confirm: true` 才能执行写操作
- **postgresql_script** 包含写操作时需要设置 `auto_execute: true`
- 所有数据库密码应通过配置文件或环境变量管理，不要硬编码在代码中
- 建议在生产环境中使用 HTTPS 和身份验证
