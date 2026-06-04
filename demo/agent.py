import os
import re
import time

from dotenv import load_dotenv
from openai import OpenAI


# ---------------------------------------------------------------------------
# 环境变量加载（优先级：当前目录 → 父目录 → D:/.env）
# ---------------------------------------------------------------------------
def _load_env() -> None:
    _here = os.path.dirname(os.path.abspath(__file__))
    _parent = os.path.dirname(_here)
    paths = [
        os.path.join(_here, ".env"),
        os.path.join(_parent, ".env"),
        "D:/.env",
    ]
    for p in paths:
        if os.path.isfile(p):
            load_dotenv(p)
            return
    load_dotenv()


_load_env()

# ---------------------------------------------------------------------------
# 系统提示词
# ---------------------------------------------------------------------------
SYSTEM_PROMPT = """你是一位资深系统架构师。根据用户提供的需求文档，生成设计模型。

你必须严格按照以下格式输出，每个部分用【】标记：

【类图】
输出 Mermaid classDiagram 代码，包含类名、属性、方法、类之间的关系（继承、关联、聚合等）。

【类图说明】
用中文简要说明类图的设计思路，包括每个类的职责和关系。

【活动图】
输出 Mermaid 状态图/流程图代码（用 flowchart TD 或 stateDiagram-v2），描述核心业务流程。

【活动图说明】
用中文简要说明活动图描述的业务流程和关键分支。

设计时务必覆盖以下核心业务约束：
- 每位读者最多同时借阅 5 本图书，超出则拒绝借阅
- 超期未还按每天 1 元累加罚款，归还时须一次性缴清
- 预约图书后保留 3 天，超期自动取消，按预约时间顺序依次通知
- 借阅前必须校验该读者是否存在超期未还的图书记录
- 归还后自动检查该书是否有预约记录，有则通知最早预约的读者
- 管理员对图书的增删改操作均需记录操作日志

注意：Mermaid 代码不要加任何额外修饰，直接放在代码块中即可。"""

# ---------------------------------------------------------------------------
# Mermaid 语法后处理
# ---------------------------------------------------------------------------
def _fix_mermaid_syntax(mermaid_code: str) -> str:
    """修复常见的 Mermaid 语法问题。"""
    code = mermaid_code

    # 1. 清理 VS Code 插件混入的标记文本
    code = re.sub(r"(?:\s*Mermaid\s*Preview)+", "", code, flags=re.IGNORECASE)

    # 2. 泛型尖括号 → 波浪号（Mermaid 不支持裸 <>）
    #    用 [^>\n] 防止跨行匹配
    prev = None
    while code != prev:
        prev = code
        code = re.sub(r"(\w+)<([^>\n]+)>", r"\1~\2~", code)

    # 3. 移除类属性默认值（Mermaid classDiagram 不支持 = value 语法）
    code = re.sub(r"(\s[-+#~]\w+\s*:\s*\w+)\s*=\s*\S+", r"\1", code)

    # 4. 为含 < > = 的未加引号边标签自动加引号（禁止跨行）
    code = re.sub(
        r"(--\s+)(?!\")([^>\n]*[<>=][^>\n]*?)(\s+-->)",
        r'\1"\2"\3',
        code,
    )

    # 5. 为含空格/中文的边标签加引号（禁止跨行）
    code = re.sub(
        r"(--\s*)([^\-\s>\"\n][^>\n]*?)(\s+-->)",
        lambda m: f'{m.group(1)}"{m.group(2).strip()}"{m.group(3)}'
        if " " in m.group(2) or re.search(r"[一-鿿]", m.group(2))
        else m.group(0),
        code,
    )

    # 6. 修复关系行中的引号问题
    #    "<|-- "Name : text"  →  "<|-- Name"（去掉无效的 : 标签和引号）
    code = re.sub(r'(<\|--\s*)"(\w+)"?\s*:.*$', r'\1\2', code, flags=re.MULTILINE)
    code = re.sub(r'(<\|--\s*)"(\w+)', r'\1\2', code)
    code = re.sub(r'""(\s*-->)', r'"\1', code)

    # 7. 移除 flowchart / stateDiagram 行尾分号
    code = re.sub(r";\s*$", "", code, flags=re.MULTILINE)

    # 8. 清理多余空行
    code = re.sub(r"\n{3,}", "\n\n", code)

    # 9. 去除行尾空格
    code = "\n".join(line.rstrip() for line in code.split("\n"))

    return code


# ---------------------------------------------------------------------------
# API 调用
# ---------------------------------------------------------------------------
def call_deepseek(requirement_text: str) -> dict[str, str]:
    """调用 DeepSeek API（指数退避重试），解析并返回四个部分。"""
    api_key = os.environ.get("DEEPSEEK_API_KEY")
    if not api_key:
        raise ValueError("未设置 DEEPSEEK_API_KEY 环境变量")

    client = OpenAI(
        api_key=api_key,
        base_url=os.environ.get("DEEPSEEK_BASE_URL", "https://api.deepseek.com"),
    )

    max_retries = 3
    last_error: Exception | None = None

    for attempt in range(max_retries):
        try:
            response = client.chat.completions.create(
                model="deepseek-chat",
                messages=[
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user", "content": requirement_text},
                ],
                temperature=0.3,
            )
            break
        except Exception as e:
            last_error = e
            if attempt < max_retries - 1:
                wait = 2**attempt  # 1s, 2s, 4s
                time.sleep(wait)
            else:
                raise RuntimeError(
                    f"DeepSeek API 调用失败（重试 {max_retries} 次后）：{e}"
                ) from e

    content = response.choices[0].message.content
    if content is None:
        raise RuntimeError("DeepSeek API 返回了空内容")

    result = _parse_response(content)
    if all(v == "" for v in result.values()):
        raise RuntimeError("API 返回内容无法解析，未找到【类图】等标记")

    return result


# ---------------------------------------------------------------------------
# 响应解析
# ---------------------------------------------------------------------------
def _parse_response(text: str) -> dict[str, str]:
    """按【】标记解析输出内容。"""
    sections = {
        "class": "",
        "class_desc": "",
        "activity": "",
        "activity_desc": "",
    }

    patterns = [
        ("【类图】", "class"),
        ("【类图说明】", "class_desc"),
        ("【活动图】", "activity"),
        ("【活动图说明】", "activity_desc"),
    ]

    for i, (tag, key) in enumerate(patterns):
        start = text.find(tag)
        if start == -1:
            continue
        start += len(tag)
        end = len(text)
        for next_tag, _ in patterns[i + 1 :]:
            pos = text.find(next_tag, start)
            if pos != -1 and pos < end:
                end = pos
        sections[key] = _extract_mermaid(text[start:end].strip())

    return sections


def _extract_mermaid(text: str) -> str:
    """提取 markdown 代码块中的 Mermaid 代码，并修复语法问题。"""
    match = re.search(r"```(?:mermaid)?\s*\n?(.*?)```", text, re.DOTALL)
    if match:
        code = match.group(1).strip()
    else:
        code = text.strip()
    return _fix_mermaid_syntax(code)
