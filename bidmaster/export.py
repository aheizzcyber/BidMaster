"""统一从指定业务版本渲染，禁止在导出路径重新生成回答。"""
from collections import Counter
from datetime import date
from io import BytesIO
import json
from zipfile import ZipFile, ZIP_DEFLATED

from docx import Document
from docx.oxml.ns import qn
from docx.shared import Pt
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from pydantic import BaseModel


FILES = {"proposal":"技术响应方案.docx","matrix":"技术响应与偏离表.xlsx","risk":"风险审查报告.docx",
         "decision":"投标决策建议书.docx","log":"完整分析记录.md"}


class ReportData(BaseModel):
    version: int
    stage: str
    title: str
    payload: dict

    def tables(self):
        items = self.payload
        tables = {
            "需求清单":[["编号","招标原文","页码","强制性"]],
            "能力匹配矩阵":[["编号","状态","风险","判断依据"]],
            "技术偏离表":[["编号","要求","响应","匹配状态","偏离情况","证据编号"]],
            "证据引用索引":[["编号","证据编号","标题","来源","页码","原文"]]}
        for req,m in zip(items["requirements"],items["matches"],strict=True):
            key = req["requirement_id"]
            if key!=m["requirement_id"]:
                raise ValueError("矩阵错位")
            status = m["status"]
            deviation = {"完全满足":"无偏离","部分满足":"部分偏离","不满足":"负偏离"}.get(status,"待确认")
            tables["需求清单"].append([key,req["quote"],req["page"],"是" if req["mandatory"] else "否"])
            tables["能力匹配矩阵"].append([key,status,m["level"],m["reason"]])
            tables["技术偏离表"].append([key,req["quote"],m["reason"],status,deviation,
                                        "、".join(e["key"] for e in m["evidence"])])
            for e in m["evidence"]:
                tables["证据引用索引"].append([key,e["key"],e["title"],e["source"],e["page"],e["text"]])
        return tables

    def book(self, label: str) -> bytes:
        wb=Workbook()
        for i,(title,rows) in enumerate(self.tables().items()):
            sheet=wb.active if i==0 else wb.create_sheet()
            sheet.title=title
            sheet.oddHeader.center.text=label
            for y,row in enumerate(rows,1):
                sheet.row_dimensions[y].height=32 if y==1 else 70
                for x,value in enumerate(row,1):
                    c=sheet.cell(y,x,value)
                    if isinstance(value,str):
                        c.data_type="s"
                    c.alignment=Alignment(vertical="center",wrap_text=True)
                    if y==1:
                        c.fill=PatternFill("solid",fgColor="173554")
                        c.font=Font(color="FFFFFF",bold=True)
                        sheet.column_dimensions[get_column_letter(x)].width=20 if x==1 else 34
                    elif value in {"完全满足","不满足","部分满足","证据不足","证据冲突"}:
                        c.fill=PatternFill("solid",fgColor={"完全满足":"D5F5E8","不满足":"FFD8D8"}.get(value,"FFF1CB"))
            sheet.freeze_panes="A2"
            sheet.auto_filter.ref=sheet.dimensions
        out=BytesIO()
        wb.save(out)
        return out.getvalue()

    def word(self,kind: str,label: str) -> bytes:
        doc=Document()
        normal=doc.styles["Normal"]
        normal.font.name="Microsoft YaHei"
        normal.font.size=Pt(10)
        normal.element.rPr.rFonts.set(qn("w:eastAsia"),"微软雅黑")
        doc.sections[0].header.paragraphs[0].text="BidMaster  /  "+self.payload.get("company",{}).get("name","企业技术响应")+("（虚拟企业演示）" if self.payload.get("company",{}).get("simulation") else "")
        doc.sections[0].footer.paragraphs[0].text=label
        doc.add_paragraph(label)
        doc.add_heading(FILES[kind].split(".")[0],0)
        doc.add_paragraph(self.title+"  ·  "+date.today().isoformat())
        data=self.payload
        doc.add_paragraph("项目建议："+data["advice"])
        if kind=="proposal":
            for i,(title,chapter) in enumerate(data["chapters"].items(),1):
                doc.add_heading(f"{i}  {title}",1)
                doc.add_paragraph(chapter["plan"])
                for fact in chapter.get("facts",[]):
                    doc.add_paragraph(fact)
                doc.add_paragraph("引用材料："+"、".join(chapter["refs"]))
            for title,rows in self.tables().items():
                if title not in ("技术偏离表","证据引用索引"):
                    continue
                doc.add_heading("附录 · "+title,1)
                table=doc.add_table(rows=0,cols=len(rows[0]))
                table.style="Table Grid"
                for row in rows:
                    for cell,value in zip(table.add_row().cells,row):
                        cell.text=str(value)
        else:
            doc.add_paragraph(json.dumps(data.get("project",{}),ensure_ascii=False))
            counts=Counter(m["level"] for m in data["matches"])
            if data.get("pending_risks"):
                doc.add_heading("尚未解决的原文歧义",1)
                for risk in data["pending_risks"]:
                    doc.add_paragraph(f"第{risk.get('page','?')}页 · {risk['reason']} · {risk.get('quote','')}")
                doc.add_paragraph("仅供内部分析，人工确认前禁止正式审批。")
            doc.add_heading("风险分布",1)
            doc.add_paragraph("   ".join(f"{k}  {v}" for k,v in counts.items()))
            for positive,title in [(False,"主要障碍、能力缺口与整改"),(True,"已核验优势")]:
                doc.add_heading(title,1)
                for req,m in zip(data["requirements"],data["matches"],strict=True):
                    if (m["status"]=="完全满足")!=positive:
                        continue
                    doc.add_paragraph(f'{m["level"]} · {m["requirement_id"]} · {req["quote"]} · {m["status"]} · {m["reason"]}')
                    if not positive:
                        doc.add_paragraph("建议补充可核验材料，复核偏离后再决定响应。")
            if kind=="risk":
                for key,title in [("issues","未解决问题"),("revisions","修订记录"),("history","人工审核")]:
                    doc.add_heading(title,1)
                    doc.add_paragraph(json.dumps(data.get(key,[]),ensure_ascii=False))
        out=BytesIO()
        doc.save(out)
        return out.getvalue()


