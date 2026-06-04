import argparse
import os
import sys

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))

from agent import call_deepseek


def _resolve_path(path: str) -> str:
    """将相对路径解析为相对于脚本所在目录的绝对路径；绝对路径原样返回。"""
    if os.path.isabs(path):
        return path
    return os.path.normpath(os.path.join(SCRIPT_DIR, path))


def main():
    parser = argparse.ArgumentParser(description="需求 → 设计模型智能体")
    parser.add_argument("--input", required=True, help="需求 Markdown 文件路径")
    parser.add_argument("--stories", default=None, help="用户故事文件路径（可选）")
    parser.add_argument("--output", required=True, help="输出目录路径")
    args = parser.parse_args()

    if "DEEPSEEK_API_KEY" not in os.environ:
        print("错误：请先设置环境变量 DEEPSEEK_API_KEY")
        sys.exit(1)

    input_path = _resolve_path(args.input)
    output_dir = _resolve_path(args.output)

    try:
        with open(input_path, "r", encoding="utf-8") as f:
            requirement = f.read()
    except FileNotFoundError:
        print(f"错误：找不到输入文件 {input_path}")
        sys.exit(1)

    print(f"已读取需求文件：{input_path}（{len(requirement)} 字符）")

    if args.stories:
        stories_path = _resolve_path(args.stories)
        try:
            with open(stories_path, "r", encoding="utf-8") as f:
                stories = f.read()
        except FileNotFoundError:
            print(f"错误：找不到用户故事文件 {stories_path}")
            sys.exit(1)
        print(f"已读取用户故事：{stories_path}（{len(stories)} 字符）")
        requirement = f"{requirement}\n\n---\n\n## 用户故事\n\n{stories}"

    print("正在调用 DeepSeek API 生成设计模型...")

    try:
        result = call_deepseek(requirement)
    except Exception as e:
        print(f"错误：{e}")
        sys.exit(1)

    try:
        os.makedirs(output_dir, exist_ok=True)
    except OSError as e:
        print(f"错误：无法创建输出目录 {output_dir}：{e}")
        sys.exit(1)

    files = {
        "class.mmd": result["class"],
        "class.txt": result["class_desc"],
        "activity.mmd": result["activity"],
        "activity.txt": result["activity_desc"],
    }

    for filename, content in files.items():
        path = os.path.join(output_dir, filename)
        try:
            with open(path, "w", encoding="utf-8") as f:
                f.write(content)
        except OSError as e:
            print(f"错误：无法写入文件 {path}：{e}")
            sys.exit(1)
        print(f"已保存：{path}")

    print("完成！")


if __name__ == "__main__":
    main()
