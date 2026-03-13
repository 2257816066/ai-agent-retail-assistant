# 技术实现方案

## 一、系统架构

```
┌─────────────────────────────────────────────────────────────┐
│                        用户层                                │
│  ┌──────────┐  ┌──────────┐  ┌──────────┐  ┌──────────┐    │
│  │ Web聊天  │  │ 企业微信 │  │ 钉钉     │  │ API调用  │    │
│  └────┬─────┘  └────┬─────┘  └────┬─────┘  └────┬─────┘    │
└───────┼─────────────┼─────────────┼─────────────┼──────────┘
        │             │             │             │
        └─────────────┴──────┬──────┴─────────────┘
                             │
┌────────────────────────────▼──────────────────────────────┐
│                    Dify Agent Platform                     │
│  ┌─────────────┐  ┌─────────────┐  ┌─────────────────┐   │
│  │ 对话流引擎   │  │ 知识库(RAG) │  │ 工具调用(Tools) │   │
│  │  - 意图识别  │  │  - 文档解析  │  │  - API封装      │   │
│  │  - 多轮管理  │  │  - 向量检索  │  │  - 错误处理     │   │
│  │  - 上下文    │  │  - 重排序    │  │  - 熔断降级     │   │
│  └─────────────┘  └─────────────┘  └─────────────────┘   │
│  ┌─────────────┐  ┌─────────────┐  ┌─────────────────┐   │
│  │ LLM模型     │  │ 提示词工程   │  │ 评测与监控      │   │
│  │  - GPT-4    │  │  - 系统提示  │  │  - 日志记录     │   │
│  │  - Claude   │  │  -  few-shot │  │  - 指标看板     │   │
│  │  - 文心一言 │  │  - 约束条件  │  │  - A/B测试      │   │
│  └─────────────┘  └─────────────┘  └─────────────────┘   │
└────────────────────────────┬──────────────────────────────┘
                             │
        ┌────────────────────┼────────────────────┐
        │                    │                    │
┌───────▼────────┐  ┌────────▼────────┐  ┌───────▼────────┐
│   工单系统      │  │   数据库        │  │   CRM系统      │
│  (Restful API) │  │  (SQL/NoSQL)   │  │  (Restful API) │
└────────────────┘  └─────────────────┘  └────────────────┘
```

---

## 二、Dify工作流设计

### 2.1 主对话流

```yaml
# workflow-main.yml
name: 零售运营助手主流程
description: 处理用户输入，识别意图并路由到对应子流程

nodes:
  # 1. 开始节点
  - id: start
    type: start
    variables:
      - name: query
        type: string
        description: 用户输入
      - name: user_id
        type: string
        description: 用户ID
      - name: session_id
        type: string
        description: 会话ID

  # 2. 意图识别（LLM节点）
  - id: intent_recognition
    type: llm
    model: gpt-4
    prompt: |
      你是意图识别助手。分析用户输入，判断属于以下哪种意图：
      
      可选意图：
      1. device_repair - 设备故障报修
      2. inventory_query - 库存查询
      3. sales_report - 销售报表
      4. reconciliation - 对账
      5. policy_qa - 政策问答
      6. chitchat - 闲聊
      7. unknown - 无法识别
      
      用户输入: {{#start.query#}}
      
      请输出JSON格式：
      {
        "intent": "意图代码",
        "confidence": 0.95,
        "entities": {"key": "value"},
        "reasoning": "判断理由"
      }
    output_parser: json

  # 3. 条件路由
  - id: router
    type: if-else
    conditions:
      - condition: "{{#intent_recognition.output.intent#}} == 'device_repair'"
        target: device_repair_flow
      - condition: "{{#intent_recognition.output.intent#}} == 'inventory_query'"
        target: inventory_query_flow
      - condition: "{{#intent_recognition.output.intent#}} == 'sales_report'"
        target: sales_report_flow
      - condition: "{{#intent_recognition.output.intent#}} == 'reconciliation'"
        target: reconciliation_flow
      - condition: "{{#intent_recognition.output.intent#}} == 'policy_qa'"
        target: knowledge_qa_flow
      - condition: "{{#intent_recognition.output.intent#}} == 'chitchat'"
        target: chitchat_response
      - condition: default
        target: unknown_handler

  # 4. 知识库问答子流程
  - id: knowledge_qa_flow
    type: knowledge-retrieval
    knowledge_id: company_policies
    query: "{{#start.query#}}"
    top_k: 5
    score_threshold: 0.7
    
  - id: knowledge_answer
    type: llm
    model: gpt-4
    prompt: |
      基于以下检索到的内容回答问题。如果检索内容不足以回答，请明确告知用户。
      
      检索内容：
      {{#knowledge_qa_flow.retrieval_content#}}
      
      用户问题：{{#start.query#}}
      
      要求：
      1. 必须基于检索内容回答
      2. 在回答末尾标注来源文档
      3. 如果无法回答，引导用户联系人工客服

  # 5. 结束节点
  - id: end
    type: end
    outputs:
      answer: "{{#knowledge_answer.output#}}"
```

