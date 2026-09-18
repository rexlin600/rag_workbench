import fs from "node:fs/promises";
import { FileBlob, SpreadsheetFile, Workbook } from "@oai/artifact-tool";

const rowsPath = "/Users/rexlin600/Desktop/RAG素材/凡人修仙传_单点事实评测集_v2_rows.json";
const outputPath = "/Users/rexlin600/Desktop/RAG素材/凡人修仙传_单点事实评测集_v2.xlsx";
const { headers, rows: sourceRows } = JSON.parse(await fs.readFile(rowsPath, "utf8"));
const rejectedGlobalIds = new Set([12, 13, 142, 144, 155]);
const rows = sourceRows.filter((row) => !rejectedGlobalIds.has(JSON.parse(row["扩展字段"]).global_id));
if (!rows.length) throw new Error("没有通过原著核验的题目，拒绝创建空评测集");

const workbook = Workbook.create();
const sheet = workbook.worksheets.add("单点事实评测集");
sheet.showGridLines = false;
sheet.getRange("A1:H1").values = [headers];
sheet.getRangeByIndexes(1, 0, rows.length, headers.length).values = rows.map((row) => headers.map((header) => row[header] ?? ""));
const used = sheet.getUsedRange();
used.format.font = { name: "Arial", size: 10, color: "#1F2937" };
used.format.verticalAlignment = "center";
used.format.borders = { preset: "insideHorizontal", style: "thin", color: "#E5E7EB" };
const header = sheet.getRange("A1:H1");
header.format.fill = "#1F4E78";
header.format.font = { name: "Arial", size: 10, bold: true, color: "#FFFFFF" };
header.format.horizontalAlignment = "center";
header.format.borders = { preset: "all", style: "thin", color: "#FFFFFF" };
sheet.getRange(`A2:H${rows.length + 1}`).format.wrapText = false;
sheet.getRange(`A2:B${rows.length + 1}`).format.wrapText = true;
sheet.getRange(`A2:B${rows.length + 1}`).format.verticalAlignment = "top";
for (const [column, width] of [["A:A", 330], ["B:B", 180], ["C:C", 120], ["D:D", 90], ["E:E", 100], ["F:F", 70], ["G:G", 160], ["H:H", 360]]) {
  sheet.getRange(column).format.columnWidthPx = width;
}
sheet.getRange(`1:1`).format.rowHeightPx = 26;
sheet.getRange(`2:${rows.length + 1}`).format.rowHeightPx = 38;
sheet.freezePanes.freezeRows(1);
await workbook.recalculate();
const preview = await workbook.render({ sheetName: "单点事实评测集", range: `A1:H${Math.min(rows.length + 1, 16)}`, scale: 1.25, format: "png" });
await fs.writeFile("/tmp/fanren_atomic_eval_v2_preview.png", new Uint8Array(await preview.arrayBuffer()));
const file = await SpreadsheetFile.exportXlsx(workbook);
await file.save(outputPath);
console.log(JSON.stringify({ outputPath, rows: rows.length }));
