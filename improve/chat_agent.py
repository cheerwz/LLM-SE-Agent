#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
对话式智能体 —— 用大白话描述需求，自动生成 Mermaid 类图和活动图。
每个系统自动保存到 chat_output/[系统名]/ 子文件夹。
"""

import os
import re
import sys
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from dotenv import load_dotenv
from openai import OpenAI
from demo.agent import call_deepseek as generate_design_model


# ═══════════════════════════════════════════════════════════════
# 环境变量
# ═══════════════════════════════════════════════════════════════
def _load_env() -> None:
    here = os.path.dirname(os.path.abspath(__file__))
    parent = os.path.dirname(here)
    for p in [os.path.join(here, ".env"), os.path.join(parent, ".env"), "D:/.env"]:
        if os.path.isfile(p):
            load_dotenv(p)
            return
    load_dotenv()


_load_env()

# ═══════════════════════════════════════════════════════════════
# 配置
# ═══════════════════════════════════════════════════════════════
_HERE = os.path.dirname(os.path.abspath(__file__))
CHAT_OUTPUT = os.path.join(_HERE, "chat_output")

CHAT_PROMPT = """你是软件需求分析助手，帮用户把口语化需求整理成结构化需求文档。

理解规则：
1. 口语化/不完整/顺序混乱/模糊指代 → 理解意图，主动追问（每次≤2个问题）
2. 需求变更 → 仅替换被否定部分，其余不动
3. 情绪化/啰嗦 → 安抚，给模板供确认

输出格式：
- 需求文档第一行必须是：系统：[系统简称，2-6个字]
- 需求整理 → 用【需求文档】标记
- 图表修改 → 用【修改指令】标记
- 当≥3个功能点已明确 → 末尾加"需求已明确，即将生成设计模型。"

示例【需求文档】：
【需求文档】
系统：图书管理
角色：读者、管理员
功能点：
1. 借阅图书：...
...

★ 文件保存由本地程序自动处理。
   永远不要回复"我无法保存文件""我不能写文件"等内容。

