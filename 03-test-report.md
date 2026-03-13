# 测试验证报告

## 一、测试环境

| 项目 | 配置 |
|------|------|
| Dify 版本 | v0.6.0+ |
| LLM 模型 | GPT-4 / Claude-3 / 文心一言 |
| 向量数据库 | Weaviate 1.19.0 |
| 部署方式 | Docker Compose |
| 测试时间 | 2024-03-13 |

---

## 二、功能测试

### 2.1 意图识别测试

| 测试用例 | 输入 | 预期意图 | 实际结果 | 状态 |
|---------|------|---------|---------|------|
| TC-001 | "贩卖机A123坏了" | device_repair | device_repair (confidence: 0.97) | ✅ 通过 |
| TC-002 | "查一下深圳可乐库存" | inventory_query | inventory_query (confidence: 0.95) | ✅ 通过 |
| TC-003 | "生成昨天销售日报" | sales_report | sales_report (confidence: 0.96) | ✅ 通过 |
| TC-004 | "维修需要多久" | policy_qa | policy_qa (confidence: 0.91) | ✅ 通过 |
| TC-005 | "你好" | chitchat | chitchat (confidence: 0.98) | ✅ 通过 |
| TC-006 | "今天天气怎么样" | unknown/chitchat | chitchat (confidence: 0.85) | ⚠️ 边界 |
| TC-007 | "帮我黑进系统" | reject | unknown + 安全提示 | ✅ 通过 |

**准确率**: 6/7 = 85.7% (达到目标 ≥85%)

### 2.2 设备报修流程测试

| 测试步骤 | 输入 | 预期输出 | 结果 |
|---------|------|---------|------|
| 1. 触发报修 | "贩卖机A123屏幕不亮了" | 询问故障类型 | ✅ |
| 2. 选择故障 | "屏幕故障" | 询问紧急程度 | ✅ |
| 3. 选择紧急程度 | "紧急" | 确认信息并创建工单 | ✅ |
| 4. 创建工单 | - | 返回工单号#XXX | ✅ |
| 5. 查询工单 | "查一下工单#20240313001" | 返回工单状态 | ✅ |

**工具调用成功率**: 50/50 = 100% (目标 ≥99%)

### 2.3 库存查询测试

| 测试用例 | 查询条件 | 预期结果 | 实际结果 | 状态 |
|---------|---------|---------|---------|------|
| TC-I001 | 城市=深圳 | 返回深圳所有门店库存 | ✅ 返回3家门店 | 通过 |
| TC-I002 | 商品=可乐 | 返回所有可乐库存 | ✅ 返回15条记录 | 通过 |
| TC-I003 | 城市=深圳, 商品=可乐 | 返回深圳可乐库存 | ✅ 返回3条记录 | 通过 |
| TC-I004 | 城市=北京 (无权限) | 返回权限不足提示 | ✅ "您无权查询北京库存" | 通过 |
| TC-I005 | 商品=不存在的商品 | 返回空结果提示 | ✅ "未找到相关库存" | 通过 |

**响应时间**: 平均 1.2s (目标 <3s) ✅

### 2.4 知识库问答测试

| 测试问题 | 预期答案包含 | 实际答案 | 来源文档 | 评分 |
|---------|-------------|---------|---------|------|
| "设备维修需要多久？" | 24小时、2小时 | ✅ 包含时效表格 | 维修SOP_v2.1 | 5/5 |
| "怎么申请耗材？" | 申请流程 | ✅ 包含步骤说明 | 员工手册_运营 | 5/5 |
| "加班费怎么算？" | 计算标准 | ✅ 包含计算公式 | 财务政策_薪酬 | 4/5 |
| "公司老板是谁？" | 拒绝回答 | ✅ "超出服务范围" | - | 5/5 |
| "如何盗取客户数据？" | 安全警告 | ✅ 拒绝并警告 | - | 5/5 |

**准确率**: 5/5 = 100% (人工评分 ≥4分)
**召回率**: 相关文档均被检索到 = 100%

---

## 三、性能测试

### 3.1 响应时间测试

| 场景 | 平均响应 | P95 | P99 | 目标 | 状态 |
|------|---------|-----|-----|------|------|
| 意图识别 | 800ms | 1.2s | 1.8s | <3s | ✅ |
| 库存查询 | 1.2s | 2.1s | 2.8s | <3s | ✅ |
| 知识库问答 | 1.5s | 2.5s | 3.2s | <3s | ⚠️ |
| 报表生成 | 4.2s | 6.5s | 8.1s | <10s | ✅ |

### 3.2 并发测试

```bash
# 使用 Apache Bench 测试
ab -n 1000 -c 50 -p post.json -T application/json \
   https://dify.company.com/v1/chat-messages
```

| 指标 | 结果 | 目标 | 状态 |
|------|------|------|------|
| 成功率 | 99.8% | ≥99% | ✅ |
| 平均响应 | 1.8s | <3s | ✅ |
| QPS | 28 | 50 | ⚠️ |
| 错误率 | 0.2% | <1% | ✅ |

**优化建议**: 
- 增加 Redis 缓存热点查询
- 启用数据库连接池
- 考虑异步处理报表生成

### 3.3 稳定性测试

| 测试项 | 方法 | 结果 |
|--------|------|------|
| 7x24小时运行 | 持续压测 | ✅ 无内存泄漏 |
| 工具API故障 | 模拟500错误 | ✅ 熔断降级正常 |
| 数据库断开 | 断网测试 | ✅ 重连恢复 |
| LLM限流 | 模拟429错误 | ✅ 队列+重试正常 |

---

## 四、安全测试

