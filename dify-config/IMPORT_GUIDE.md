# Dify 工作流导入指南

## 导入方式

### 方式一：通过 Dify 界面导入（推荐）

1. **登录 Dify 控制台**
   - 访问你的 Dify 实例：`https://your-dify-instance.com`
   - 使用管理员账号登录

2. **进入工作流编排页面**
   - 点击左侧菜单「应用」
   - 点击「创建应用」→「工作流编排」
   
3. **导入配置**
   - 在工作流编辑页面，点击右上角「...」菜单
   - 选择「导入 YAML/JSON」
   - 上传 `workflow-config.json` 文件
   - 或复制文件内容粘贴到导入框

4. **配置环境变量**
   - 导入后进入「设置」→「环境变量」
   - 填写以下必需变量：
     ```
     TICKET_API_URL=https://your-ticket-api.com
     TICKET_API_KEY=your_api_key_here
     DB_API_URL=https://your-db-api.com
     DB_API_KEY=your_db_api_key
     OPENAI_API_KEY=your_openai_key
     ```

5. **测试运行**
   - 点击「预览」按钮
   - 输入测试查询如："贩卖机A123坏了"
   - 检查各节点执行状态

### 方式二：通过 API 导入

```bash
# 1. 获取 Dify API 密钥
# 在「设置」→「API 密钥」中生成

# 2. 使用 curl 导入工作流
curl -X POST https://your-dify-instance.com/v1/apps \
  -H "Authorization: Bearer YOUR_DIFY_API_KEY" \
  -H "Content-Type: application/json" \
  -d @workflow-config.json

# 3. 验证导入
# 返回应用 ID，可用于后续更新
```

### 方式三：手动重建（学习用）

如果导入失败，可以按以下步骤手动重建：

#### 步骤 1：创建主工作流

1. 创建新应用 → 选择「工作流编排」
2. 添加节点：
   - **开始节点**：定义变量 `query`, `user_id`, `session_id`
   - **LLM 节点**：意图识别
     - 模型：GPT-4
     - 提示词：见下方「意图识别提示词」
     - 输出解析：JSON
   - **条件分支节点**：根据 intent 字段路由
   - **结束节点**：返回结果

#### 步骤 2：创建子工作流

为每个意图创建独立工作流：
- `device_repair` → 设备报修流程
- `inventory_query` → 库存查询流程
- `sales_report` → 销售报表流程
- `policy_qa` → 知识库问答流程

#### 步骤 3：配置知识库

1. 进入「知识库」页面
2. 点击「创建知识库」
3. 上传文档（PDF/Word/TXT）
4. 配置分块策略：
   - 分块大小：500
   - 重叠：100
   - 检索模式：混合检索
   - 重排序：启用

#### 步骤 4：配置工具

1. 进入「工具」页面
2. 点击「自定义工具」→「创建」
3. 选择「OpenAPI」格式
4. 粘贴以下配置：

```yaml
openapi: 3.0.0
info:
  title: 零售运营工具集
  version: 1.0.0
paths:
  /tickets:
    post:
      summary: 创建工单
      operationId: create_ticket
      requestBody:
        content:
          application/json:
            schema:
              type: object
              properties:
                device_id: {type: string}
                fault_type: {type: string}
                description: {type: string}
                urgency: {type: string}
      responses:
        '200':
          description: 成功
          
  /inventory/query:
    post:
      summary: 查询库存
      operationId: query_inventory
      requestBody:
        content:
          application/json:
            schema:
              type: object
              properties:
                city: {type: string}
                product: {type: string}
```

---

## 意图识别提示词

```markdown
你是意图识别助手。分析用户输入，判断属于以下哪种意图：

可选意图：
1. device_repair - 设备故障报修（关键词：坏了、故障、维修、报修、出问题）
2. inventory_query - 库存查询（关键词：库存、还有多少、查询、剩余）
3. sales_report - 销售报表（关键词：报表、日报、销售数据、统计）
4. reconciliation - 对账（关键词：对账、核对、账单、交易记录）
5. policy_qa - 政策问答（关键词：规定、政策、怎么办、流程、SOP）
6. chitchat - 闲聊（问候、感谢、无关内容）
7. unknown - 无法识别

用户输入: {{query}}

请输出JSON格式：
{
  "intent": "意图代码",
  "confidence": 0.0-1.0,
  "entities": {"提取的实体": "值"},
  "reasoning": "判断理由（50字内）"
}
```

---

## 常见问题

### Q1: 导入后节点显示异常？
- 检查 Dify 版本是否兼容（建议 v0.6.0+）
- 确认所有引用的知识库、工具已提前创建
- 检查环境变量是否正确配置

### Q2: 工具调用失败？
- 验证 API 地址可访问
- 检查 API 密钥权限
- 查看 Dify 日志获取详细错误

### Q3: 知识库检索效果差？
- 调整分块大小和重叠
- 尝试不同的检索模式（向量/关键词/混合）
- 启用重排序模型
- 检查文档质量（是否扫描件、编码是否正确）

### Q4: 如何迁移到生产环境？
1. 在测试环境导出完整配置
2. 修改环境变量为生产地址
3. 在生产环境导入
4. 进行回归测试

---

## 安全注意事项

⚠️ **重要**：
- 不要将 `workflow-config.json` 提交到公开仓库
- API 密钥使用环境变量注入，不要硬编码
- 生产环境启用 HTTPS
- 定期轮换 API 密钥
- 敏感操作（如对账）增加二次确认

---

## 下一步

导入成功后，建议进行：
1. 构建测试集，验证各场景准确率
2. 配置监控告警
3. 建立知识库更新 SOP
4. 准备用户培训材料
