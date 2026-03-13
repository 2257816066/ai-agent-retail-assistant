# 快速开始指南

## 📦 项目结构

```
ai-agent-project/
├── 📄 面试文档/
│   ├── interview-script.md      # ⭐ 面试稿（必背）
│   ├── 01-prd.md                # 需求分析
│   ├── 02-technical-design.md   # 技术方案
│   ├── 03-test-report.md        # 测试报告
│   └── 04-summary.md            # 项目总结
│
├── 💻 代码实现/
│   ├── tools/
│   │   ├── ticket_system.py     # 工单系统封装
│   │   └── inventory_query.py   # 库存查询工具
│   ├── knowledge-base/
│   │   └── document-processor.py # 文档处理
│   └── evaluation/
│       └── evaluate.py          # 自动化评测
│
├── ⚙️ Dify配置/
│   ├── workflow-config.json     # 工作流配置
│   ├── prompts/
│   │   ├── system-prompt.md     # 系统提示词
│   │   └── intent-recognition.md # 意图识别
│   └── IMPORT_GUIDE.md          # 导入指南
│
├── 🚀 部署配置/
│   ├── docker-compose.yml       # Docker部署
│   ├── .env.example             # 环境变量模板
│   └── monitoring/              # 监控配置
│
└── 🌐 展示页面/
    └── showcase/
        └── index.html           # 作品展示页
```

---

## 🎯 面试前准备（30分钟）

### 1. 背诵面试稿
```bash
# 打开面试稿
cat interview-script.md

# 重点背诵：
# - 自我介绍（1-2分钟）
# - 三个核心场景
# - 两个技术亮点
# - 关键数据（80%、30秒、35%）
```

### 2. 启动展示页面
```bash
cd showcase
python3 -m http.server 8080
# 浏览器访问 http://localhost:8080
```

### 3. 快速复习要点
```bash
cat 04-summary.md
```

---

## 🚀 部署Dify（可选）

### 步骤1: 配置环境
```bash
# 复制环境变量模板
cp .env.example .env

# 编辑.env文件，填入你的API密钥
vim .env
```

### 步骤2: 启动服务
```bash
# 启动所有服务
docker-compose up -d

# 查看状态
docker-compose ps

# 查看日志
docker-compose logs -f dify-api
```

### 步骤3: 导入工作流
1. 访问 http://localhost:3000
2. 注册/登录账号
3. 创建应用 → 工作流编排
4. 右上角「...」→ 导入YAML/JSON
5. 选择 `dify-config/workflow-config.json`
6. 配置环境变量（设置→环境变量）

详细步骤见: `dify-config/IMPORT_GUIDE.md`

---

## 📊 运行评测

```bash
cd evaluation

# 创建测试数据集
cat > test_dataset.json << 'EOF'
{
  "test_cases": [
    {
      "id": "TC001",
      "category": "意图识别",
      "query": "贩卖机A123坏了",
      "expected_intent": "device_repair"
    }
  ]
}
EOF

# 运行评测
python3 evaluate.py
```

---

## 🎤 面试话术速记

### 开场（30秒）
> "我独立完成了一个基于Dify的零售运营智能助手，覆盖设备报修、库存查询等场景，把工单时间从5分钟降到30秒，覆盖80%日常咨询。"

### 技术亮点（选2个讲）
1. **RAG优化**: "混合检索+重排序，准确率从65%提升到91%"
2. **工具稳定性**: "熔断降级+重试，成功率99.5%"
3. **可控性**: "提示词约束+来源标注，幻觉基本为零"

### 成果数据（必背）
- 覆盖率: 80%
- 效率提升: 5分钟→30秒（10倍）
- 满意度: +35%
- 成本节省: ¥8000/月

---

## 📱 展示页面使用

### 本地预览
```bash
cd showcase
python3 -m http.server 8080
# 访问 http://localhost:8080
```

### 在线部署
```bash
# 方式1: GitHub Pages
git add .
git commit -m "Add AI Agent project"
git push origin main

# 方式2: Vercel
npm i -g vercel
vercel --prod
```

---

## ❓ 常见问题

**Q: 没有Dify账号怎么办？**
A: 展示页面是静态HTML，可以直接演示，不需要真实后端。

**Q: 面试官问代码细节？**
A: 重点看 `tools/ticket_system.py` 的熔断机制和 `knowledge-base/document-processor.py` 的分块策略。

**Q: 如何证明项目真实性？**
A: 展示页面有交互演示，代码有完整注释，文档有详细数据。

---

## 📞 联系方式

如有问题，随时联系。

**祝面试顺利！** 🎉