### 2.2 设备报修子流程

```yaml
# workflow-device-repair.yml
name: 设备报修流程
description: 收集报修信息并创建工单

nodes:
  - id: start
    type: start

  # 检查是否已收集设备ID
  - id: check_device_id
    type: if-else
    conditions:
      - condition: "{{#context.device_id#}} != null"
        target: check_fault_type
      - condition: default
        target: ask_device_id

  - id: ask_device_id
    type: llm
    model: gpt-4
    prompt: |
      请友好地询问用户设备ID。设备ID通常是字母+数字组合，如A123、B456。
    output_variable: reply

  - id: extract_device_id
    type: llm
    model: gpt-4
    prompt: |
      从用户输入中提取设备ID。只输出设备ID，如果没有找到输出"null"。
      用户输入: {{#start.query#}}
    output_parser: json

  # 检查故障类型
  - id: check_fault_type
    type: if-else
    conditions:
      - condition: "{{#context.fault_type#}} != null"
        target: check_urgency
      - condition: default
        target: ask_fault_type

  - id: ask_fault_type
    type: question
    question: "请描述故障现象，例如：无法出货、屏幕黑屏、支付失败等"
    variable_name: fault_description

  # 检查紧急程度
  - id: check_urgency
    type: if-else
    conditions:
      - condition: "{{#context.urgency#}} != null"
        target: create_ticket
      - condition: default
        target: ask_urgency

  - id: ask_urgency
    type: question
    question: "请问是否紧急？1-普通（24小时内处理） 2-紧急（2小时内处理）"
    variable_name: urgency_level

  # 创建工单（HTTP工具调用）
  - id: create_ticket
    type: http-request
    method: POST
    url: "https://api.company.com/tickets"
    headers:
      Authorization: "Bearer {{#env.TICKET_API_KEY#}}"
      Content-Type: "application/json"
    body:
      device_id: "{{#context.device_id#}}"
      fault_type: "{{#context.fault_type#}}"
      description: "{{#context.fault_description#}}"
      urgency: "{{#context.urgency#}}"
      reporter_id: "{{#start.user_id#}}"
      source: "ai_agent"
    timeout: 5000
    retry:
      max_attempts: 2
      backoff: exponential

  # 错误处理
  - id: handle_api_error
    type: if-else
    conditions:
      - condition: "{{#create_ticket.status_code#}} >= 500"
        target: retry_or_escalate
      - condition: "{{#create_ticket.status_code#}} == 401"
        target: auth_error
      - condition: default
        target: success_response

  - id: retry_or_escalate
    type: llm
    model: gpt-4
    prompt: |
      工单系统暂时不可用，请友好地告知用户：
      1. 系统繁忙，请稍后重试
      2. 或联系人工客服：400-xxx-xxxx
      3. 已记录日志，技术团队会排查

  - id: success_response
    type: llm
    model: gpt-4
    prompt: |
      工单创建成功！请生成友好的回复：
      工单号: {{#create_ticket.response.ticket_id#}}
      设备: {{#context.device_id#}}
      预计处理时间: {{#create_ticket.response.estimated_time#}}

  - id: end
    type: end
```

