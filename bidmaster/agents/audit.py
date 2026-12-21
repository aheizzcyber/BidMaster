"""独立风险审查入口，读取已生成章节及冻结的企业证据。"""
from bidmaster.agents.proposal import build_graph as proposal_graph

def build_graph(invoke):
    return proposal_graph(invoke,phase="audit")