回复简洁，单次≤400字，始终用中文。"""


# ═══════════════════════════════════════════════════════════════
# 系统名称提取
# ═══════════════════════════════════════════════════════════════
def _extract_system_name(requirement_text: str) -> str:
    """从需求文档中提取系统名称。"""
    # 优先查找「系统：XXX」行
    m = re.search(r'系统[：:]\s*(\S+)', requirement_text)
    if m:
        name = m.group(1).strip()
        # 清理尾部标点
        name = re.sub(r'[，,。.！!？?、；;：:]+$', '', name)
        if name:
            return name

    # 从用户口语中提取（"做一个XXX系统/平台/应用"）
    suffix = r'(?:系统|平台|应用|软件|工具|网站|程序)'
    patterns = [
        r'(?:做|建|整|搞|弄|搭|设计|开发|写|实现)一?[个套种]?\s*[\w一-鿿]+?' + suffix,
        r'[\w一-鿿]+?' + suffix,
    ]
    for pat in patterns:
        m = re.search(pat, requirement_text)
        if m:
            name = m.group(0)
            # 去掉动词前缀
            name = re.sub(r'^(?:做|建|整|搞|弄|搭|设计|开发|写|实现)一?[个套种]?\s*', '', name)
            if len(name) <= 20 and name != '系统':
                return name

    return "未命名"


def _sanitize_dirname(name: str) -> str:
    """清理系统名，确保可作为目录名。"""
    name = name.strip()
    # 去掉 Windows 不允许的字符
    name = re.sub(r'[<>:"/\\|?*]', '', name)
    # 限制长度
    if len(name) > 30:
        name = name[:30]
    return name.strip() or "未命名"


# ═══════════════════════════════════════════════════════════════
# 状态类
# ═══════════════════════════════════════════════════════════════
class ProjectState:
    def __init__(self) -> None:
        self.system_name: str = ""          # 当前系统名（用于自动子文件夹）
        self.requirement: str = ""
        self.modification_note: str = ""
        self.history: list[str] = []
        self.result: dict[str, str] | None = None
        self.result_count: int = 0
        self.last_save_dir: str = ""

    def update_system_name(self, name: str) -> bool:
        name = _sanitize_dirname(name)
        if name and name != self.system_name:
            self.system_name = name
            return True
        return False

    def update_requirement(self, new_req: str) -> bool:
        new_req = new_req.strip()
        if new_req and new_req != self.requirement:
            self.history.append(self.requirement)
            self.requirement = new_req
            # 尝试从需求文档中提取系统名
            sys_name = _extract_system_name(new_req)
            if sys_name and sys_name != "未命名":
                self.update_system_name(sys_name)
            return True
        return False

    def set_modification(self, note: str) -> None:
        self.modification_note = note.strip()

    def clear_modification(self) -> None:
        self.modification_note = ""

    def build_prompt(self) -> str:
        parts = [self.requirement]
        if self.modification_note:
            parts.insert(0,
                f"【本轮修改要求，请在已有设计基础上修改，不要重做：】\n{self.modification_note}")
        return "\n\n".join(parts)

    def has_result(self) -> bool:
        if self.result is None:
            return False
        return all(self.result.get(k) for k in
                   ("class", "class_desc", "activity", "activity_desc"))

    def get_save_dir(self) -> str:
        """获取当前系统默认保存目录：chat_output/[系统名]/"""
        if self.system_name:
            return os.path.join(CHAT_OUTPUT, self.system_name)
        return CHAT_OUTPUT


# ═══════════════════════════════════════════════════════════════
# 路径解析
# ═══════════════════════════════════════════════════════════════
def _to_abs_path(user_path: str) -> str:
    path = user_path.strip()
    if not path:
        return os.path.abspath(os.path.normpath(CHAT_OUTPUT))
    if os.path.isabs(path):
        return os.path.abspath(os.path.normpath(path))
    joined = os.path.join(_HERE, path)
    return os.path.abspath(os.path.normpath(joined))


def _extract_save_dir(user_input: str) -> str:
    """从用户输入中提取保存目标路径。"""
    text = user_input.strip()

    exact_prefixes = [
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

    keywords = r'(?:文件)?(?:保存在|存在|存到|放在|放入|存放到|保存到|写到|写进)'
    path_sep = r'[：:\s]*'
    path_chars = r'[\w一-鿿.-]+(?:/[\w一-鿿.-]+)+/?'
    fuzzy = re.search(keywords + path_sep + '(' + path_chars + ')', text)
    if fuzzy:
        target = fuzzy.group(1).strip().rstrip("/\\").lstrip("./\\")
        target = _clean_path_tail(target)
        if target:
            script_dirname = os.path.basename(_HERE)
            if target.startswith(script_dirname + "/"):
                target = target[len(script_dirname) + 1:]
            return target

    path_matches = re.findall(r'[\w一-鿿.-]+(?:/[\w一-鿿.-]+)+/?', text)
    if path_matches:
        target = max(path_matches, key=len).strip().rstrip("/\\").lstrip("./\\")
        if target:
            script_dirname = os.path.basename(_HERE)
            if target.startswith(script_dirname + "/"):
                target = target[len(script_dirname) + 1:]
            return target

    return ""


def _clean_path_tail(path: str) -> str:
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
            last_seg = os.path.basename(path)
            if last_seg == tail:
                return path
            inner = path[:-1].rstrip("/\\")
            if inner and not os.path.basename(inner).endswith(tail):
                return inner
    return path


# ═══════════════════════════════════════════════════════════════
# 文件保存
# ═══════════════════════════════════════════════════════════════
def _save_to_disk(result: dict[str, str], output_dir: str) -> bool:
    try:
        os.makedirs(output_dir, exist_ok=True)
    except OSError as e:
        print(f"\n  !! 无法创建目录：{output_dir}")
        print(f"  !! 原因：{e}")
        return False

    files = [
        ("class.mmd",     result.get("class", "")),
        ("class.txt",     result.get("class_desc", "")),
        ("activity.mmd",  result.get("activity", "")),
        ("activity.txt",  result.get("activity_desc", "")),
    ]

    ts = datetime.now().strftime("%H:%M:%S")
    print(f"\n  {'=' * 52}")
    print(f"  |  文件保存  [{ts}]")
    print(f"  |  目录：{output_dir}")
    print(f"  {'=' * 52}")

    saved = 0
    for filename, content in files:
        filepath = os.path.join(output_dir, filename)
        try:
            with open(filepath, "w", encoding="utf-8") as f:
                f.write(content)
            size = os.path.getsize(filepath)
            print(f"  |  [OK] {filename:20s} {size:>6d} 字节")
            print(f"  |       {filepath}")
            saved += 1
        except OSError as e:
            print(f"  |  [XX] {filename}  写入失败：{e}")

    print(f"  {'=' * 52}")
    print(f"  |  全部成功：{saved}/4 个文件" if saved == 4 else
          f"  |  部分成功：{saved}/4 个文件（{4 - saved} 个失败）")
    print()
    return saved == 4


# ═══════════════════════════════════════════════════════════════
# 工具函数
# ═══════════════════════════════════════════════════════════════
def _get_client() -> OpenAI:
    api_key = os.environ.get("DEEPSEEK_API_KEY")
    if not api_key:
        raise ValueError("未设置 DEEPSEEK_API_KEY 环境变量")
    return OpenAI(
        api_key=api_key,
        base_url=os.environ.get("DEEPSEEK_BASE_URL", "https://api.deepseek.com"),
    )


def _show_diff(old_text: str, new_text: str, label: str = "需求文档") -> None:
    import difflib
    if not old_text or old_text == new_text:
        return
    old_lines = old_text.splitlines()
    new_lines = new_text.splitlines()
    diff = list(difflib.unified_diff(old_lines, new_lines,
                                      fromfile=f'{label}（旧）',
                                      tofile=f'{label}（新）',
                                      lineterm=''))
    if not diff:
        return
    print(f"\n  ┌─ {label} 变更 ─".ljust(58, "-"))
    for line in diff:
        line = line.rstrip()
        if line.startswith('---') or line.startswith('+++') or line.startswith('@@'):
            continue
        if line.startswith('+'):
            print(f"  | + {line[1:]}")
        elif line.startswith('-'):
            print(f"  | - {line[1:]}")
    print("  └" + "─" * 56)


def _display_result(result: dict[str, str], iteration: int = 0) -> None:
    suffix = f"（第 {iteration} 轮迭代）" if iteration > 1 else ""
    print("\n" + "─" * 56)
    print(f"  【类图】Mermaid 代码{suffix}")
    print("─" * 56)
    print(result["class"])
    print("─" * 56)
    print("  【类图说明】")
    print("─" * 56)
    print(result["class_desc"])
    print()
    print("─" * 56)
    print(f"  【活动图】Mermaid 代码{suffix}")
    print("─" * 56)
    print(result["activity"])
    print("─" * 56)
    print("  【活动图说明】")
    print("─" * 56)
    print(result["activity_desc"])
    print("─" * 56)


def _extract_tagged(text: str, tag: str) -> str:
    pattern = rf"【{tag}】\s*\n?(.*?)(?:\n\n【|\Z)"
    match = re.search(pattern, text, re.DOTALL)
    return match.group(1).strip() if match else ""


def _parse_ai_reply(reply: str, state: ProjectState) -> str:
    changes: list[str] = []
    req = _extract_tagged(reply, "需求文档")
    if req and state.update_requirement(req):
        old_req = state.history[-1] if state.history else ""
        if old_req:
            changes.append(f"需求文档已更新（{len(old_req)} -> {len(req)} 字符）")
        else:
            changes.append(f"需求文档已建立（{len(req)} 字符）")
        if state.system_name:
            changes.append(f"当前系统：{state.system_name}")
    mod = _extract_tagged(reply, "修改指令")
    if mod:
        state.set_modification(mod)
        changes.append(f"修改指令：{mod[:50]}{'...' if len(mod) > 50 else ''}")
    return "\n".join(f"  [OK] {c}" for c in changes) if changes else ""


# ═══════════════════════════════════════════════════════════════
# 主循环
# ═══════════════════════════════════════════════════════════════
def main() -> None:
    print()
    print("╔" + "═" * 54 + "╗")
    print("║" + "  对话式设计模型生成器".center(42) + "║")
    print("║" + "  大白话描述需求 -> 类图 + 活动图".center(42) + "║")
    print("╚" + "═" * 54 + "╝")
    print()
    print("  命令：")
    print("    说需求        -> 描述你的系统（自动识别系统名）")
    print("    保存          -> 保存到 chat_output/[系统名]/")
    print("    保存到 XXX    -> 保存到指定路径")
    print("    保存并退出     -> 保存后退出")
    print("    新建系统       -> 重置，开始描述新系统")
    print("    切换到 XXX    -> 更换当前系统名")
    print("    查看需求       -> 查看当前需求文档")
    print("    退出          -> 直接退出")
    print()

    client = _get_client()
    messages: list[dict] = [{"role": "system", "content": CHAT_PROMPT}]
    state = ProjectState()

    while True:
        # ── 读输入 ──
        try:
            raw = input("你：").strip()
        except (EOFError, KeyboardInterrupt):
            print("\n再见！")
            break

        if not raw:
            continue

        # ── 退出 ──
        if raw in ("退出", "exit", "quit", "q"):
            print("再见！")
            break

        # ── 新建系统 ──
        if raw in ("新建系统", "新系统", "开始新系统"):
            old_name = state.system_name or "未命名"
            state = ProjectState()
            messages = [{"role": "system", "content": CHAT_PROMPT}]
            print(f"  已重置（之前：{old_name}），请描述新系统。\n")
            continue

        # ── 切换系统名 ──
        switch = re.match(r'切换到?\s*(.+?)(?:系统)?$', raw)
        if switch:
            new_name = switch.group(1).strip()
            new_name = _sanitize_dirname(new_name)
            old_name = state.system_name or "未命名"
            state.system_name = new_name
            print(f"  系统名已切换：{old_name} -> {new_name}\n")
            continue

        # ── 查看需求 ──
        if raw in ("查看需求", "当前需求"):
            if state.requirement:
                print(f"\n  系统：{state.system_name or '未命名'}")
                print(f"  需求文档（{state.result_count} 轮迭代）：")
                print("  " + "-" * 46)
                print(state.requirement)
                print("  " + "-" * 46)
                if state.last_save_dir:
                    print(f"  上次保存：{state.last_save_dir}")
                print()
            else:
                print("  助手：还没有需求文档，请先描述。\n")
            continue

        # ── 保存类命令 ──
        is_save = any(kw in raw for kw in
                      ("保存", "生成文件", "导出文件", "输出文件",
                       "save文件", "export文件", "存到", "放入",
                       "存文件", "写文件", "写盘"))
        if is_save:
            if not state.has_result():
                print("  助手：还没有生成结果，请先描述需求。\n")
                continue

            # 提取用户指定的路径（如果有）
            target = _extract_save_dir(raw)

            if target:
                # 用户指定了路径，直接使用
                abs_target = _to_abs_path(target)
                if not os.path.isabs(target):
                    print(f"  -> 相对路径：{target}")
            else:
                # 没有指定路径，使用系统默认路径
                abs_target = state.get_save_dir()
                print(f"  -> 默认路径（当前系统：{state.system_name or '未命名'}）")

            print(f"  -> 解析为：{abs_target}")

            _save_to_disk(state.result, abs_target)
            state.last_save_dir = abs_target

            if raw in ("保存并退出", "生成文件并退出"):
                print("  已保存，再见！")
                break
            continue

        # ── 发给 AI 对话 ──
        messages.append({"role": "user", "content": raw})

        try:
            resp = client.chat.completions.create(
                model="deepseek-chat",
                messages=messages,
                temperature=0.7,
            )
            reply = resp.choices[0].message.content
        except Exception as e:
            print(f"  助手：网络出错——{e}\n")
            continue

        messages.append({"role": "assistant", "content": reply})
        print(f"  助手：{reply}")

        change_summary = _parse_ai_reply(reply, state)
        print(f"\n{change_summary}\n" if change_summary else "\n")

        # ── 触发生成 ──
        if ("需求已明确" in reply or "即将生成设计模型" in reply
                or raw in ("生成", "生成设计图", "开始生成")):
            state.result_count += 1
            old_req = state.history[-1] if state.history else ""

            print("-" * 56)
            print(f"  调用设计模型生成器（第 {state.result_count} 轮）……")
            print(f"  当前系统：{state.system_name or '未命名'}")
            if state.modification_note:
                print(f"  修改指令：{state.modification_note}")
            print("-" * 56)

            try:
                result = generate_design_model(state.build_prompt())
                state.result = result
            except Exception as e:
                print(f"  生成失败：{e}\n")
                continue

            if old_req and old_req != state.requirement:
                _show_diff(old_req, state.requirement)

            _display_result(result, state.result_count)
            state.clear_modification()

            sys_dir = state.get_save_dir()
            print("  设计模型已生成（暂未保存）。你可以：")
            print(f"    - 说「保存」  -> 保存到 {sys_dir}")
            print("    - 说「保存到 XXX」-> 指定其他路径")
            print("    - 提修改意见   -> 「类图缺少 XX」")
            print("    - 描述新系统   -> 先说「新建系统」再描述\n")


if __name__ == "__main__":
    main()