def export(job, version: int, kinds: str, formal: bool) -> tuple[str,bytes]:
    data=ReportData(version=job.version,stage=job.stage,title=job.payload["document"]["filename"],
                    payload=job.payload)
    requested=list(FILES) if kinds=="all" else list(dict.fromkeys(kinds.split(",")))
    if job.version!=version:
        raise ValueError("请求版本已过期")
    permissions = {"WAITING_RISK_REVIEW":{"risk"},"CANCELLED":{"risk","decision"},
                   "WAITING_FINAL_REVIEW":set(FILES),"COMPLETED":set(FILES)}
    if not set(requested)<=permissions.get(job.stage,set()):
        raise ValueError("当前阶段不允许导出所选文件")
    blocked = any(m["level"] in {"CRITICAL","HIGH"} for m in job.payload["matches"])
    if formal and job.payload.get("document",{}).get("partial"):
        raise ValueError("局部解析禁止正式导出")
    if formal and (job.stage!="COMPLETED" or blocked or job.payload.get("issues") or job.payload.get("pending_risks") or
                   not job.payload.get("history") or job.payload["history"][-1]["action"]!="approve"):
        raise ValueError("未最终审核或仍有阻断风险，仅可申请内部版本")
    outputs={}
    for kind in requested:
        label = ("已审核" if formal and kind in {"proposal","matrix"} else "内部使用") + f" · V{version}"
        if job.stage!="COMPLETED":
            label="未审核 · "+label
        name = "BidMaster_"+label+"_"+FILES[kind]
        if kind=="log":
            raw=("# "+data.title+" · "+label+"\n\n"+data.model_dump_json(indent=2)).encode()
        elif kind=="matrix":
            raw=data.book(label)
        else:
            raw=data.word(kind,label)
        outputs[name]=raw
    if len(outputs)==1:
        return next(iter(outputs.items()))
    buf=BytesIO()
    with ZipFile(buf,"w",ZIP_DEFLATED) as z:
        for name,raw in outputs.items():
            z.writestr(name,raw)
    return f"BidMaster_v{version}.zip",buf.getvalue()
