# 基于大语言模型的软件工程智能体（组合A：分析+设计）

> 软件工程课程设计 —— 输入自然语言需求文档，调用 DeepSeek API 自动生成 UML 类图与活动图（Mermaid 格式 + 中文说明）。

---

## 1. 项目简介

本项目实现了一个**对话式智能体**，支持两种交互方式：

| 模式 | 入口 | 说明 |
|------|------|------|
| **命令行模式** | `demo/main.py` | 批处理：输入需求文件 → 输出 `.mmd` 设计文件 |
| **对话模式** | `improve/chat_agent.py` | 交互式：大白话描述需求 → 智能追问 → 生成设计 → 反馈迭代 |

核心流程：

```
需求文档 + 用户故事  →  DeepSeek API  →  Mermaid 类图
                                       →  Mermaid 活动图
                                       →  中文设计说明
```

---

## 2. 项目结构

```
D:\软工课设vscode\
├── README.md                    # 本文件
├── run_selector.py              # 用例选择器（Ctrl+Shift+B 调用）
│
├── .vscode/
│   ├── settings.json            # VS Code 设置（*.mmd 文件关联）
│   └── tasks.json               # VS Code 构建任务（快捷键配置）
│
├── .claude/
│   └── settings.json            # Claude Code Stop hook（对话记录保存 21 天）
│
├── demo/                        # ★ 核心智能体
│   ├── main.py                  #    命令行入口
│   ├── agent.py                 #    设计模型生成器（API 调用 + Mermaid 修复）
│   ├── requirements.txt         #    Python 依赖
│   └── .vscode/tasks.json       #    VS Code 任务（备用）
│
├── improve/                     # ★ 对话式智能体
│   ├── chat_agent.py            #    交互式对话入口（Ctrl+Shift+T）
│   └── chat_output/             #    对话模式默认输出目录
│       ├── 图书管理/            #       每个系统自动创建子文件夹
│       ├── 酒店管理/
│       ├── 在线选课/
│       ├── 医院预约/
│       └── 电商订单/
│
└── test/                        # ★ 测试用例
    ├── test_in/
    │   ├── 自然语言需求/         #       需求文档（.md）
    │   │   ├── req.md           #         图书管理（基准案例）
    │   │   ├── req1.md          #         在线选课
    │   │   ├── req2.md          #         酒店预订
    │   │   ├── req3.md          #         医院挂号
    │   │   └── req4.md          #         电商订单
    │   └── 用户故事/             #       用户故事（.md）
    │       ├── stories.md       #         图书管理
    │       ├── stories1.md      #         在线选课
    │       ├── stories2.md      #         酒店预订
    │       ├── stories3.md      #         医院挂号
    │       └── stories4.md      #         电商订单
    └── test_output/             #       命令行输出
        ├── 图书管理0/
        ├── 在线选课1/
        ├── 酒店预订2/
        ├── 医院预约挂号3/
        └── 电商订单4/
```

---

## 3. 环境要求