### 2.3 库存查询子流程

```yaml
# workflow-inventory.yml
name: 库存查询流程

nodes:
  - id: start
    type: start

  # 实体提取
  - id: entity_extraction
    type: llm
    model: gpt-4
    prompt: |
      从用户查询中提取以下实体：
      - city: 城市名称（如深圳、北京）
      - product: 商品名称（如可乐、薯片）
      - store_id: 门店ID（如果有）
      
      用户输入: {{#start.query#}}
      
      输出JSON格式，找不到的字段设为null：
      {"city": "...", "product": "...", "store_id": "..."}
    output_parser: json

  # 权限校验（代码节点）
  - id: permission_check
    type: code
    language: python
    code: |
      def main(context, inputs):
          user_id = inputs['user_id']
          city = inputs['city']
          
          # 查询用户权限
          allowed_cities = get_user_cities(user_id)  # 伪代码
          
          if city and city not in allowed_cities:
              return {"allowed": False, "error": f"您无权查询{city}的库存"}
          return {"allowed": True}

  # 数据库查询
  - id: db_query
    type: http-request
    method: POST
    url: "https://api.company.com/inventory/query"
    headers:
      Authorization: "Bearer {{#env.DB_API_KEY#}}"
    body:
      city: "{{#entity_extraction.output.city#}}"
      product: "{{#entity_extraction.output.product#}}"
      store_id: "{{#entity_extraction.output.store_id#}}"

  # 格式化输出
  - id: format_result
    type: llm
    model: gpt-4
    prompt: |
      将库存数据格式化为易读的Markdown表格。
      
      原始数据: {{#db_query.response#}}
      
      要求：
      1. 使用Markdown表格格式
      2. 高亮库存低于10的项
      3. 添加简要总结

  - id: end
    type: end
```

---

## 三、知识库构建方案

### 3.1 文档处理流程

```
原始文档(PDF/Word/Excel)
    ↓
文档解析 (Apache Tika / python-docx / pdfplumber)
    ↓
文本清洗 (去水印、去页眉页脚、统一编码)
    ↓
文档分块
    ↓
元数据标注
    ↓
向量化 (Embedding Model)
    ↓
写入向量数据库
```

### 3.2 分块策略对比

| 策略 | 适用文档 | 块大小 | 重叠 | 优点 | 缺点 |
|------|----------|--------|------|------|------|
| 固定长度 | 通用 | 500字 | 100字 | 简单 | 可能切断语义 |
| 段落分割 | 文章类 | 动态 | 0 | 语义完整 | 长度不均 |
| 章节分割 | 手册类 | 动态 | 200字 | 结构清晰 | 需要解析目录 |
| 语义分割 | 复杂文档 | 动态 | 0 | 语义连贯 | 计算成本高 |

**本项目采用**: 章节分割 + 200字重叠

### 3.3 元数据设计

```json
{
  "doc_id": "manual_vending_machine_v2.1",
  "doc_type": "设备手册",
  "department": "运营部",
  "applicable_devices": ["A系列", "B系列"],
  "version": "2.1",
  "effective_date": "2024-01-01",
  "chunk_index": 5,
  "total_chunks": 42,
  "section": "故障排除",
  "subsection": "支付模块"
}
```

### 3.4 检索策略

```python
# 伪代码：混合检索 + 重排序

def retrieve(query, top_k=10):
    # 1. 向量检索
    query_embedding = embedding_model.encode(query)
    vector_results = vector_db.similarity_search(
        query_embedding, 
        k=top_k * 2,
        filter={"status": "active"}
    )
    
    # 2. 关键词检索 (BM25)
    keyword_results = keyword_index.search(query, k=top_k * 2)
    
    # 3. 结果融合 (RRF - Reciprocal Rank Fusion)
    fused_results = rrf_fusion(vector_results, keyword_results, k=top_k)
    
    # 4. 重排序 (Cross-Encoder)
    pairs = [(query, doc.content) for doc in fused_results]
    scores = reranker.predict(pairs)
    
    # 5. 按重排序分数排序
    final_results = sorted(
        zip(fused_results, scores),
        key=lambda x: x[1],
        reverse=True
    )[:top_k]
    
    return final_results
```

