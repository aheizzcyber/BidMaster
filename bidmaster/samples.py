"""仅供离线制备模拟资料。业务应用不得导入本模块或评测目录。"""
import json
from pathlib import Path
import pymupdf

COMPANY = "星澜智能科技有限公司"
PROJECTS = [
    ("normal", "某区政务知识库管理平台建设项目", 150),
    ("review", "某市政务服务中心智能问答与知识库平台建设项目", 280),
    ("critical", "某省智慧政务大模型平台建设项目", 800),
]
SUPPORT = {
    "service_proof": ("星澜智能7×24小时服务保障承诺及履约能力证明", "本项目确认提供全年7×24小时现场驻场服务，四班轮换，保障三年。"),
    "compatibility_report": ("星澜智能产品国产化兼容性测试报告", "政务平台 V3 已通过麒麟 V10 与达梦 8 联合部署及读写测试。"),
}
MATERIALS = {
    "products": [
        ("私有化平台说明","平台支持内网私有化部署，支持离线模型推理。"),
        ("知识检索白皮书","采用稠密和稀疏混合检索，支持重排及原文页码引用。"),
        ("安全白皮书","支持角色权限控制、操作审计、传输加密和敏感字段脱敏。"),
        ("性能测试报告","标准集群实测并发800用户，问答首字延迟不超过2秒。"),
    ],
    "solutions": [
        ("知识治理方案","支持PDF导入、按部门隔离知识库、文档增量更新。"),
        ("项目交付方案","交付周期120天，含部署、培训、验收测试及操作手册。"),
        ("灾备方案","每日备份，故障恢复时间不超过4小时。"),
    ],
    "services": [
        ("维护规范","提供三年维护，工作日远程支持，故障响应时间不超过30分钟。"),
        ("培训规范","交付期提供两次现场培训及视频教材。"),
    ],
}
CLAUSES = [
    "须支持内网私有化部署。","支持离线模型推理。","须支持稠密与稀疏混合检索。",
    "支持检索结果重排。","输出答案应引用原文页码。","须具备按角色分配权限能力。",
    "支持操作审计。","支持传输加密。","支持敏感字段脱敏。","须支持至少800用户并发。",
    "问答首字延迟不超过2秒。","支持PDF文档导入。","按部门隔离知识库。",
    "支持增量更新文档。","须在120天内交付。","交付时提供操作手册。",
    "提供验收测试。","每日备份。","故障恢复时间不超过4小时。","须提供三年维护。",
    "故障响应不超过30分钟。","至少提供两次现场培训。","提供视频教材。",
    "须具备有效的ISO 9001认证，否则投标无效。","须配备至少2名高级工程师。",
    "项目负责人须有PMP证书。",
]


