import os
import sys
import subprocess

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))

REQ_DIR = os.path.join(SCRIPT_DIR, "test", "test_in", "自然语言需求")
STORY_DIR = os.path.join(SCRIPT_DIR, "test", "test_in", "用户故事")
OUTPUT_BASE = os.path.join(SCRIPT_DIR, "test", "test_output")

# 用例友好名称 → (需求文件名, 故事文件名, 输出子目录名)
# 新增用例时在这里加一行即可
CASE_MAP = {
    "图书管理0":      ("req.md",   "stories.md",   "图书管理0"),
    "在线选课1":      ("req1.md",  "stories1.md",  "在线选课1"),
    "酒店预订2":      ("req2.md",  "stories2.md",  "酒店预订2"),
    "医院预约挂号3":  ("req3.md",  "stories3.md",  "医院预约挂号3"),
    "电商订单4":      ("req4.md",  "stories4.md",  "电商订单4"),
}


def run_case(case_name: str) -> None:
    if case_name not in CASE_MAP:
        print(f"错误：未知用例「{case_name}」")
        print(f"可用用例：{', '.join(CASE_MAP.keys())}")
        sys.exit(1)

    req_file, story_file, output_subdir = CASE_MAP[case_name]
    req_path = os.path.join(REQ_DIR, req_file)
    story_path = os.path.join(STORY_DIR, story_file)
    output_path = os.path.join(OUTPUT_BASE, output_subdir)

    if not os.path.isfile(req_path):
        print(f"错误：找不到需求文件 {req_path}")
        sys.exit(1)

    cmd = [
        sys.executable,
        os.path.join(SCRIPT_DIR, "demo", "main.py"),
        "--input", req_path,
        "--output", output_path,
    ]

    if os.path.isfile(story_path):
        cmd += ["--stories", story_path]
    else:
        print(f"提示：未找到故事文件 {story_path}，仅使用需求文档运行")

    print(f"用例：{case_name}")
    print(f"命令：{' '.join(cmd)}")
    print("-" * 50)
    subprocess.run(cmd, cwd=SCRIPT_DIR)


if __name__ == "__main__":
    if len(sys.argv) > 1:
        run_case(sys.argv[1])
    else:
        print("可用测试用例：")
        for i, name in enumerate(CASE_MAP.keys(), 1):
            print(f"  {i}. {name}")
        print(f"\n用法：python run_selector.py \"用例名称\"")
        sys.exit(1)