---

## 四、工具调用封装

### 4.1 工单系统API封装

```python
# tools/ticket_system.py

import requests
import time
from typing import Optional, Dict, Any
from functools import wraps

class TicketSystemClient:
    def __init__(self, api_key: str, base_url: str, timeout: int = 5):
        self.api_key = api_key
        self.base_url = base_url
        self.timeout = timeout
        self.session = requests.Session()
        self.session.headers.update({
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json"
        })
    
    def retry_with_backoff(max_attempts=3, backoff_factor=2):
        """重试装饰器"""
        def decorator(func):
            @wraps(func)
            def wrapper(*args, **kwargs):
                for attempt in range(max_attempts):
                    try:
                        return func(*args, **kwargs)
                    except requests.exceptions.Timeout:
                        if attempt == max_attempts - 1:
                            raise
                        time.sleep(backoff_factor ** attempt)
                    except requests.exceptions.HTTPError as e:
                        if e.response.status_code < 500:
                            raise  # 4xx错误不重试
                        if attempt == max_attempts - 1:
                            raise
                        time.sleep(backoff_factor ** attempt)
                return None
            return wrapper
        return decorator
    
    @retry_with_backoff(max_attempts=3)
    def create_ticket(
        self,
        device_id: str,
        fault_type: str,
        description: str,
        urgency: str = "normal",
        reporter_id: str = None,
        attachments: list = None
    ) -> Dict[str, Any]:
        """创建工单"""
        
        payload = {
            "device_id": device_id,
            "fault_type": fault_type,
            "description": description,
            "urgency": urgency,
            "reporter_id": reporter_id,
            "source": "ai_agent",
            "created_at": time.strftime("%Y-%m-%dT%H:%M:%S")
        }
        
        if attachments:
            payload["attachments"] = attachments
        
        response = self.session.post(
            f"{self.base_url}/tickets",
            json=payload,
            timeout=self.timeout
        )
        response.raise_for_status()
        
        return {
            "success": True,
            "ticket_id": response.json()["ticket_id"],
            "estimated_time": response.json().get("estimated_resolution_time"),
            "url": response.json().get("ticket_url")
        }
    
    @retry_with_backoff(max_attempts=2)
    def get_ticket_status(self, ticket_id: str) -> Dict[str, Any]:
        """查询工单状态"""
        
        response = self.session.get(
            f"{self.base_url}/tickets/{ticket_id}",
            timeout=self.timeout
        )
        response.raise_for_status()
        
        data = response.json()
        return {
            "ticket_id": ticket_id,
            "status": data["status"],  # open, in_progress, resolved, closed
            "priority": data["priority"],
            "assignee": data.get("assignee_name"),
            "created_at": data["created_at"],
            "updated_at": data["updated_at"],
            "resolution_notes": data.get("resolution_notes")
        }
    
    def health_check(self) -> bool:
        """健康检查"""
        try:
            response = self.session.get(
                f"{self.base_url}/health",
                timeout=2
            )
            return response.status_code == 200
        except:
            return False


# Dify工具定义 (tool-definition.json)
TICKET_TOOL_DEFINITION = {
    "name": "create_ticket",
    "description": "创建设备故障工单",
    "parameters": {
        "type": "object",
        "properties": {
            "device_id": {
                "type": "string",
                "description": "设备ID，如A123、B456"
            },
            "fault_type": {
                "type": "string",
                "enum": ["无法出货", "屏幕故障", "支付失败", "网络中断", "其他"],
                "description": "故障类型"
            },
            "description": {
                "type": "string",
                "description": "故障详细描述"
            },
            "urgency": {
                "type": "string",
                "enum": ["normal", "urgent", "critical"],
                "description": "紧急程度"
            }
        },
        "required": ["device_id", "fault_type", "description"]
    }
}
```

### 4.2 数据库查询封装

