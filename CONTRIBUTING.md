# 贡献指南

感谢你考虑为 DownInfoAssistant 做贡献！

---

## 📋 目录

- [行为准则](#行为准则)
- [如何贡献](#如何贡献)
- [开发环境设置](#开发环境设置)
- [代码规范](#代码规范)
- [提交规范](#提交规范)
- [Pull Request 流程](#pull-request-流程)
- [项目结构](#项目结构)

---

## 行为准则

- 尊重所有贡献者
- 建设性的讨论和反馈
- 专注于对项目最有利的事情

---

## 如何贡献

### 报告 Bug

1. 在 [Issues](https://github.com/your-username/DownInfoAssistant/issues) 中搜索是否已有相同问题
2. 如果没有，创建新 Issue，包含：
   - 清晰的标题
   - 复现步骤
   - 期望行为
   - 实际行为
   - 截图（如有帮助）
   - 环境信息（操作系统、浏览器版本等）

### 提出新功能

1. 在 Issues 中描述你的想法
2. 讨论功能的必要性和实现方式
3. 达成共识后开始开发

### 提交代码

1. Fork 项目
2. 创建功能分支
3. 编写代码和测试
4. 提交 Pull Request

---

## 开发环境设置

### 前置要求

- Python 3.9+
- Node.js 18+
- Git

### 步骤

```bash
# 1. Fork 并克隆项目
git clone https://github.com/YOUR_USERNAME/DownInfoAssistant.git
cd DownInfoAssistant

# 2. 添加上游仓库
git remote add upstream https://github.com/original-owner/DownInfoAssistant.git

# 3. 安装后端依赖
pip install -r backend/requirements.txt

# 4. 安装前端依赖
cd frontend && npm install && cd ..

# 5. 创建配置文件（如需要）
cp .env.example .env

# 6. 启动开发服务器
cd frontend && npm run dev
```

---

## 代码规范

### Python

遵循 [PEP 8](https://pep8.org/) 规范：

```python
# 好的例子
def fetch_price_data(date: str, sources: List[str] = None) -> dict:
    """获取指定日期的价格数据"""
    if sources is None:
        sources = ["cn_down", "cfd", "downmall"]
    # ...
```

- 使用类型注解
- 编写文档字符串
- 单行不超过 88 字符
- 使用 4 空格缩进

### TypeScript/React

遵循项目的 ESLint 和 Prettier 配置：

```typescript
// 好的例子
interface PriceCardProps {
  label: string;
  price: number;
  change: number;
}

export function PriceCard({ label, price, change }: PriceCardProps) {
  return (
    <div className="p-4 rounded-lg border border-border">
      <div className="text-sm text-text-muted">{label}</div>
      <div className="text-2xl font-bold text-primary">¥{price.toFixed(2)}</div>
    </div>
  );
}
```

- 使用函数组件和 Hooks
- Props 必须有类型定义
- 使用 Tailwind CSS 类名
- 组件文件使用 PascalCase 命名

### CSS/Tailwind

- 优先使用 Tailwind CSS 工具类
- 遵循设计系统的配色和间距
- 响应式使用 `md:` 和 `lg:` 前缀

---

## 提交规范

使用 [约定式提交](https://www.conventionalcommits.org/)：

```
<type>(<scope>): <subject>

<body>

<footer>
```

### Type 类型

| 类型 | 说明 |
|------|------|
| `feat` | 新功能 |
| `fix` | Bug 修复 |
| `docs` | 文档更新 |
| `style` | 代码格式（不影响功能） |
| `refactor` | 重构 |
| `perf` | 性能优化 |
| `test` | 测试相关 |
| `chore` | 构建/工具变更 |

### 示例

```
feat(frontend): 添加价格趋势图时间范围选择器

- 支持 7天/30天/90天/180天 切换
- 添加相应的 UI 组件
- 更新 API 调用逻辑

Closes #123
```

```
fix(backend): 修复涨跌幅计算错误

修复了当历史数据不足 7 天时涨跌幅显示为 0 的问题。
现在会根据实际可用数据计算涨跌幅。

Fixes #456
```

---

## Pull Request 流程

### 提交前检查

- [ ] 代码通过所有测试
- [ ] 代码符合项目的代码规范
- [ ] 更新了相关文档
- [ ] 提交信息遵循约定式提交
- [ ] 没有引入新的警告

### PR 标题格式

```
<type>(<scope>): <description>
```

示例：
- `feat(frontend): 添加暗色模式支持`
- `fix(backend): 修复数据合并时的重复问题`

### PR 描述模板

```markdown
## 变更内容

简要描述这个 PR 做了什么。

## 变更类型

- [ ] 新功能
- [ ] Bug 修复
- [ ] 重构
- [ ] 文档更新
- [ ] 其他

## 测试

描述如何测试这些变更。

## 截图

如有 UI 变更，附上截图。

## 相关 Issue

Closes #xxx
```

### 代码审查

- 耐心等待维护者审查
- 对审查意见及时响应
- 保持讨论的专业性

---

## 项目结构

详细结构请参考 README.md，关键目录：

```
backend/           # Python 后端
├── api/           # API 服务
├── data_model.py  # 数据模型
└── *_fetcher.py   # 数据采集器

frontend/          # React 前端
├── src/components/  # 组件
├── src/pages/       # 页面
└── src/services/    # API 服务
```

---

## 需要帮助？

- 查看 [README.md](README.md) 了解项目概况
- 查看 [DESIGN.md](DESIGN.md) 了解设计规范
- 查看 [DATA_MODEL.md](DATA_MODEL.md) 了解数据模型
- 在 Issues 中提问

---

再次感谢你的贡献！🎉
