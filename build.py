"""Run when the website is built: put the search model and the indexed guides next to the code, so no visitor waits."""
import shutil

from huggingface_hub import snapshot_download

from reviewer import search

FILES = ["config.json", "model_optimized.onnx", "special_tokens_map.json", "tokenizer.json", "tokenizer_config.json"]

if __name__ == "__main__":
    folder = snapshot_download("Qdrant/bge-small-en-v1.5-onnx-Q", revision="aa8f8b060edb00e03bfdd08813a2949946c8ba55",
                               allow_patterns=FILES)
    shutil.copytree(folder, search.MODEL_FOLDER, dirs_exist_ok=True)
    print(f"Indexed {len(search._vectors())} passages")