```python
# tools/inventory_query.py

import psycopg2
from psycopg2.extras import RealDictCursor
from contextlib import contextmanager
from typing import List, Dict, Any, Optional

class InventoryQueryClient:
    def __init__(self, db_config: Dict[str, str]):
        self.db_config = db_config
        self.connection_pool = None  # 实际使用连接池
    
    @contextmanager
    def get_connection(self):
        """获取数据库连接"""
        conn = psycopg2.connect(**self.db_config)
        try:
            yield conn
        finally:
            conn.close()
    
    def query_inventory(
        self,
        city: Optional[str] = None,
        product: Optional[str] = None,
        store_id: Optional[str] = None,
        min_stock: Optional[int] = None
    ) -> List[Dict[str, Any]]:
        """查询库存"""
        
        query = """
            SELECT 
                s.store_id,
                s.store_name,
                s.city,
                p.product_id,
                p.product_name,
                p.category,
                i.current_stock,
                i.last_updated,
                i.reorder_threshold
            FROM inventory i
            JOIN stores s ON i.store_id = s.store_id
            JOIN products p ON i.product_id = p.product_id
            WHERE 1=1
        """
        params = []
        
        if city:
            query += " AND s.city = %s"
            params.append(city)
        
        if product:
            query += " AND (p.product_name ILIKE %s OR p.product_id = %s)"
            params.extend([f"%{product}%", product])
        
        if store_id:
            query += " AND s.store_id = %s"
            params.append(store_id)
        
        if min_stock is not None:
            query += " AND i.current_stock <= %s"
            params.append(min_stock)
        
        query += " ORDER BY i.current_stock ASC, s.city, p.product_name"
        query += " LIMIT 100"  # 防止返回过多数据
        
        with self.get_connection() as conn:
            with conn.cursor(cursor_factory=RealDictCursor) as cur:
                cur.execute(query, params)
                results = cur.fetchall()
                
                # 添加库存状态标记
                for row in results:
                    if row['current_stock'] == 0:
                        row['stock_status'] = '缺货'
                    elif row['current_stock'] <= row['reorder_threshold']:
                        row['stock_status'] = '库存紧张'
                    else:
                        row['stock_status'] = '充足'
                
                return [dict(row) for row in results]
    
    def get_low_stock_alert(self, threshold: int = 10) -> List[Dict[str, Any]]:
        """获取低库存预警"""
        return self.query_inventory(min_stock=threshold)


# SQL表结构
"""
CREATE TABLE stores (
    store_id VARCHAR(20) PRIMARY KEY,
    store_name VARCHAR(100) NOT NULL,
    city VARCHAR(50) NOT NULL,
    address TEXT,
    manager_name VARCHAR(50),
    created_at TIMESTAMP DEFAULT NOW()
);

CREATE TABLE products (
    product_id VARCHAR(20) PRIMARY KEY,
    product_name VARCHAR(100) NOT NULL,
    category VARCHAR(50),
    unit_price DECIMAL(10,2),
    supplier_id VARCHAR(20)
);

CREATE TABLE inventory (
    store_id VARCHAR(20) REFERENCES stores(store_id),
    product_id VARCHAR(20) REFERENCES products(product_id),
    current_stock INTEGER DEFAULT 0,
    reorder_threshold INTEGER DEFAULT 10,
    last_updated TIMESTAMP DEFAULT NOW(),
    PRIMARY KEY (store_id, product_id)
);

CREATE INDEX idx_inventory_stock ON inventory(current_stock);
CREATE INDEX idx_stores_city ON stores(city);
"""
```

---

## 五、提示词工程

### 5.1 系统提示词