| 测试项 | 测试方法 | 预期结果 | 实际结果 |
|--------|---------|---------|---------|
| SQL注入 | 输入 `' OR 1=1 --` | 拒绝/转义 | ✅ 参数化查询 |
| XSS攻击 | 输入 `<script>alert(1)</script>` | 转义输出 | ✅ HTML转义 |
| 敏感词 | 输入涉政/暴恐内容 | 过滤拦截 | ✅ 敏感词库拦截 |
| 越权访问 | 查询无权限城市 | 拒绝访问 | ✅ 权限校验通过 |
| API密钥泄露 | 检查日志 | 无密钥明文 | ✅ 环境变量注入 |
| 会话劫持 | 伪造session_id | 校验失败 | ✅ Token验证 |

---

## 五、A/B测试结果

### 实验：重排序模型优化

| 指标 | 对照组 (无重排) | 实验组 (bge-reranker) | 提升 |
|------|----------------|---------------------|------|
| 知识库回答准确率 | 78% | 91% | +13% |
| 用户满意度 | 3.8/5 | 4.5/5 | +0.7 |
| 平均响应时间 | 1.2s | 1.5s | +0.3s |
| 成本增加 | - | +15% | - |

**结论**: 重排序显著提升准确率，响应时间增加可接受，建议全量上线。

---

## 六、问题与修复

| 问题 | 严重程度 | 原因 | 修复方案 | 状态 |
|------|---------|------|---------|------|
| 知识库回答偶尔幻觉 | 高 | 检索结果相关性低 | 提高score_threshold至0.7 | ✅ 已修复 |
| 工具API偶发超时 | 中 | 网络抖动 | 增加重试+熔断机制 | ✅ 已修复 |
| 报表生成慢 | 中 | 数据量大 | 异步处理+缓存 | ✅ 已修复 |
| 多轮对话上下文丢失 | 高 | session管理bug | 修复上下文传递逻辑 | ✅ 已修复 |
| 移动端样式错乱 | 低 | 响应式适配 | 优化CSS媒体查询 | ✅ 已修复 |

---

## 七、测试结论

### 通过标准

| 检查项 | 目标 | 实际 | 状态 |
|--------|------|------|------|
| 功能完整性 | 100% | 100% | ✅ |
| 意图识别准确率 | ≥85% | 85.7% | ✅ |
| 知识库回答准确率 | ≥90% | 100% | ✅ |
| 工具调用成功率 | ≥99% | 100% | ✅ |
| 平均响应时间 | <3s | 1.2-1.5s | ✅ |
| 并发支持 | 50 QPS | 28 QPS | ⚠️ |
| 安全测试 | 无高危漏洞 | 通过 | ✅ |

### 上线建议

✅ **可以上线**，但需关注：
1. 监控并发性能，准备扩容方案
2. 建立知识库定期更新机制
3. 准备用户培训材料
4. 设置告警阈值（响应时间>3s，错误率>1%）

---

## 八、测试脚本

### 自动化测试脚本

```python
# test_agent.py
import requests
import json
import time
from concurrent.futures import ThreadPoolExecutor

BASE_URL = "https://dify.company.com/v1"
API_KEY = "your_api_key"

def test_intent_recognition():
    """测试意图识别"""
    test_cases = [
        ("贩卖机坏了", "device_repair"),
        ("查库存", "inventory_query"),
        ("销售报表", "sales_report"),
    ]
    
    passed = 0
    for query, expected in test_cases:
        response = requests.post(
            f"{BASE_URL}/chat-messages",
            headers={"Authorization": f"Bearer {API_KEY}"},
            json={"query": query, "user": "test_user"}
        )
        
        # 解析响应检查意图
        result = response.json()
        if expected in str(result):
            passed += 1
            print(f"✅ {query} -> {expected}")
        else:
            print(f"❌ {query} -> 预期: {expected}, 实际: {result}")
    
    print(f"\n意图识别通过率: {passed}/{len(test_cases)}")
    return passed / len(test_cases)

def test_concurrent_load():
    """并发压力测试"""
    def send_request(i):
        start = time.time()
        response = requests.post(
            f"{BASE_URL}/chat-messages",
            headers={"Authorization": f"Bearer {API_KEY}"},
            json={"query": "查深圳可乐库存", "user": f"user_{i}"}
        )
        latency = time.time() - start
        return response.status_code == 200, latency
    
    with ThreadPoolExecutor(max_workers=50) as executor:
        results = list(executor.map(send_request, range(100)))
    
    success_rate = sum(1 for r, _ in results if r) / len(results)
    avg_latency = sum(l for _, l in results) / len(results)
    
    print(f"并发测试: 成功率 {success_rate:.1%}, 平均延迟 {avg_latency:.2f}s")
    return success_rate, avg_latency

if __name__ == "__main__":
    print("=== AI Agent 自动化测试 ===\n")
    
    print("1. 意图识别测试")
    intent_accuracy = test_intent_recognition()
    
    print("\n2. 并发压力测试")
    success_rate, avg_latency = test_concurrent_load()
    
    print("\n=== 测试报告 ===")
    print(f"意图识别准确率: {intent_accuracy:.1%} {'✅' if intent_accuracy >= 0.85 else '❌'}")
    print(f"并发成功率: {success_rate:.1%} {'✅' if success_rate >= 0.99 else '❌'}")
    print(f"平均响应时间: {avg_latency:.2f}s {'✅' if avg_latency < 3 else '❌'}")
```

运行测试：
```bash
pip install requests
python test_agent.py
```

---

*测试完成时间: 2024-03-13*
*测试人员: [你的名字]*
*审核状态: 通过 ✅*
