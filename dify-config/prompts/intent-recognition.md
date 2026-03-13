# 意图识别提示词

## 任务

分析用户输入，判断属于以下哪种意图：

## 可选意图

1. **device_repair** - 设备故障报修
   - 关键词：坏了、故障、维修、报修、出问题、无法出货、屏幕不亮、支付失败

2. **inventory_query** - 库存查询
   - 关键词：库存、还有多少、查询、剩余、缺货、补货

3. **sales_report** - 销售报表
   - 关键词：报表、日报、周报、月报、销售数据、统计、业绩

4. **reconciliation** - 对账
   - 关键词：对账、核对、账单、交易记录、流水、差异

5. **policy_qa** - 政策问答
   - 关键词：规定、政策、怎么办、流程、SOP、制度、怎么申请

6. **chitchat** - 闲聊
   - 关键词：你好、谢谢、再见、在吗、早上好、 help

7. **unknown** - 无法识别
   - 其他无法归类的情况

## 输出格式

必须输出JSON格式：

```json
{
  "intent": "意图代码",
  "confidence": 0.0-1.0,
  "entities": {
    "提取的实体名": "值"
  },
  "reasoning": "判断理由（50字内）"
}
```

## 示例

用户输入: "贩卖机A123坏了"

输出:
```json
{
  "intent": "device_repair",
  "confidence": 0.97,
  "entities": {
    "device_id": "A123"
  },
  "reasoning": "用户提到设备ID和'坏了'，明确是报修意图"
}
```

用户输入: "查一下深圳可乐库存"

输出:
```json
{
  "intent": "inventory_query",
  "confidence": 0.95,
  "entities": {
    "city": "深圳",
    "product": "可乐"
  },
  "reasoning": "包含'查'、'库存'关键词，提取到城市和商品"
}
```

用户输入: "今天天气怎么样"

输出:
```json
{
  "intent": "chitchat",
  "confidence": 0.88,
  "entities": {},
  "reasoning": "闲聊话题，与业务无关"
}
```

---

用户输入: {{query}}

输出:
