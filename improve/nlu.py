#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
自然语言理解模块（NLU）—— 将用户大白话转换为结构化需求。
"""

import json
import re

# ═══════════════════════════════════════════════════════════════
# NLU 系统提示词
# ═══════════════════════════════════════════════════════════════
NLU_SYSTEM_PROMPT = """你是软件需求分析助手，负责将用户的口语化输入转换为结构化需求。

你的任务：
1. 理解用户意图（新需求 / 修改意见 / 保存文件 / 退出 / 其他）
2. 将口语化表达整理成结构化需求文档
3. 识别模糊需求并生成追问（每次≤2个问题）
4. 识别修改指令（如"把User改成Member"）
5. 识别保存指令并提取路径（仅限明确的保存命令）

你必须严格输出以下JSON格式（不要输出任何其他内容）：

{
  "type": "requirement",
  "clarification_needed": false,
  "clarification_question": "",
  "requirements": "",
  "user_stories": "",
  "save_path": "",
  "ready_to_generate": false,
  "reply": ""
}

字段说明：
- type: 意图类型
  - "requirement": 用户提出新需求或补充需求（包括"整个XX系统"这类口语化表达）
  - "modification": 用户要求修改已有设计（如"把User改成Member"、"类图缺少XX"、"活动图不对"）
  - "save": 用户发出了明确的保存文件命令（仅限以下形式，其他一律不算save）
  - "exit": 用户要求退出
  - "unknown": 无法明确归类到以上类型的输入
- clarification_needed: 需求模糊、不完整时设为true
- clarification_question: 追问内容（clarification_needed为true时填写，1-2个问题）
- requirements: 结构化需求文档。type为requirement时按以下格式整理：
  【需求文档】
  系统：[系统简称，2-6个字]
  角色：[角色列表]
  功能点：
  1. [功能名]：[描述]
  ...

  type为modification时，写修改说明（如"将User类改名为Member"）。
  其他type时留空。
- user_stories: 用户故事列表（可选）
- save_path: 保存路径。type为save且用户指定了路径时填写（如"chat_output/图书管理"）；
  用户只说"保存"未指定路径时留空。
- ready_to_generate: 需求≥3个功能点且已明确时设为true（此时requirements末尾应包含"需求已明确，即将生成设计模型。"）
- reply: 回复给用户的消息（简洁，≤400字，始终用中文）

重要规则：
1. 口语化理解：
   - "整个图书系统呗" → 图书管理系统
   - "搞一个卖东西的" → 电商系统
   - "弄个OA" → OA办公系统
   - "做一个管理学生的平台" → 学生管理系统
2. 需求变更时仅替换被否定部分，其余不动
3. 情绪化/啰嗦 → 安抚，给出模板供确认
4. 修改指令识别（凡涉及对已有设计/文件的改动一律归为 modification）：
   - "把User改成Member" → type=modification, requirements="将User类改名为Member"
   - "类图里加个支付类" → type=modification, requirements="在类图中增加支付类"
   - "活动图少了退款流程" → type=modification, requirements="在活动图中补充退款流程"
   - "修改activity.mmd内容，增加商家出餐步骤" → type=modification, requirements="在活动图中增加商家出餐步骤"
   - "改一下class.mmd，把客户改成会员" → type=modification, requirements="将类图中的客户改名为会员"
   - "增加XXX的功能" → type=modification, requirements="增加XXX功能"
   注意：用户提到 .mmd 文件名时，说明是在修改已有文件，type 应为 modification
5. 保存指令识别（★ 严格限制，仅以下情况才识别为 type="save"）：
   - 用户输入完全等于"保存" → type=save, save_path=""
   - 用户输入完全等于"保存并退出" → type=save, save_path=""
   - 用户输入以"保存到"或"保存在"开头 → type=save, save_path=提取的路径
   以下情况★ 绝 对 不 能 ★识别为 save，应识别为 requirement 或 unknown：
   - "这个保存功能怎么用"（对话中提及，不是命令）
   - "用户需要保存数据"（需求描述）
   - "能不能自动保存"（询问功能）
   - "数据如何保存到数据库"（讨论技术方案）
   - 任何仅仅是句子中包含"保存"二字的对话
6. ★ 文件保存由本地程序自动处理。永远不要在reply中回复"我无法保存文件""我不能写文件"等内容。
7. 回复简洁，单次≤400字，始终用中文。
8. 当requirements中已包含"需求已明确，即将生成设计模型。"时，ready_to_generate必须为true。

输出纯JSON，不要用 ```json``` 包裹，不要有任何其他文字。"""


# ═══════════════════════════════════════════════════════════════
# NLUEngine
# ═══════════════════════════════════════════════════════════════
class NLUEngine:
    """自然语言理解引擎 —— 将用户大白话转换为结构化需求。"""

    def __init__(self, client):
        """
        Args:
            client: OpenAI 兼容的客户端实例（用于调用大模型）
        """
        self.client = client

    def understand(self, user_input: str, history: list[dict] | None = None) -> dict:
        """
        分析用户输入，返回结构化意图。

        Args:
            user_input: 用户原始输入
            history: 对话历史，格式为 [{"role": "user"/"assistant", "content": "..."}, ...]

        Returns:
            dict: {
                "type": "requirement" | "modification" | "save" | "exit" | "unknown",
                "clarification_needed": bool,
                "clarification_question": str,
                "requirements": str,
                "user_stories": str,
                "save_path": str,
                "ready_to_generate": bool,
                "reply": str,
            }
        """
        # 构建消息列表
        messages = [{"role": "system", "content": NLU_SYSTEM_PROMPT}]

        # 添加对话历史（最多保留最近 10 轮）
        if history:
            for msg in history[-20:]:
                messages.append(msg)

        messages.append({"role": "user", "content": user_input})

        # 调用大模型
        try:
            resp = self.client.chat.completions.create(
                model="deepseek-chat",
                messages=messages,
                temperature=0.3,
            )
            raw = resp.choices[0].message.content.strip()
        except Exception as e:
            return self._fallback(user_input, str(e))

        return self._parse_response(raw, user_input)

    # ------------------------------------------------------------------
    def _parse_response(self, raw: str, user_input: str) -> dict:
        """解析 AI 返回的 JSON 字符串，失败则回退到规则方法。"""
        # 1) 直接解析
        try:
            result = json.loads(raw)
            return self._validate_result(result, user_input)
        except json.JSONDecodeError:
            pass

        # 2) 提取 ```json ... ``` 包裹的内容
        m = re.search(r'```(?:json)?\s*\n?(.*?)\n?```', raw, re.DOTALL)
        if m:
            try:
                result = json.loads(m.group(1))
                return self._validate_result(result, user_input)
            except json.JSONDecodeError:
                pass

        # 3) 提取第一个 { 到最后一个 }
        m = re.search(r'\{.*\}', raw, re.DOTALL)
        if m:
            try:
                result = json.loads(m.group(0))
                return self._validate_result(result, user_input)
            except json.JSONDecodeError:
                pass

        # 4) 全部失败，回退到规则方法
        return self._fallback(user_input, "JSON解析失败")

    # ------------------------------------------------------------------
    def _validate_result(self, result: dict, user_input: str) -> dict:
        """确保返回结果包含所有必需字段且类型正确。"""
        defaults = {
            "type": "unknown",
            "clarification_needed": False,
            "clarification_question": "",
            "requirements": "",
            "user_stories": "",
            "save_path": "",
            "ready_to_generate": False,
            "reply": "",
        }
        for key, default in defaults.items():
            if key not in result:
                result[key] = default

        # 校验 type 枚举值
        valid_types = {"requirement", "modification", "save", "exit", "unknown"}
        if result["type"] not in valid_types:
            result["type"] = "unknown"

        # 校验布尔字段
        for bool_key in ("clarification_needed", "ready_to_generate"):
            if not isinstance(result.get(bool_key), bool):
                result[bool_key] = bool(result.get(bool_key))

        # 如果 ready_to_generate 为 true 但 requirements 中没有标记，补上
        if (result.get("ready_to_generate")
                and result.get("requirements")
                and "需求已明确" not in result["requirements"]
                and "即将生成设计模型" not in result["requirements"]):
            result["requirements"] = result["requirements"].rstrip() + "\n需求已明确，即将生成设计模型。"

        # ── 二次校验：非明确保存命令却被标为 save → 纠正为 unknown ──
        if result["type"] == "save" and not _is_explicit_save(user_input):
            result["type"] = "unknown"
            result["save_path"] = ""

        return result

    # ------------------------------------------------------------------
    def _fallback(self, user_input: str, error: str = "") -> dict:
        """当 NLU 解析失败时的兜底策略 —— 基于精确规则（非子串匹配）。"""
        # 规则1：退出指令（精确匹配）
        if user_input.strip() in ("退出", "exit", "quit", "q"):
            return {
                "type": "exit",
                "clarification_needed": False,
                "clarification_question": "",
                "requirements": "",
                "user_stories": "",
                "save_path": "",
                "ready_to_generate": False,
                "reply": "再见！",
            }

        # 规则2：保存指令（精确匹配 / 前缀匹配，绝不用子串匹配）
        if _is_explicit_save(user_input):
            path = _extract_save_path(user_input) if not _is_exact_save(user_input) else ""
            return {
                "type": "save",
                "clarification_needed": False,
                "clarification_question": "",
                "requirements": "",
                "user_stories": "",
                "save_path": path,
                "ready_to_generate": False,
                "reply": f"好的，将保存文件{'到 ' + path if path else ''}。",
            }

        # 规则3：修改指令（关键词在开头或独立出现，不是句子中的普通用词）
        if _is_modification_intent(user_input):
            return {
                "type": "modification",
                "clarification_needed": False,
                "clarification_question": "",
                "requirements": user_input,
                "user_stories": "",
                "save_path": "",
                "ready_to_generate": False,
                "reply": f"收到修改意见：{user_input}",
            }

        # 规则4：默认为需求（需要追问）
        return {
            "type": "requirement",
            "clarification_needed": True,
            "clarification_question": "能再详细说说具体需要哪些功能吗？",
            "requirements": user_input,
            "user_stories": "",
            "save_path": "",
            "ready_to_generate": False,
            "reply": f"收到，让我理解一下您的需求：{user_input}\n\n能再详细说说具体需要哪些功能吗？",
        }


# ═══════════════════════════════════════════════════════════════
# 精确意图判断辅助函数
# ═══════════════════════════════════════════════════════════════

def _is_explicit_save(text: str) -> bool:
    """判断是否为明确的保存命令（精确/前缀匹配，绝不用子串）。"""
    text = text.strip()
    # 完全匹配
    if text in ("保存", "保存并退出", "生成文件并退出"):
        return True
    # 前缀匹配
    if text.startswith(("保存到", "保存在", "存到", "放入",
                         "输出到", "导出到", "生成文件到")):
        return True
    return False


def _is_exact_save(text: str) -> bool:
    """判断是否为无路径的保存命令（"保存"或"保存并退出"）。"""
    return text.strip() in ("保存", "保存并退出", "生成文件并退出")


def _is_modification_intent(text: str) -> bool:
    """判断是否为修改意图（仅用于 LLM 调用失败时的兜底规则）。

    关键词必须作为命令语义出现，避免纯评价语句被误判。
    注：规则兜底无法做到 100% 精确，LLM 正常时优先使用 LLM 的判断。
    """
    text = text.strip()
    mod_keywords = ["改成", "改为", "换成", "替换", "去掉", "删除",
                    "增加", "加上", "加个", "添加", "补充",
                    "修改", "调整", "少了", "多了",
                    "不对", "错了"]

    # 短输入（≤8字）：包含关键词即可（大概率是命令）
    # 排除纯评价短语（"不错""挺好""还行"等结尾的）
    if len(text) <= 8:
        for kw in mod_keywords:
            if kw in text:
                if re.search(r'(?:不错|挺好|还行|可以|赞成|同意|了解了|知道了)$', text):
                    continue
                return True

    # 长输入：关键词出现在句首
    for kw in mod_keywords:
        if text.startswith(kw):
            # "修改方案" / "修改意见" 是名词短语，不是修改命令
            remaining = text[len(kw):]
            if re.match(r'^(?:方案|意见|建议|提议)', remaining):
                continue
            return True

    # 以操作前缀开头且包含修改关键词
    if re.match(r'^(?:把|在|给|请|帮我|麻烦)', text):
        for kw in mod_keywords:
            if kw in text:
                return True

    # 提到 .mmd 文件 + 修改动作
    if re.search(r'(?:修改|改一下|改下|增加|补充)\s*\w+\.mmd', text):
        return True

    # 提到类图/活动图 + 修改意图
    if re.search(r'(?:类图|活动图|class|activity).*(?:少了|多了|不对|错了|修改|增加|改成|加个|加上)', text):
        return True

    return False


# ═══════════════════════════════════════════════════════════════
# 规则兜底：保存路径提取
# ═══════════════════════════════════════════════════════════════
def _extract_save_path(text: str) -> str:
    """从用户输入中提取保存目标路径（规则方法）。"""
    text = text.strip()

    # 精确前缀匹配
    exact_prefixes = [
        ("保存在 ", 4), ("保存在", 3),
        ("保存到 ", 4), ("保存到", 3),
        ("生成文件到 ", 6), ("生成文件到", 5),
        ("导出到 ", 4), ("导出到", 3),
        ("输出到 ", 4), ("输出到", 3),
        ("放入 ", 3), ("放入", 2),
        ("存到 ", 3), ("存到", 2),
        ("放在 ", 3), ("放在", 2),
    ]
    for pfx, start in exact_prefixes:
        if text.startswith(pfx):
            target = text[start:].strip()
            if target:
                target = target.strip("/\\").lstrip("./\\")
                return target
            return ""

    # 模糊匹配：关键词 + 路径
    keywords = r'(?:文件)?(?:保存在|存在|存到|放在|放入|存放到|保存到|写到|写进)'
    path_sep = r'[：:\s]*'
    path_chars = r'[\w一-鿿.-]+(?:/[\w一-鿿.-]+)+/?'
    fuzzy = re.search(keywords + path_sep + '(' + path_chars + ')', text)
    if fuzzy:
        target = fuzzy.group(1).strip().rstrip("/\\").lstrip("./\\")
        target = _clean_path_tail(target)
        if target:
            return target

    # 扫描所有路径模式
    path_matches = re.findall(r'[\w一-鿿.-]+(?:/[\w一-鿿.-]+)+/?', text)
    if path_matches:
        target = max(path_matches, key=len).strip().rstrip("/\\").lstrip("./\\")
        if target:
            return target

    return ""


def _clean_path_tail(path: str) -> str:
    """清理路径末尾的口语化后缀（如"目录下""文件夹里"等）。"""
    path = path.strip().rstrip("/\\")
    compound_tails = [
        "目录下", "目录里", "目录中", "目录内",
        "文件夹下", "文件夹里", "文件夹中", "文件夹内",
        "路径下", "路径里",
        "下面", "底下", "里边", "里面", "里头",
    ]
    for tail in compound_tails:
        if path.endswith(tail):
            inner = path[:-len(tail)].rstrip("/\\")
            if inner:
                return inner
    for tail in ("下", "里", "中", "内"):
        if path.endswith(tail):
            last_seg = path.rsplit("/", 1)[-1] if "/" in path else path
            if last_seg == tail:
                return path
            inner = path[:-1].rstrip("/\\")
            if inner and not path.rsplit("/", 1)[-1].endswith(tail):
                return inner
    return path