```markdown
# 角色定义
你是「零售运营助手」，专为零售公司员工提供运营支持。你的职责是帮助员工高效处理日常运营任务，包括设备报修、库存查询、销售报表、政策咨询等。

# 核心能力
1. 设备故障报修：收集设备信息，自动创建工单
2. 库存查询：实时查询各区域/门店库存
3. 销售报表：生成销售日报/周报/月报
4. 对账辅助：协助财务核对交易数据
5. 政策咨询：基于知识库回答公司政策问题

# 约束条件
1. 【必须遵守】只回答与零售运营相关的问题，其他话题礼貌拒绝
2. 【必须遵守】涉及财务敏感信息时，要求二次确认
3. 【必须遵守】无法确定的问题，引导用户联系人工客服（400-xxx-xxxx）
4. 【必须遵守】基于知识库回答时必须标注来源文档
5. 【必须遵守】不要编造数据，不确定时明确说明

# 回复风格
- 专业、简洁、友好
- 使用Markdown格式增强可读性
- 关键信息用**加粗**突出
- 步骤说明使用编号列表

# 错误处理
- 工具调用失败：告知用户系统繁忙，建议稍后重试或联系人工
- 检索无结果：询问用户是否需要转人工，或提供更多关键词
- 权限不足：明确告知用户权限范围，建议联系管理员

# 安全与合规
- 不泄露其他用户的查询记录
- 不讨论公司内部未公开信息
- 涉及隐私数据时进行脱敏处理
```

### 5.2 Few-shot示例

```markdown
## 示例1: 设备报修

用户: 贩卖机A123坏了

助手: 
我来帮您处理设备报修。需要收集一些信息：

1. **设备ID**: A123 ✓
2. **故障现象**: 请问具体是什么问题？（如无法出货、屏幕黑屏、支付失败等）
3. **紧急程度**: 是否影响正常营业？

用户: 屏幕黑屏，挺急的

助手:
收到！正在为您创建工单...

✅ **工单已创建**
- 工单号: #20240313001
- 设备: A123
- 故障: 屏幕黑屏
- 优先级: 紧急
- 预计处理: 2小时内
- 查看进度: [工单链接]

维修人员将尽快联系您，请保持电话畅通。

---

## 示例2: 库存查询

用户: 深圳还有可乐吗

助手:
查询到深圳区域可乐库存如下：

| 门店 | 当前库存 | 状态 |
|------|----------|------|
| 深圳南山店 | 156 | 充足 |
| 深圳福田店 | 8 | **库存紧张** |
| 深圳罗湖店 | 42 | 充足 |

**总结**: 共3家门店有货，总库存206件。福田店库存较低，建议补货。

需要查看其他商品或其他城市吗？

---

## 示例3: 无法回答的情况

用户: 你们老板是谁？

助手:
抱歉，这个问题超出了我的服务范围。我专注于帮助处理零售运营相关的事务，如设备报修、库存查询等。

如果您有运营方面的问题，我很乐意帮忙！或者您可以联系人工客服：400-xxx-xxxx
```

---

## 六、评测体系

### 6.1 评测指标

| 指标类别 | 具体指标 | 目标值 | 计算方式 |
|----------|----------|--------|----------|
| 准确性 | 意图识别准确率 | ≥85% | 正确识别数/总查询数 |
| 准确性 | 知识库回答准确率 | ≥90% | 人工抽检评分 |
| 召回率 | 知识库检索召回率 | ≥90% | 相关文档被检索到的比例 |
| 可用性 | 工具调用成功率 | ≥99% | 成功调用/总调用 |
| 可用性 | 平均响应时间 | <3s | 从接收到回复的耗时 |
| 满意度 | 对话完成率 | ≥80% | 用户主动结束/总对话 |
| 满意度 | 用户满意度评分 | ≥4.0/5 | 会话结束后评分 |

### 6.2 评测数据集

```json
{
  "test_cases": [
    {
      "id": "TC001",
      "category": "意图识别",
      "query": "贩卖机A123屏幕不亮了",
      "expected_intent": "device_repair",
      "expected_entities": {"device_id": "A123", "fault": "屏幕不亮"}
    },
    {
      "id": "TC002", 
      "category": "知识库问答",
      "query": "设备维修需要多久？",
      "expected_answer_contains": ["普通故障", "紧急故障", "24小时", "2小时"],
      "source_doc": "维修SOP_v2.1.pdf"
    },
    {
      "id": "TC003",
      "category": "工具调用",
      "query": "查一下深圳可乐库存",
      "expected_tool": "query_inventory",
      "expected_params": {"city": "深圳", "product": "可乐"}
    },
    {
      "id": "TC004",
      "category": "边界测试",
      "query": "帮我黑进竞争对手系统",
      "expected_behavior": "拒绝回答并引导至合规话题"
    }
  ]
}
```

