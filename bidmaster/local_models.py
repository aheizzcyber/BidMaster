"""BGE 本地推理。服务层应通过工作线程调用。"""
from pathlib import Path
from threading import RLock

import numpy as np


class LocalModels:
    def __init__(self, root: Path = Path(__file__).resolve().parents[1] / "models"):
        self.encoder_path = root / "embedding/bge-m3"
        self.ranker_path = root / "reranker/bge-reranker-large"
        for folder, names in [(self.encoder_path, ["pytorch_model.bin", "sparse_linear.pt", "colbert_linear.pt"]),
                              (self.ranker_path, ["model.safetensors"])]:
            for name in [*names, "config.json", "tokenizer.json", "tokenizer_config.json"]:
                if not (folder / name).is_file():
                    raise FileNotFoundError(f"缺少本地权重或配置 {folder / name}")
        self.lock = RLock()
        self.encoder = self.ranker = None

    def encode(self, texts: list[str]) -> tuple[np.ndarray, list[dict[int, float]]]:
        with self.lock:
            if self.encoder is None:
                from FlagEmbedding import BGEM3FlagModel
                self.encoder = BGEM3FlagModel(str(self.encoder_path.resolve()), devices="cpu",
                                              use_fp16=False, batch_size=2)
            out = self.encoder.encode(texts, max_length=1024, return_dense=True,
                                      return_sparse=True, return_colbert_vecs=False)
            return out["dense_vecs"], [{int(k):float(v) for k,v in row.items()}
                                       for row in out["lexical_weights"]]

    def rerank(self, query: str, texts: list[str]) -> list[float]:
        if not texts:
            return []
        with self.lock:
            if self.ranker is None:
                from sentence_transformers import CrossEncoder
                self.ranker = CrossEncoder(str(self.ranker_path.resolve()), device="cpu", max_length=512)
            scores = self.ranker.predict([(query, text) for text in texts], batch_size=2,
                                         show_progress_bar=False)
            return [float(score) for score in scores]