| 依赖 | 版本/说明 |
|------|------|
| Python | **3.9+** |
| DeepSeek API Key | [https://platform.deepseek.com/](https://platform.deepseek.com/) 注册获取 |
| openai | `>=1.0.0`（用于 OpenAI 兼容 HTTP 调用） |
| python-dotenv | `>=1.0.0`（管理环境变量） |

---

## 4. 安装步骤

### 4.1 创建虚拟环境

```bash
cd D:\软工课设vscode
python -m venv .venv
.venv\Scripts\activate       # Windows
```

### 4.2 安装依赖

```bash
pip install -r demo/requirements.txt
```

`demo/requirements.txt` 内容：
```
openai>=1.0.0
python-dotenv>=1.0.0
```

### 4.3 配置 API Key

在 `demo/` 或 `improve/` 目录下创建 `.env` 文件：

```env
DEEPSEEK_API_KEY=sk-xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx
DEEPSEEK_BASE_URL=https://api.deepseek.com
```

> 程序按优先级查找 `.env`：`脚本所在目录` → `父目录` → `D:/.env` → 系统环境变量。

---

## 5. 运行方式

### 5.1 命令行模式

```bash
cd D:\软工课设vscode

# 基本用法
python demo/main.py --input test/test_in/自然语言需求/req.md \
                    --stories test/test_in/用户故事/stories.md \
                    --output test/test_output/图书管理0/
```

| 参数 | 说明 | 必需 |
|------|------|:---:|
| `--input` | 需求文档路径（Markdown） | 是 |
| `--stories` | 用户故事路径（Markdown） | 否 |
| `--output` | 输出目录路径 | 是 |

### 5.2 IDE 快捷键模式

| 快捷键 | 功能 |
|------|------|
| `Ctrl+Shift+B` | 弹出下拉框 → 选择测试用例 → 自动生成 `.mmd` 文件 |
| `Ctrl+Shift+T` | 启动对话模式（`improve/chat_agent.py`） |

> 快捷键由 `.vscode/tasks.json` 和用户级 `keybindings.json` 配置。

### 5.3 对话模式

```bash
python improve/chat_agent.py
```

交互示例：

```
你：我想做一个图书馆系统，能借书还书，管理员能加书

助手：[理解需求，追问：有预约功能吗？罚款规则？]

你：有预约，超期每天罚 1 元

助手：【需求文档】
      系统：图书管理
      功能点：1. 借阅 2. 归还 3. 预约 4. 罚款 ...
      需求已明确，即将生成设计模型。

── [生成类图 + 活动图] ──

你：保存
  → 保存到 D:\...\improve\chat_output\图书管理\
  [OK] class.mmd (xxx 字节)
  ...

你：退出
```

对话模式支持的命令：

| 命令 | 效果 |
|------|------|
| `保存` | 保存到 `chat_output/[系统名]/` |
| `保存到 XXX` | 保存到指定路径 |
| `保存并退出` | 保存后退出 |
| `新建系统` | 重置，开始描述新系统 |
| `切换到 XXX` | 更换当前系统名 |
| `查看需求` | 显示当前结构化需求文档 |
| `退出` | 直接退出 |

---

## 6. 输入文件格式示例

### 需求文档（`req.md`）

```markdown
# 图书管理系统需求文档

## 1. 用户注册与登录
读者可以通过用户名和密码注册账号……

## 2. 图书信息查询
读者可以按书名、作者、ISBN 搜索图书……

## 3. 借阅图书
登录后的读者可以借阅馆藏图书。每次借阅时系统需检查：
- 该读者是否有超期未还的图书
- 该图书的当前库存是否大于 0
借阅成功后库存减 1，生成借阅记录。
```

### 用户故事（`stories.md`）

```markdown
# 用户故事

- 作为读者，我想通过书名搜索图书，以便快速找到想要的书籍。
- 作为读者，我想借阅库存充足的图书，系统应告诉我借阅期限。
- 作为管理员，我想添加、修改和下架图书信息，以便维护馆藏数据。
```

---

## 7. 输出文件说明

每次生成输出 **4 个文件**：

| 文件 | 内容 | 格式 |
|------|------|------|
| `class.mmd` | 类图 Mermaid 代码 | `classDiagram { ... }` |
| `class.txt` | 类图设计说明 | 中文，含类职责和关系描述 |
| `activity.mmd` | 活动图 Mermaid 代码 | `flowchart TD { ... }` |
| `activity.txt` | 活动图设计说明 | 中文，含流程和关键分支描述 |

`.mmd` 文件可在 VS Code 中通过 **Mermaid Preview** 插件渲染为可视化图表。

---

## 8. 五个完整应用案例

所有案例的输入文件和输出结果均已就绪：

| # | 系统 | 输入 | 输出 |
|:---:|------|------|------|
| 0 | **图书管理** | `test/test_in/自然语言需求/req.md` + `stories.md` | `test/test_output/图书管理0/` |
| 1 | **在线选课** | `req1.md` + `stories1.md` | `在线选课1/` |
| 2 | **酒店预订** | `req2.md` + `stories2.md` | `酒店预订2/` |
| 3 | **医院挂号** | `req3.md` + `stories3.md` | `医院预约挂号3/` |
| 4 | **电商订单** | `req4.md` + `stories4.md` | `电商订单4/` |

对话模式生成的额外案例：

| 系统 | 输出 |
|------|------|
| 酒店管理 | `improve/chat_output/酒店管理/` |

每个输出目录包含完整的 `class.mmd`、`class.txt`、`activity.mmd`、`activity.txt` 四个文件。

---

## 9. 常见问题

### Q1: "未设置 DEEPSEEK_API_KEY 环境变量"
检查 `.env` 文件是否存在，确保 `DEEPSEEK_API_KEY=sk-...` 格式正确。

### Q2: API 调用超时或失败
程序已内置指数退避重试（最多 3 次，间隔 1s/2s/4s）。如持续失败，检查网络和 API Key 余额。

### Q3: .mmd 文件无法在 VS Code 中渲染
1. 确保已安装 **Mermaid Preview** 扩展（`vstirbu.vscode-mermaid-preview`）
2. 按 `Ctrl+Shift+P` → "Developer: Reload Window" 重新加载窗口
3. 打开 `.mmd` 文件后，点击编辑器右上角预览按钮或 `Ctrl+Shift+P` → "Mermaid Preview"

### Q4: 对话模式说"保存"但没文件
确认先生成了设计结果（AI 回复"需求已明确，即将生成设计模型"并显示类图/活动图后）。如果还没生成，`保存`会提示"还没有生成结果"。

### Q5: 如何新增测试用例
1. 在 `test/test_in/自然语言需求/` 下添加 `req5.md`
2. 在 `test/test_in/用户故事/` 下添加 `stories5.md`
3. 在 `run_selector.py` 的 `CASE_MAP` 中加一行
4. 在 `.vscode/tasks.json` 的 `options` 数组中加一项

---

## 10. 技术栈

| 技术 | 用途 |
|------|------|
| **Python 3.9+** | 主编程语言 |
| **DeepSeek API** (`deepseek-chat`) | 大语言模型推理 |
| **OpenAI SDK** | HTTP 客户端（兼容 OpenAI 接口） |
| **Mermaid.js** | 图表描述语言（类图 + 流程图） |
| **python-dotenv** | 环境变量管理 |
| **VS Code Tasks** | 快捷键绑定（Ctrl+Shift+B/T） |
| **Mermaid Preview 扩展** | VS Code 内图表可视化 |

---

## 许可证

MIT License