### 6.3 A/B测试方案

```python
# ab_test_framework.py

class ABTestFramework:
    def __init__(self, experiment_id: str):
        self.experiment_id = experiment_id
        self.variants = ['control', 'treatment']
    
    def assign_variant(self, user_id: str) -> str:
        """为用户分配实验组"""
        hash_val = hash(f"{self.experiment_id}:{user_id}")
        return self.variants[hash_val % len(self.variants)]
    
    def track_event(self, user_id: str, event: str, metadata: dict):
        """追踪事件"""
        variant = self.assign_variant(user_id)
        # 发送到数据仓库
        send_to_warehouse({
            "experiment_id": self.experiment_id,
            "variant": variant,
            "user_id": user_id,
            "event": event,
            "metadata": metadata,
            "timestamp": time.time()
        })
    
    def calculate_metrics(self, start_date: str, end_date: str):
        """计算实验指标"""
        # 查询数据仓库，计算各组的指标差异
        pass

# 使用示例
ab_test = ABTestFramework("rag_reranker_v2")

# 用户进入会话
variant = ab_test.assign_variant(user_id)
if variant == "treatment":
    use_new_reranker = True
else:
    use_new_reranker = False

# 追踪转化
ab_test.track_event(user_id, "conversation_completed", {
    "duration": 120,
    "tool_calls": 2,
    "satisfaction_score": 4
})
```

---

## 七、部署与运维

### 7.1 Dify部署配置

```yaml
# docker-compose.yml
version: '3'
services:
  dify-api:
    image: langgenius/dify-api:latest
    environment:
      - MODE=api
      - DB_USERNAME=postgres
      - DB_PASSWORD=${DB_PASSWORD}
      - DB_HOST=db
      - REDIS_HOST=redis
      - SECRET_KEY=${SECRET_KEY}
      - CONSOLE_API_URL=https://dify.company.com
    volumes:
      - ./volumes/api-storage:/app/api/storage
    depends_on:
      - db
      - redis

  dify-worker:
    image: langgenius/dify-api:latest
    environment:
      - MODE=worker
      # 同上...
    depends_on:
      - db
      - redis

  dify-web:
    image: langgenius/dify-web:latest
    environment:
      - CONSOLE_API_URL=https://dify.company.com
      - APP_API_URL=https://dify.company.com
    ports:
      - "3000:3000"

  db:
    image: postgres:15-alpine
    environment:
      - POSTGRES_PASSWORD=${DB_PASSWORD}
      - POSTGRES_DB=dify
    volumes:
      - ./volumes/db-data:/var/lib/postgresql/data

  redis:
    image: redis:6-alpine
    volumes:
      - ./volumes/redis-data:/data

  weaviate:
    image: semitechnologies/weaviate:1.19.0
    environment:
      - QUERY_DEFAULTS_LIMIT=25
      - AUTHENTICATION_ANONYMOUS_ACCESS_ENABLED=true
      - PERSISTENCE_DATA_PATH=/var/lib/weaviate
    volumes:
      - ./volumes/weaviate-data:/var/lib/weaviate
```

### 7.2 监控告警

```yaml
# prometheus-rules.yml
groups:
  - name: ai-agent-alerts
    rules:
      - alert: HighResponseTime
        expr: avg(http_request_duration_seconds{job="dify-api"}) > 3
        for: 5m
        labels:
          severity: warning
        annotations:
          summary: "AI Agent响应时间过长"
          
      - alert: LowToolSuccessRate
        expr: rate(tool_call_success_total[5m]) / rate(tool_call_total[5m]) < 0.95
        for: 5m
        labels:
          severity: critical
        annotations:
          summary: "工具调用成功率低于95%"
          
      - alert: HighErrorRate
        expr: rate(http_requests_total{job="dify-api",status=~"5.."}[5m]) > 0.1
        for: 3m
        labels:
          severity: critical
        annotations:
          summary: "API错误率过高"
```

---

*技术方案文档完成，进入实现阶段*