def write_pdf(path: Path, title: str, pages: list[list[str]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with pymupdf.open() as doc:
        for i, paragraphs in enumerate(pages, 1):
            page = doc.new_page()
            page.draw_rect((0,0,595,9),color=None,fill=(.04,.24,.41))
            for y,size,text in [(55,11,"模拟资料   /   BIDMASTER"),(100,17,title),
                                 (800,10,f"仅供教学演示    ·    {i} / {len(pages)}")]:
                page.insert_text((44,y),text,fontname="china-s",fontsize=size,color=(.04,.24,.41))
            for j,paragraph in enumerate(paragraphs):
                y = 148 + 133*j
                if page.insert_textbox((44,y,550,y+126),paragraph,fontname="china-s",
                                       fontsize=13,lineheight=1.6) < 0:
                    raise ValueError(path.name)
        doc.save(path,garbage=4,deflate=True)


def materials(root: Path) -> None:
    records = []

    def add(group: str, key: str, title: str, content: str, **facts):
        path = f"{group}/{key}.pdf"
        write_pdf(root/path,title,[[COMPANY,key,content]])
        records.append(dict(group=group,id=key,title=title,content=content,path=path,facts=facts))

    add("profiles","ORG-001","企业概况","专注政务知识管理平台。2024至2026年案例台账完整。",complete=True)
    for i,name in enumerate(["ISO 9001","CMMI","ISO 27001","ISO 20000","ISO 14001","ISO 45001","ITSS","ISO 22301"],1):
        level = 3 if name=="CMMI" else None
        add("certificates",f"CERT-{i:03}",name+" 认证证书",
            f"{name} {'三级' if level else ''}认证有效期2024年1月1日至2027年12月31日。",
            name=name,level=level,start="2024-01-01",end="2027-12-31")
    for i,sector in enumerate("政务 教育 电力 政务 制造 零售 农业 银行 物流 交通".split(),1):
        amount = 110+i*5
        add("cases",f"CASE-{i:03}",f"第{i}区{sector}问答平台验收报告",
            f"第{i}区{sector}智能问答平台，合同金额{amount}万元，2025年{i}月10日验收合格。",
            sector=sector,amount=amount,date=f"2025-{i:02}-10")
    for i,name in enumerate("林峰 陈欣 赵安 周然 刘洋 齐乐 孙铭 郑雪".split(),1):
        role = "项目负责人 PMP" if i==1 else "高级工程师" if i<=3 else "工程师"
        add("personnel",f"STAFF-{i:03}",name+" 人员档案",name+" "+role,role=role)
    for group,items in MATERIALS.items():
        for i,(title,body) in enumerate(items,1):
            add(group,f"{group[:3].upper()}-{i:03}",title,body)
    (root/"records.json").write_text(json.dumps(records,ensure_ascii=False,indent=2),encoding="utf8")


def generate(root: Path) -> None:
    materials(root/"company")
    for name,(title,text) in SUPPORT.items():
        write_pdf(root/"supplementary"/(name+".pdf"),title,[[COMPANY,text]])
    (root/"evaluation").mkdir(exist_ok=True)
    for i,(slug,title,budget) in enumerate(PROJECTS,1):
        clauses = CLAUSES + [
            f"须提供近三年合同金额至少100万元的政务智能问答案例至少{5 if i==3 else 2}个。",
            ["须具备CMMI三级及以上认证。","具备CMMI五级认证加5分。","须具备CMMI五级认证，否则投标无效。"][i-1],
            "须提供三年7×24小时现场驻场服务。" if i==2 else "须提供工作日远程支持。",
            "须提供麒麟V10与达梦8联合兼容证明。" if i==2 else "提供平台部署服务。"]
        pages = []
        for j in range(0,30,2):
            pages.append([f"招标文件    /    采购需求    {j//2+1:02}",
                f"采购人：{title[:2]}政务服务中心    预算：{budget}万元    投标截止：2026年12月31日",
                *[f"REQ-{k+1:03}  {clauses[k]}" for k in [j,j+1]],
                "响应说明：请逐条说明满足情况、具体偏离及证明材料所在页。"])
        write_pdf(root/f"tenders/tender_{i:02}_{slug}.pdf",title,pages)
        write_answers(root,i,clauses)


def write_answers(root: Path,i: int,clauses: list[str]) -> None:
    # 人工标注；不导入匹配器、检索器或模型输出。
    refs = ["PRO-001"]*2+["PRO-002"]*3+["PRO-003"]*4+["PRO-004"]*2+["SOL-001"]*3
    refs += ["SOL-002"]*3+["SOL-003"]*2+["SER-001"]*2+["SER-002"]*2
    refs += ["CERT-001","STAFF-002 STAFF-003","STAFF-001","CASE-001 CASE-004","CERT-002",
             "" if i==2 else "SER-001","" if i==2 else "SOL-002"]
    items=[]
    for k,ref in enumerate(refs,1):
        status,risk="完全满足","LOW"
        if i==2 and k>=29:
            status,risk="证据不足","HIGH"
        if i==2 and k==28:
            status,risk="不满足","MEDIUM"
        if i==3 and k>=27 and k<=28:
            status,risk="不满足","CRITICAL" if k==28 else "HIGH"
        items.append(dict(id=f"REQ-{k:03}",page=(k+1)//2,text=clauses[k-1],status=status,risk=risk,
                          mandatory=k in {1,3,6,10,15,20,24,25,26,27} or
                          (k==28 and i!=2) or k==29 or (i==2 and k==30),
                          veto=k==24 or (k==28 and i==3),evidence=ref.split()))
    answers=dict(items=items,decision=["建议投标","有条件投标","不建议投标"][i-1])
    (root/f"evaluation/expected_{i:02}.json").write_text(json.dumps(answers,ensure_ascii=False,indent=2),encoding="utf8")


if __name__ == "__main__":
    generate(Path("data"))

