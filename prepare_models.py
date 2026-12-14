"""Prepare os artefatos fixados sem carregar os modelos em memória."""

import argparse
import hashlib
import json
import os
import shutil
import tempfile
from pathlib import Path
from urllib.request import urlopen
from urllib.parse import urlsplit
from filelock import FileLock
from bert import config

ROOT = Path(__file__).resolve().parent
CHECKPOINT = Path(os.getenv("RADAR_CHECKPOINT_DIR", ROOT / "checkpoint"))
C3_SHA256 = "1f6e6f75e3e38f8025e35ae9c6134b2fcf682c7107c8c58dedbd81ce291f1a8d"
BERT_FILES = [
    "config.json",
    "configuration_radarodio_ensemble.py",
    "modeling_radarodio_ensemble.py",
    "tokenizer.json",
    "tokenizer_config.json",
    "model.safetensors.index.json",
    "model-00001-of-00002.safetensors",
    "model-00002-of-00002.safetensors",
]
NLI_FILES = [
    "config.json",
    "added_tokens.json",
    "special_tokens_map.json",
    "spm.model",
    "tokenizer.json",
    "tokenizer_config.json",
    "model.safetensors",
]


def layer_config(layer):
    return json.loads(
        (ROOT / "nli" / "config" / f"camada{layer}.json").read_text(encoding="utf8")
    )


def verify(path):
    with path.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    if digest != C3_SHA256:
        raise ValueError(
            "SHA-256 inválido para model.pt. Use o checkpoint original da camada 3 v15."
        )
    return path


def checkpoint(progress, offline):
    local = CHECKPOINT / "model.pt"
    if local.is_file():
        return verify(local)
    target = Path(os.getenv("RADAR_MODELS", ROOT / "models")) / "camada3" / "model.pt"
    target.parent.mkdir(exist_ok=True, parents=True)
    with FileLock(str(target) + ".lock"):
        if target.is_file():
            return verify(target)
        url = os.getenv("RADAR_C3_URL", "")
        if offline or urlsplit(url).scheme != "https":
            raise FileNotFoundError(
                "Copie o checkpoint v15 para checkpoint/model.pt ou defina RADAR_C3_URL com uma URL HTTPS e habilite a rede."
            )
        progress("Baixando checkpoint v15")
        tmp = None
        try:
            with tempfile.NamedTemporaryFile(dir=target.parent, delete=False) as out:
                tmp = Path(out.name)
                with urlopen(url, timeout=120) as source:
                    shutil.copyfileobj(source, out, 1024 * 1024)
            verify(tmp).replace(target)
        except OSError:
            raise RuntimeError(
                "Falha ao baixar o checkpoint. Confira RADAR_C3_URL e o espaço em disco."
            ) from None
        finally:
            if tmp:
                tmp.unlink(missing_ok=True)
    return target


def model_spec(layer):
    if layer == 4:
        cfg = layer_config(4)
        repo, rev, files = cfg["model_id"], cfg["revision"], NLI_FILES
    else:
        key = {1: "BINARY", 2: "MULTILABEL"}[layer]
        repo = getattr(config, key + "_REPO_DEFAULT")
        rev = getattr(config, key + "_REVISION_DEFAULT")
        files = BERT_FILES
    return repo, rev, files


def prepare(layer, progress=print):
    from huggingface_hub import hf_hub_download, constants, try_to_load_from_cache

    if layer == 3:
        progress("Verificando checkpoint v15")
        return checkpoint(progress, constants.HF_HUB_OFFLINE)
    repo, rev, files = model_spec(layer)
    bundle = CHECKPOINT / rev
    if all((bundle / name).is_file() for name in files):
        return bundle
    for index, name in enumerate(files, 1):
        path = try_to_load_from_cache(repo, name, revision=rev)
        if not isinstance(path, str):
            if constants.HF_HUB_OFFLINE:
                raise FileNotFoundError(
                    f"{name} ausente em {repo}. Desative HF_HUB_OFFLINE para baixar."
                )
            progress(f"Baixando modelo · arquivo {index}/{len(files)}")
            path = hf_hub_download(repo, name, revision=rev)
    return Path(path).parent


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("layers", type=int, nargs="*", default=[1, 2, 4, 3])
    for layer in parser.parse_args().layers:
        print(f"C{layer}: {prepare(layer)}", flush=True)
