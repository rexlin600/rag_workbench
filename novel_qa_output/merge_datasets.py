"""
合并各批次 pkl 文件，输出最终 xlsx 数据集
凡人修仙传：fanren_b1(4000) + fanren_b2(2800) + fanren_b3(3200) = 10000
剑来：jianlai_b1(4000) + jianlai_b2(2800) + jianlai_b3(3200) = 10000
"""
import pickle, random, os
import openpyxl
from openpyxl.styles import Font, Alignment, PatternFill
from collections import Counter

COLS = ["分类", "问题", "期望关键词", "参考答案", "难度", "来源", "备注"]

def load_pkl(path):
    with open(path, "rb") as f:
        return pickle.load(f)

def write_xlsx(rows, output_path):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "评估数据集"

    # 表头样式
    header_fill = PatternFill(start_color="4472C4", end_color="4472C4", fill_type="solid")
    header_font = Font(color="FFFFFF", bold=True, size=11)
    col_widths = [18, 60, 35, 80, 8, 15, 12]

    for col_idx, (col_name, width) in enumerate(zip(COLS, col_widths), 1):
        cell = ws.cell(row=1, column=col_idx, value=col_name)
        cell.font = header_font
        cell.fill = header_fill
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        ws.column_dimensions[cell.column_letter].width = width

    ws.row_dimensions[1].height = 25

    # 难度颜色
    diff_fills = {
        "简单": PatternFill(start_color="E2EFDA", end_color="E2EFDA", fill_type="solid"),
        "中等": PatternFill(start_color="FFF2CC", end_color="FFF2CC", fill_type="solid"),
        "困难": PatternFill(start_color="FCE4D6", end_color="FCE4D6", fill_type="solid"),
    }

    for row_idx, row in enumerate(rows, 2):
        diff = row[4] if len(row) > 4 else ""
        row_fill = diff_fills.get(diff)
        for col_idx, val in enumerate(row[:7], 1):
            cell = ws.cell(row=row_idx, column=col_idx, value=str(val) if val is not None else "")
            cell.alignment = Alignment(vertical="top", wrap_text=(col_idx in [2, 3, 4]))
            if row_fill:
                cell.fill = row_fill

    # 冻结首行
    ws.freeze_panes = "A2"
    wb.save(output_path)
    print(f"已输出 → {output_path} ({len(rows)} 行)")

def validate(rows, name):
    print(f"\n=== {name} 验证报告 ===")
    print(f"总行数: {len(rows)}")

    # 分类分布
    cats = Counter(r[0] for r in rows)
    print("分类分布:")
    for cat, cnt in sorted(cats.items(), key=lambda x: -x[1]):
        pct = cnt / len(rows) * 100
        print(f"  {cat}: {cnt} ({pct:.1f}%)")

    # 难度分布
    diffs = Counter(r[4] for r in rows)
    print("难度分布:")
    for d in ["简单", "中等", "困难"]:
        cnt = diffs.get(d, 0)
        print(f"  {d}: {cnt} ({cnt/len(rows)*100:.1f}%)")

    # 非空检查
    empty_q = sum(1 for r in rows if not r[1])
    empty_kw = sum(1 for r in rows if not r[2])
    empty_ans = sum(1 for r in rows if not r[3])
    print(f"空问题: {empty_q}, 空关键词: {empty_kw}, 空答案: {empty_ans}")

    # 重复检查
    questions = [r[1] for r in rows]
    dup = len(questions) - len(set(questions))
    print(f"重复问题: {dup}")


if __name__ == "__main__":
    base = "/home/user/rag_workbench/novel_qa_output"
    random.seed(42)

    # ── 凡人修仙传 ──────────────────────────
    fanren_rows = []
    for fname in ["fanren_b1.pkl", "fanren_b2.pkl", "fanren_b3.pkl"]:
        batch = load_pkl(os.path.join(base, fname))
        fanren_rows.extend(batch)
        print(f"加载 {fname}: {len(batch)} 条")

    print(f"凡人修仙传合并后: {len(fanren_rows)} 条")
    # 截取/补足到 10000
    random.shuffle(fanren_rows)
    fanren_rows = fanren_rows[:10000]
    validate(fanren_rows, "凡人修仙传")
    write_xlsx(fanren_rows, os.path.join(base, "凡人修仙传_评估数据集_v3_10000.xlsx"))

    # ── 剑来 ─────────────────────────────────
    jianlai_rows = []
    for fname in ["jianlai_b1.pkl", "jianlai_b2.pkl", "jianlai_b3.pkl"]:
        batch = load_pkl(os.path.join(base, fname))
        jianlai_rows.extend(batch)
        print(f"加载 {fname}: {len(batch)} 条")

    print(f"剑来合并后: {len(jianlai_rows)} 条")
    random.shuffle(jianlai_rows)
    jianlai_rows = jianlai_rows[:10000]
    validate(jianlai_rows, "剑来")
    write_xlsx(jianlai_rows, os.path.join(base, "剑来_评估数据集_v3_10000.xlsx"))
